from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth import get_current_staff, require_roles
from app.database import get_db
from app.models import FamilyAccess, Patient, Role, Staff, TriageRecord, utcnow
from app.schemas import AdmissionBrief, PatientOut, TriageBrief
from app.security import hash_password
from app.services.history import recent_admissions

router = APIRouter(prefix="/patients", tags=["patients"])


class PatientIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    age: int = Field(ge=0, le=120)
    sex: Literal["male", "female", "other"]
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=255)


class FamilyIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    relation: str = Field(min_length=2, max_length=30)
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=100)
    consent_given: bool


class HistoryOut(BaseModel):
    patient: PatientOut
    admissions: list[AdmissionBrief]
    triage_records: list[TriageBrief]


@router.post("", response_model=PatientOut, status_code=201)
def register_patient(
    body: PatientIn,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.RECEPTION, Role.NURSE, Role.DOCTOR)),
):
    """Register a new patient at the counter."""
    patient = Patient(**body.model_dump())
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


@router.get("", response_model=list[PatientOut])
def search_patients(q: str = "", db: Session = Depends(get_db), staff: Staff = Depends(get_current_staff)):
    """Find an existing patient by name or phone (so returning patients are not registered twice)."""
    stmt = select(Patient).order_by(Patient.created_at.desc()).limit(20)
    q = q.strip()
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Patient.full_name.ilike(like), Patient.phone.ilike(like)))
    return db.scalars(stmt).all()


@router.get("/{patient_id}/history", response_model=HistoryOut)
def patient_history(patient_id: int, db: Session = Depends(get_db), staff: Staff = Depends(get_current_staff)):
    """Past admissions and triage visits of one patient."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found.")
    triage = db.scalars(
        select(TriageRecord).where(TriageRecord.patient_id == patient_id).order_by(TriageRecord.created_at.desc()).limit(10)
    ).all()
    return HistoryOut(
        patient=PatientOut.model_validate(patient),
        admissions=recent_admissions(db, patient_id, limit=10),
        triage_records=[
            TriageBrief(id=t.id, complaint=t.complaint, disposition=t.disposition,
                        risk_level=t.risk_level, created_at=t.created_at)
            for t in triage
        ],
    )


@router.post("/{patient_id}/family", status_code=201)
def add_family_access(
    patient_id: int,
    body: FamilyIn,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(Role.RECEPTION, Role.NURSE)),
):
    """Give one family member a login for ONE patient. Consent must be recorded first."""
    if db.get(Patient, patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found.")
    if not body.consent_given:
        raise HTTPException(status_code=400, detail="Consent must be recorded before a family member gets access.")
    taken = db.scalar(select(Staff.id).where(Staff.username == body.username)) or db.scalar(
        select(FamilyAccess.id).where(FamilyAccess.username == body.username)
    )
    if taken:
        raise HTTPException(status_code=409, detail="That username is already taken. Choose another.")
    family = FamilyAccess(
        patient_id=patient_id, full_name=body.full_name, relation=body.relation, username=body.username,
        password_hash=hash_password(body.password), consent_given=True, consent_at=utcnow(),
    )
    db.add(family)
    db.commit()
    return {"status": "created", "username": body.username}
