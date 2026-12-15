from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Admission, Bed
from app.schemas import AdmissionBrief


def recent_admissions(db: Session, patient_id: int, limit: int = 5) -> list[AdmissionBrief]:
    """Past (and current) admissions of a patient, newest first."""
    rows = db.scalars(
        select(Admission)
        .options(joinedload(Admission.bed).joinedload(Bed.ward))
        .where(Admission.patient_id == patient_id)
        .order_by(Admission.reserved_at.desc())
        .limit(limit)
    ).all()
    return [
        AdmissionBrief(
            id=a.id, status=a.status, diagnosis=a.diagnosis,
            ward=a.bed.ward.name if a.bed else None,
            admitted_at=a.admitted_at, discharged_at=a.discharged_at,
        )
        for a in rows
    ]
