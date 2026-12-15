from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_staff, require_roles
from app.database import get_db
from app.models import Admission, AdmissionStatus, Bed, BedStatus, Role, Staff
from app.services.beds import release_expired_reservations

# Every route in this file needs a staff login (any staff role).
router = APIRouter(prefix="/beds", tags=["bed board"], dependencies=[Depends(get_current_staff)])


class BedOut(BaseModel):
    bed_id: int
    ward: str
    floor: int
    zone_color: str
    room_number: str
    bed_number: int
    status: str                         # free / reserved / occupied / cleaning
    admission_id: int | None = None
    patient_name: str | None = None
    doctor_name: str | None = None
    condition_note: str | None = None
    reserved_until: datetime | None = None


@router.get("", response_model=list[BedOut])
def live_bed_board(status: str | None = None, db: Session = Depends(get_db)):
    """The live bed board. Optional filter: /beds?status=free"""
    release_expired_reservations(db)

    stmt = select(Bed).options(joinedload(Bed.ward)).order_by(Bed.ward_id, Bed.room_number, Bed.bed_number)
    if status:
        stmt = stmt.where(Bed.status == status)
    beds = db.scalars(stmt).all()

    active = db.scalars(
        select(Admission)
        .options(joinedload(Admission.patient), joinedload(Admission.doctor))
        .where(Admission.status.in_([AdmissionStatus.RESERVED, AdmissionStatus.ADMITTED]))
    ).all()
    by_bed = {a.bed_id: a for a in active if a.bed_id is not None}

    result = []
    for b in beds:
        a = by_bed.get(b.id)
        result.append(BedOut(
            bed_id=b.id, ward=b.ward.name, floor=b.ward.floor, zone_color=b.ward.zone_color,
            room_number=b.room_number, bed_number=b.bed_number, status=b.status,
            admission_id=a.id if a else None,
            patient_name=a.patient.full_name if a else None,
            doctor_name=a.doctor.full_name if a and a.doctor else None,
            condition_note=a.condition_note if a else None,
            reserved_until=b.reserved_until if b.status == BedStatus.RESERVED else None,
        ))
    return result


@router.get("/summary")
def bed_summary(db: Session = Depends(get_db)):
    """How many beds are in each state."""
    release_expired_reservations(db)
    rows = db.execute(select(Bed.status, func.count()).group_by(Bed.status)).all()
    return {status: count for status, count in rows}


@router.post("/{bed_id}/cleaned")
def mark_cleaned(
    bed_id: int,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.BED_MANAGER, Role.NURSE)),
):
    """Cleaning finished: the bed becomes free again."""
    bed = db.get(Bed, bed_id)
    if bed is None:
        raise HTTPException(status_code=404, detail="Bed not found.")
    if bed.status != BedStatus.CLEANING:
        raise HTTPException(status_code=409, detail=f"Only a bed that is being cleaned can be marked clean. This bed is {bed.status}.")
    bed.status = BedStatus.FREE
    db.commit()
    return {"bed_id": bed.id, "status": "free"}
