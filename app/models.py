"""Database tables.

Your 8 tables: patients, staff, wards, beds, admissions, triage_records,
alerts, prescriptions.
Three extra tables the family portal needs: family_access (login + consent),
patient_updates (doctor-approved messages) and view_logs (who looked, when).

Times are stored as UTC (without timezone). Convert to IST only when showing.
"""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---- allowed values (kept as plain strings so they work on SQLite and Postgres) ----
class Role:
    RECEPTION = "reception"
    DOCTOR = "doctor"
    NURSE = "nurse"
    BED_MANAGER = "bed_manager"


class BedStatus:
    FREE = "free"
    RESERVED = "reserved"
    OCCUPIED = "occupied"
    CLEANING = "cleaning"


class Disposition:
    OPD_DAYCARE = "opd_daycare"   # no bed needed
    WARD = "ward"                 # ward admission
    EMERGENCY = "emergency"       # emergency / high-dependency


class AdmissionStatus:
    RESERVED = "reserved"         # bed held, patient on the way
    ADMITTED = "admitted"
    DISCHARGED = "discharged"
    CANCELLED = "cancelled"       # patient never arrived / plan changed


class AlertStatus:
    SENT = "sent"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"


# ---------------------------------------------------------------- core tables
class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    age: Mapped[int] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(10))
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    admissions: Mapped[list["Admission"]] = relationship(back_populates="patient")
    triage_records: Mapped[list["TriageRecord"]] = relationship(back_populates="patient")


class Staff(Base):
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    # Only for doctors, e.g. "cardiology", "nephrology", "general_medicine".
    specialty: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Used in Phase 2 by the on-duty roster for specialist alerts.
    on_duty: Mapped[bool] = mapped_column(Boolean, default=True)


class Ward(Base):
    __tablename__ = "wards"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    floor: Mapped[int] = mapped_column(Integer)
    zone_color: Mapped[str] = mapped_column(String(10))   # red / yellow / green
    # Simple walking directions printed on the slip.
    directions: Mapped[str] = mapped_column(Text, default="")

    beds: Mapped[list["Bed"]] = relationship(back_populates="ward")


class Bed(Base):
    __tablename__ = "beds"
    __table_args__ = (UniqueConstraint("ward_id", "room_number", "bed_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ward_id: Mapped[int] = mapped_column(ForeignKey("wards.id"))
    room_number: Mapped[str] = mapped_column(String(10))
    bed_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default=BedStatus.FREE, index=True)
    # When status == reserved: the bed goes back to free after this time
    # if the patient has not arrived.
    reserved_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    ward: Mapped["Ward"] = relationship(back_populates="beds")
    admissions: Mapped[list["Admission"]] = relationship(back_populates="bed")


class TriageRecord(Base):
    """One triage visit at the counter: complaint, vitals, decision, risk."""
    __tablename__ = "triage_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    recorded_by_id: Mapped[int] = mapped_column(ForeignKey("staff.id"))
    complaint: Mapped[str] = mapped_column(Text)

    # Vitals (all optional - sometimes you cannot measure everything).
    heart_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    systolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    diastolic_bp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resp_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spo2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Decision confirmed by staff/doctor (the AI only suggests).
    disposition: Mapped[str | None] = mapped_column(String(20), nullable=True)
    confirmed_by_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)

    # Risk: low / medium / high, plus which factors drove it.
    risk_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    risk_source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # "rules" or "model"
    risk_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    patient: Mapped["Patient"] = relationship(back_populates="triage_records")


class Admission(Base):
    """Links a patient to a bed. Also covers 'reserved but not arrived yet'."""
    __tablename__ = "admissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    bed_id: Mapped[int | None] = mapped_column(ForeignKey("beds.id"), nullable=True)
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    triage_id: Mapped[int | None] = mapped_column(ForeignKey("triage_records.id"), nullable=True)

    status: Mapped[str] = mapped_column(String(12), default=AdmissionStatus.RESERVED, index=True)
    diagnosis: Mapped[str | None] = mapped_column(String(255), nullable=True)
    condition_note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    reserved_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    admitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    patient: Mapped["Patient"] = relationship(back_populates="admissions")
    bed: Mapped["Bed | None"] = relationship(back_populates="admissions")
    doctor: Mapped["Staff | None"] = relationship(foreign_keys=[doctor_id])


class Alert(Base):
    """Specialist alert (Phase 2). Wording: 'suspected case, please assess'."""
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    admission_id: Mapped[int] = mapped_column(ForeignKey("admissions.id"), index=True)
    specialty: Mapped[str] = mapped_column(String(50))
    message: Mapped[str] = mapped_column(Text)
    sent_to_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(14), default=AlertStatus.SENT)
    sent_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    escalated_to_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    # Response time in seconds, filled when acknowledged (for your report).
    response_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Prescription(Base):
    """Read-only list of exactly what the family should buy (Phase 3)."""
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    admission_id: Mapped[int] = mapped_column(ForeignKey("admissions.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("staff.id"))
    # [{"medicine": "...", "dose": "...", "days": 5, "quantity": 10}, ...]
    items: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ------------------------------------------------------ family portal tables
class FamilyAccess(Base):
    """A family member's login, linked to ONE patient, with recorded consent."""
    __tablename__ = "family_access"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    relation: Mapped[str] = mapped_column(String(30))          # son, wife, ...
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PatientUpdate(Base):
    """A message a DOCTOR has approved for the family to see."""
    __tablename__ = "patient_updates"

    id: Mapped[int] = mapped_column(primary_key=True)
    admission_id: Mapped[int] = mapped_column(ForeignKey("admissions.id"), index=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("staff.id"))
    message: Mapped[str] = mapped_column(Text)
    risk_label: Mapped[str | None] = mapped_column(String(10), nullable=True)  # low/medium/high
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ViewLog(Base):
    """Every time a family member opens the patient page (audit trail)."""
    __tablename__ = "view_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    family_access_id: Mapped[int] = mapped_column(ForeignKey("family_access.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    viewed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AssistantLog(Base):
    """Audit trail of every question asked to the clinical assistant.
    Stores the cleaned question and which documents were used, never a patient name."""
    __tablename__ = "assistant_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    triage_id: Mapped[int | None] = mapped_column(ForeignKey("triage_records.id"), nullable=True)
    question: Mapped[str] = mapped_column(Text)
    sources: Mapped[str | None] = mapped_column(Text, nullable=True)      # e.g. "news2.pdf p.12; ..."
    answered: Mapped[bool] = mapped_column(Boolean, default=False)         # False = "not found" or error
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
