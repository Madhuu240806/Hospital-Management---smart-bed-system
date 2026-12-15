from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_family
from app.database import get_db
from app.models import Admission, AdmissionStatus, Bed, FamilyAccess, Patient, PatientUpdate, Staff, ViewLog

router = APIRouter(prefix="/family", tags=["family portal"])


class UpdateOut(BaseModel):
    message: str
    risk_label: str | None = None
    doctor_name: str
    created_at: datetime


class FamilyPatientOut(BaseModel):
    patient_name: str
    admission_status: str | None = None
    bed_status: str | None = None
    ward: str | None = None
    floor: int | None = None
    zone_color: str | None = None
    room_number: str | None = None
    bed_number: int | None = None
    directions: str | None = None
    doctor_name: str | None = None
    current_risk_label: str | None = None   # low / medium / high - never a raw percentage
    updates: list[UpdateOut] = []


@router.get("/my-patient", response_model=FamilyPatientOut)
def my_patient(family: FamilyAccess = Depends(get_current_family), db: Session = Depends(get_db)):
    """What a family member sees: where the patient is, and doctor-approved updates only."""
    patient = db.get(Patient, family.patient_id)

    # Audit trail: record that this family member looked.
    db.add(ViewLog(family_access_id=family.id, patient_id=patient.id))
    db.commit()

    admission = db.scalars(
        select(Admission)
        .options(joinedload(Admission.bed).joinedload(Bed.ward), joinedload(Admission.doctor))
        .where(
            Admission.patient_id == patient.id,
            Admission.status.in_([AdmissionStatus.RESERVED, AdmissionStatus.ADMITTED]),
        )
        .order_by(Admission.reserved_at.desc())
    ).first()

    if admission is None:
        return FamilyPatientOut(patient_name=patient.full_name)

    rows = db.execute(
        select(PatientUpdate, Staff.full_name)
        .join(Staff, Staff.id == PatientUpdate.doctor_id)
        .where(PatientUpdate.admission_id == admission.id)
        .order_by(PatientUpdate.created_at.desc())
    ).all()
    updates = [
        UpdateOut(message=u.message, risk_label=u.risk_label, doctor_name=name, created_at=u.created_at)
        for u, name in rows
    ]

    bed = admission.bed
    return FamilyPatientOut(
        patient_name=patient.full_name,
        admission_status=admission.status,
        bed_status=bed.status if bed else None,
        ward=bed.ward.name if bed else None,
        floor=bed.ward.floor if bed else None,
        zone_color=bed.ward.zone_color if bed else None,
        room_number=bed.room_number if bed else None,
        bed_number=bed.bed_number if bed else None,
        directions=bed.ward.directions if bed else None,
        doctor_name=admission.doctor.full_name if admission.doctor else None,
        current_risk_label=updates[0].risk_label if updates else None,
        updates=updates,
    )
