"""Bed logic: finding a free bed, reserving it, and releasing expired reservations."""
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import RESERVATION_MINUTES
from app.models import Admission, AdmissionStatus, Bed, BedStatus, Ward, utcnow


def release_expired_reservations(db: Session) -> int:
    """Frees every reserved bed whose patient did not arrive in time.
    Returns how many beds were released."""
    now = utcnow()
    expired_beds = db.scalars(
        select(Bed).where(Bed.status == BedStatus.RESERVED, Bed.reserved_until < now).with_for_update()
    ).all()

    for bed in expired_beds:
        bed.status = BedStatus.FREE
        bed.reserved_until = None
        pending = db.scalars(
            select(Admission).where(Admission.bed_id == bed.id, Admission.status == AdmissionStatus.RESERVED)
        ).all()
        for admission in pending:
            admission.status = AdmissionStatus.CANCELLED

    if expired_beds:
        db.commit()
    return len(expired_beds)


def find_free_bed(db: Session, zone_color: str, sex: str, ward_id: int | None = None) -> Bed | None:
    """Picks the first free bed in the right zone (or in the ward the staff chose).

    with_for_update(skip_locked=True) is what prevents double booking on PostgreSQL:
    if two receptionists ask at the same moment, each one locks a DIFFERENT bed.
    """
    stmt = select(Bed).join(Ward).where(Bed.status == BedStatus.FREE)

    if ward_id is not None:
        stmt = stmt.where(Bed.ward_id == ward_id)
    else:
        stmt = stmt.where(Ward.zone_color == zone_color)
        # If this zone has separate male/female wards, respect the patient's sex.
        names = db.scalars(select(Ward.name).where(Ward.zone_color == zone_color)).all()
        tag = {"male": "(Male)", "female": "(Female)"}.get(sex.lower())
        if tag and any("(Male)" in n or "(Female)" in n for n in names):
            stmt = stmt.where(Ward.name.contains(tag))

    stmt = (
        stmt.order_by(Ward.id, Bed.room_number, Bed.bed_number)
        .limit(1)
        .with_for_update(skip_locked=True, of=Bed)
    )
    return db.scalars(stmt).first()


def reserve_bed(bed: Bed) -> None:
    bed.status = BedStatus.RESERVED
    bed.reserved_until = utcnow() + timedelta(minutes=RESERVATION_MINUTES)
