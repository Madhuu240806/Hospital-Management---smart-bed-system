"""Builds the slip handed to the patient."""
from app.config import RESERVATION_MINUTES
from app.models import AdmissionStatus, Bed, Patient, Ward
from app.schemas import SlipOut
from app.timeutils import format_ist


def make_bed_slip(admission, patient: Patient, bed: Bed, disposition: str) -> SlipOut:
    ward = bed.ward
    reserved = admission.status == AdmissionStatus.RESERVED
    directions = f"{ward.directions} Then go to Room {bed.room_number}, Bed {bed.bed_number}."
    if reserved:
        note = (
            f"Your bed is reserved. Go straight to it. Do NOT go to any other room. "
            f"The bed is held for {RESERVATION_MINUTES} minutes."
        )
    else:
        note = "Patient is admitted in this bed."
    return SlipOut(
        admission_id=admission.id,
        patient_name=patient.full_name,
        age=patient.age,
        disposition=disposition,
        status=admission.status,
        zone_color=ward.zone_color,
        floor=ward.floor,
        ward=ward.name,
        room_number=bed.room_number,
        bed_number=bed.bed_number,
        directions=directions,
        hold_until_ist=format_ist(bed.reserved_until) if reserved else None,
        reserved_until=bed.reserved_until if reserved else None,
        note=note,
    )


def make_no_bed_slip(patient: Patient, ward: Ward | None, disposition: str) -> SlipOut:
    return SlipOut(
        patient_name=patient.full_name,
        age=patient.age,
        disposition=disposition,
        status="no_bed_needed",
        zone_color=ward.zone_color if ward else None,
        floor=ward.floor if ward else None,
        ward=ward.name if ward else None,
        directions=ward.directions if ward else "Please wait at the reception counter.",
        note="No bed needed. Go to the area above for your test or check-up, then return to the doctor.",
    )
