from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import require_roles
from app.database import get_db
from app.models import (
    Admission, AdmissionStatus, Disposition, Patient, Role, Staff, TriageRecord, Ward, utcnow,
)
from app.schemas import AdmissionBrief, SlipOut
from app.services.beds import find_free_bed, release_expired_reservations, reserve_bed
from app.services.history import recent_admissions
from app.services.slip import make_bed_slip, make_no_bed_slip

router = APIRouter(prefix="/triage", tags=["registration and triage"])

# Who may record vitals, and who may CONFIRM where the patient goes.
# (AI risk scores come in Phase 2 and will only ever SUGGEST. A person confirms.)
CAN_RECORD = (Role.RECEPTION, Role.NURSE, Role.DOCTOR)
CAN_CONFIRM = (Role.NURSE, Role.DOCTOR)

# Which colour zone each decision sends the patient to.
ZONE_FOR = {Disposition.WARD: "yellow", Disposition.EMERGENCY: "red"}


class TriageIn(BaseModel):
    patient_id: int
    complaint: str = Field(min_length=3, max_length=1000)
    heart_rate: int | None = Field(default=None, ge=20, le=250)
    systolic_bp: int | None = Field(default=None, ge=40, le=300)
    diastolic_bp: int | None = Field(default=None, ge=20, le=200)
    resp_rate: int | None = Field(default=None, ge=4, le=80)
    spo2: int | None = Field(default=None, ge=50, le=100)
    temperature_c: float | None = Field(default=None, ge=30, le=45)


class TriageOut(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    complaint: str
    heart_rate: int | None = None
    systolic_bp: int | None = None
    diastolic_bp: int | None = None
    resp_rate: int | None = None
    spo2: int | None = None
    temperature_c: float | None = None
    disposition: str | None = None
    created_at: datetime
    previous_admissions: list[AdmissionBrief] = []


class PendingTriageOut(BaseModel):
    id: int
    patient_id: int
    patient_name: str
    age: int
    sex: str
    complaint: str
    heart_rate: int | None = None
    systolic_bp: int | None = None
    diastolic_bp: int | None = None
    resp_rate: int | None = None
    spo2: int | None = None
    temperature_c: float | None = None
    created_at: datetime


class DecisionIn(BaseModel):
    disposition: Literal["opd_daycare", "ward", "emergency"]
    ward_id: int | None = Field(default=None, description="Optional: choose a specific ward instead of automatic.")
    doctor_id: int | None = Field(default=None, description="Optional: the doctor in charge.")


@router.post("", response_model=TriageOut, status_code=201)
def record_triage(
    body: TriageIn,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(*CAN_RECORD)),
):
    """Step 1 at the counter: record the complaint and vitals."""
    patient = db.get(Patient, body.patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found. Register the patient first.")

    record = TriageRecord(recorded_by_id=staff.id, **body.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)

    return TriageOut(
        id=record.id, patient_id=patient.id, patient_name=patient.full_name,
        complaint=record.complaint, heart_rate=record.heart_rate,
        systolic_bp=record.systolic_bp, diastolic_bp=record.diastolic_bp,
        resp_rate=record.resp_rate, spo2=record.spo2, temperature_c=record.temperature_c,
        disposition=record.disposition, created_at=record.created_at,
        previous_admissions=recent_admissions(db, patient.id),
    )


@router.get("/pending", response_model=list[PendingTriageOut])
def pending_decisions(db: Session = Depends(get_db), staff: Staff = Depends(require_roles(*CAN_RECORD))):
    """The queue: patients whose vitals are recorded but nobody has confirmed where they go yet
    (last 24 hours, longest-waiting first)."""
    since = utcnow() - timedelta(hours=24)
    rows = db.execute(
        select(TriageRecord, Patient)
        .join(Patient, Patient.id == TriageRecord.patient_id)
        .where(TriageRecord.disposition.is_(None), TriageRecord.created_at >= since)
        .order_by(TriageRecord.created_at)
    ).all()
    return [
        PendingTriageOut(
            id=t.id, patient_id=p.id, patient_name=p.full_name, age=p.age, sex=p.sex, complaint=t.complaint,
            heart_rate=t.heart_rate, systolic_bp=t.systolic_bp, diastolic_bp=t.diastolic_bp,
            resp_rate=t.resp_rate, spo2=t.spo2, temperature_c=t.temperature_c, created_at=t.created_at,
        )
        for t, p in rows
    ]


@router.post("/{triage_id}/decide", response_model=SlipOut)
def confirm_decision(
    triage_id: int,
    body: DecisionIn,
    db: Session = Depends(get_db),
    staff: Staff = Depends(require_roles(*CAN_CONFIRM)),
):
    """Step 2: a nurse or doctor confirms where the patient goes.
    For ward/emergency the bed is RESERVED right now, before the patient walks anywhere."""
    release_expired_reservations(db)   # so beds from no-show patients are counted as free

    triage = db.get(TriageRecord, triage_id)
    if triage is None:
        raise HTTPException(status_code=404, detail="Triage record not found.")
    if triage.disposition is not None:
        raise HTTPException(status_code=409, detail="A decision was already confirmed for this triage record.")

    patient = db.get(Patient, triage.patient_id)

    if body.doctor_id is not None:
        doctor = db.get(Staff, body.doctor_id)
        if doctor is None or doctor.role != Role.DOCTOR:
            raise HTTPException(status_code=400, detail="doctor_id must be a doctor.")

    already_has_bed = db.scalar(
        select(Admission).where(
            Admission.patient_id == patient.id,
            Admission.status.in_([AdmissionStatus.RESERVED, AdmissionStatus.ADMITTED]),
        )
    )
    if already_has_bed:
        raise HTTPException(status_code=409, detail="This patient already has a reserved or occupied bed.")

    # ---- outpatient / day-care: no bed ----
    if body.disposition == Disposition.OPD_DAYCARE:
        ward = db.scalar(select(Ward).where(Ward.zone_color == "green").order_by(Ward.id))
        triage.disposition = body.disposition
        triage.confirmed_by_id = staff.id
        db.commit()
        return make_no_bed_slip(patient, ward, body.disposition)

    # ---- ward / emergency: find and reserve a bed ----
    if body.ward_id is not None and db.get(Ward, body.ward_id) is None:
        raise HTTPException(status_code=404, detail="Ward not found.")

    zone = ZONE_FOR[body.disposition]
    bed = find_free_bed(db, zone_color=zone, sex=patient.sex, ward_id=body.ward_id)
    if bed is None:
        raise HTTPException(
            status_code=409,
            detail=f"No free bed in the {zone} zone right now. Check the bed board or choose another ward.",
        )

    reserve_bed(bed)
    admission = Admission(
        patient_id=patient.id, bed_id=bed.id, doctor_id=body.doctor_id, triage_id=triage.id,
        status=AdmissionStatus.RESERVED, reserved_at=utcnow(),
    )
    triage.disposition = body.disposition
    triage.confirmed_by_id = staff.id
    db.add(admission)
    db.commit()
    db.refresh(admission)
    db.refresh(bed)
    return make_bed_slip(admission, patient, bed, body.disposition)
