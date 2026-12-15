from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_staff, require_roles
from app.database import get_db
from app.models import (
    Admission, AdmissionStatus, Bed, BedStatus, PatientUpdate, Role, Staff, TriageRecord, utcnow,
)
from app.schemas import SlipOut
from app.services.beds import release_expired_reservations
from app.services.slip import make_bed_slip

router = APIRouter(prefix="/admissions", tags=["admissions"])


class ActiveAdmissionOut(BaseModel):
    """One row of the ward-round list."""
    admission_id: int
    patient_id: int
    patient_name: str
    age: int
    status: str                       # reserved / admitted
    ward: str
    floor: int
    zone_color: str
    room_number: str
    bed_number: int
    diagnosis: str | None = None
    condition_note: str | None = None
    doctor_name: str | None = None
    risk_level: str | None = None     # filled by the AI / rules in Phase 2
    reserved_until: datetime | None = None


class AdmissionPatch(BaseModel):
    diagnosis: str | None = Field(default=None, max_length=255)
    condition_note: str | None = Field(default=None, max_length=255)
    doctor_id: int | None = None


class FamilyUpdateIn(BaseModel):
    message: str = Field(min_length=3, max_length=500)
    risk_label: Literal["low", "medium", "high"] | None = None


def _load(db: Session, admission_id: int) -> Admission:
    admission = db.scalars(
        select(Admission)
        .options(joinedload(Admission.patient), joinedload(Admission.doctor),
                 joinedload(Admission.bed).joinedload(Bed.ward))
        .where(Admission.id == admission_id)
    ).first()
    if admission is None:
        raise HTTPException(status_code=404, detail="Admission not found.")
    return admission


@router.get("/active", response_model=list[ActiveAdmissionOut])
def active_admissions(db: Session = Depends(get_db), staff: Staff = Depends(get_current_staff)):
    """Every patient currently in (or on the way to) a bed. Use this as the ward-round list."""
    release_expired_reservations(db)
    rows = db.scalars(
        select(Admission)
        .options(joinedload(Admission.patient), joinedload(Admission.doctor),
                 joinedload(Admission.bed).joinedload(Bed.ward))
        .where(
            Admission.status.in_([AdmissionStatus.RESERVED, AdmissionStatus.ADMITTED]),
            Admission.bed_id.is_not(None),
        )
    ).all()

    triage_ids = [a.triage_id for a in rows if a.triage_id]
    risk_by_triage = {}
    if triage_ids:
        risk_by_triage = {
            t.id: t.risk_level
            for t in db.scalars(select(TriageRecord).where(TriageRecord.id.in_(triage_ids))).all()
        }

    rows.sort(key=lambda a: (a.bed.ward.id, a.bed.room_number, a.bed.bed_number))
    return [
        ActiveAdmissionOut(
            admission_id=a.id, patient_id=a.patient_id, patient_name=a.patient.full_name, age=a.patient.age,
            status=a.status, ward=a.bed.ward.name, floor=a.bed.ward.floor, zone_color=a.bed.ward.zone_color,
            room_number=a.bed.room_number, bed_number=a.bed.bed_number,
            diagnosis=a.diagnosis, condition_note=a.condition_note,
            doctor_name=a.doctor.full_name if a.doctor else None,
            risk_level=risk_by_triage.get(a.triage_id),
            reserved_until=a.bed.reserved_until if a.status == AdmissionStatus.RESERVED else None,
        )
        for a in rows
    ]


@router.get("/{admission_id}/slip", response_model=SlipOut)
def get_slip(admission_id: int, db: Session = Depends(get_db), staff: Staff = Depends(get_current_staff)):
    """Re-print the slip (colour zone, floor, ward, room, bed, directions)."""
    release_expired_reservations(db)
    admission = _load(db, admission_id)
    if admission.status in (AdmissionStatus.CANCELLED, AdmissionStatus.DISCHARGED) or admission.bed is None:
        raise HTTPException(status_code=409, detail=f"No slip: this admission is {admission.status}.")
    triage = db.get(TriageRecord, admission.triage_id) if admission.triage_id else None
    disposition = triage.disposition if triage and triage.disposition else "ward"
    return make_bed_slip(admission, admission.patient, admission.bed, disposition)


@router.post("/{admission_id}/arrive", response_model=SlipOut)
def patient_arrived(
    admission_id: int,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.NURSE, Role.BED_MANAGER, Role.RECEPTION)),
):
    """The patient reached the bed. Reserved -> occupied."""
    release_expired_reservations(db)
    admission = _load(db, admission_id)

    if admission.status == AdmissionStatus.CANCELLED:
        raise HTTPException(
            status_code=409,
            detail="This reservation expired or was cancelled. Request a new bed.",
        )
    if admission.status != AdmissionStatus.RESERVED:
        raise HTTPException(status_code=409, detail=f"Cannot mark arrival: admission is {admission.status}.")

    admission.status = AdmissionStatus.ADMITTED
    admission.admitted_at = utcnow()
    admission.bed.status = BedStatus.OCCUPIED
    admission.bed.reserved_until = None
    db.commit()
    db.refresh(admission)
    triage = db.get(TriageRecord, admission.triage_id) if admission.triage_id else None
    return make_bed_slip(admission, admission.patient, admission.bed,
                         triage.disposition if triage and triage.disposition else "ward")


@router.post("/{admission_id}/cancel")
def cancel_reservation(admission_id: int, db: Session = Depends(get_db), staff: Staff = Depends(get_current_staff)):
    """Release a reserved bed by hand (patient is not coming, or plan changed)."""
    release_expired_reservations(db)
    admission = _load(db, admission_id)
    if admission.status != AdmissionStatus.RESERVED:
        raise HTTPException(status_code=409, detail=f"Only a reserved bed can be cancelled. This one is {admission.status}.")
    admission.status = AdmissionStatus.CANCELLED
    admission.bed.status = BedStatus.FREE
    admission.bed.reserved_until = None
    db.commit()
    return {"status": "cancelled", "bed_released": True}


@router.post("/{admission_id}/discharge")
def discharge(
    admission_id: int,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.DOCTOR)),
):
    """Doctor discharges the patient. The bed goes to 'cleaning' (not straight to free)."""
    admission = _load(db, admission_id)
    if admission.status != AdmissionStatus.ADMITTED:
        raise HTTPException(status_code=409, detail=f"Only an admitted patient can be discharged. This one is {admission.status}.")
    admission.status = AdmissionStatus.DISCHARGED
    admission.discharged_at = utcnow()
    admission.bed.status = BedStatus.CLEANING
    db.commit()
    return {"status": "discharged", "bed_status": "cleaning"}


@router.patch("/{admission_id}")
def update_admission(
    admission_id: int,
    body: AdmissionPatch,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.DOCTOR)),
):
    """Doctor sets the diagnosis, the condition note and the doctor in charge."""
    admission = _load(db, admission_id)
    changes = body.model_dump(exclude_unset=True)
    if "doctor_id" in changes and changes["doctor_id"] is not None:
        doctor = db.get(Staff, changes["doctor_id"])
        if doctor is None or doctor.role != Role.DOCTOR:
            raise HTTPException(status_code=400, detail="doctor_id must be a doctor.")
    for field, value in changes.items():
        setattr(admission, field, value)
    db.commit()
    return {"status": "updated", "updated_fields": list(changes.keys())}


@router.post("/{admission_id}/updates", status_code=201)
def post_family_update(
    admission_id: int,
    body: FamilyUpdateIn,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.DOCTOR)),
):
    """A doctor writes a message the family will see. Families only ever see these
    doctor-approved messages and a low/medium/high label, never raw numbers."""
    admission = _load(db, admission_id)
    if admission.status not in (AdmissionStatus.RESERVED, AdmissionStatus.ADMITTED):
        raise HTTPException(status_code=409, detail=f"Cannot post an update: admission is {admission.status}.")
    db.add(PatientUpdate(
        admission_id=admission.id, doctor_id=staff.id, message=body.message, risk_label=body.risk_label,
    ))
    db.commit()
    return {"status": "posted"}
