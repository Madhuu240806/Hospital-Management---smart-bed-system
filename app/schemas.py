"""Response shapes shared by several routers."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    age: int
    sex: str
    phone: str | None = None
    address: str | None = None
    created_at: datetime


class AdmissionBrief(BaseModel):
    id: int
    status: str
    diagnosis: str | None = None
    ward: str | None = None
    admitted_at: datetime | None = None
    discharged_at: datetime | None = None


class TriageBrief(BaseModel):
    id: int
    complaint: str
    disposition: str | None = None
    risk_level: str | None = None
    created_at: datetime


class SlipOut(BaseModel):
    """The slip the patient carries. Everything needed to walk straight to the bed."""
    admission_id: int | None = None
    patient_name: str
    age: int
    disposition: str                 # opd_daycare / ward / emergency
    status: str                      # reserved / admitted / no_bed_needed
    zone_color: str | None = None    # red / yellow / green
    floor: int | None = None
    ward: str | None = None
    room_number: str | None = None
    bed_number: int | None = None
    directions: str
    hold_until_ist: str | None = None   # e.g. "03:45 PM"
    reserved_until: datetime | None = None
    note: str


class AssistantSource(BaseModel):
    number: int                      # matches [1], [2] ... in the answer
    document: str
    page: int | None = None
    excerpt: str
    score: float                     # how well the passage matched (0 to 1)


class AssistantAnswer(BaseModel):
    answer: str
    answered: bool                   # False when the documents do not cover the question
    sources: list[AssistantSource]
    disclaimer: str
