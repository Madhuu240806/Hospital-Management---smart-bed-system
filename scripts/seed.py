"""Fills the database with a demo hospital.

Run from the project folder:
    python -m scripts.seed            # adds demo data (only if DB is empty)
    python -m scripts.seed --reset    # deletes everything first, then adds demo data

All demo passwords are 'demo123'. Change them before a real deployment.
"""
import sys
from datetime import timedelta

from app.database import Base, SessionLocal, engine
from app.models import (
    Admission, AdmissionStatus, Bed, BedStatus, Disposition, FamilyAccess, Patient,
    PatientUpdate, Role, Staff, TriageRecord, Ward, utcnow,
)
from app.security import hash_password

DEMO_PASSWORD = __import__("os").environ.get("SEED_PASSWORD", "demo123")

# name, floor, zone colour, rooms, beds per room, directions
WARDS = [
    ("Emergency", 0, "red", ["E-01", "E-02"], 4,
     "Ground floor. From the main entrance, the Emergency ward is the first door on your right."),
    ("High Dependency Unit", 1, "red", ["H-01"], 4,
     "First floor. Take the lift from the main lobby, turn left, follow the red line on the floor."),
    ("General Medicine (Male)", 1, "yellow", ["101", "102", "103"], 4,
     "First floor. Take the stairs or lift, turn right, follow the yellow line."),
    ("General Medicine (Female)", 2, "yellow", ["201", "202", "203"], 4,
     "Second floor. Take the lift to floor 2, turn right, follow the yellow line."),
    ("Day Care", 0, "green", ["D-01"], 6,
     "Ground floor. Behind the reception counter, follow the green line."),
]


def seed(reset: bool = False) -> None:
    if reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        if db.query(Ward).count() > 0:
            print("Database already has data. Use --reset to start fresh.")
            return

        pw = hash_password(DEMO_PASSWORD)

        # ---- staff
        reception = Staff(full_name="Lakshmi (Reception)", username="reception1", password_hash=pw, role=Role.RECEPTION)
        doctor = Staff(full_name="Dr. Ravi Kumar", username="doctor1", password_hash=pw, role=Role.DOCTOR, specialty="general_medicine")
        cardio = Staff(full_name="Dr. Anitha Reddy", username="cardio1", password_hash=pw, role=Role.DOCTOR, specialty="cardiology")
        nephro = Staff(full_name="Dr. Suresh Babu", username="nephro1", password_hash=pw, role=Role.DOCTOR, specialty="nephrology")
        nurse = Staff(full_name="Sister Mary", username="nurse1", password_hash=pw, role=Role.NURSE)
        manager = Staff(full_name="Venkat (Bed Manager)", username="bedmgr1", password_hash=pw, role=Role.BED_MANAGER)
        db.add_all([reception, doctor, cardio, nephro, nurse, manager])

        # ---- wards and beds
        for name, floor, zone, rooms, per_room, directions in WARDS:
            ward = Ward(name=name, floor=floor, zone_color=zone, directions=directions)
            db.add(ward)
            for room in rooms:
                for n in range(1, per_room + 1):
                    ward.beds.append(Bed(room_number=room, bed_number=n, status=BedStatus.FREE))
        db.flush()

        # ---- three demo patients
        ravi = Patient(full_name="Ramesh Naidu", age=58, sex="male", phone="9000000001", address="Chittoor")
        sita = Patient(full_name="Sita Devi", age=34, sex="female", phone="9000000002", address="Puttur")
        kiran = Patient(full_name="Kiran Kumar", age=22, sex="male", phone="9000000003", address="Tirupati")
        db.add_all([ravi, sita, kiran])
        db.flush()

        # Ramesh: admitted in General Medicine (Male), room 101, bed 1
        ward_male = db.query(Ward).filter_by(name="General Medicine (Male)").one()
        bed1 = db.query(Bed).filter_by(ward_id=ward_male.id, room_number="101", bed_number=1).one()
        triage = TriageRecord(
            patient_id=ravi.id, recorded_by_id=reception.id,
            complaint="Chest discomfort and breathlessness since morning",
            heart_rate=104, systolic_bp=150, diastolic_bp=95, resp_rate=22, spo2=94, temperature_c=37.2,
            disposition=Disposition.WARD, confirmed_by_id=doctor.id,
        )
        db.add(triage)
        db.flush()
        adm = Admission(
            patient_id=ravi.id, bed_id=bed1.id, doctor_id=doctor.id, triage_id=triage.id,
            status=AdmissionStatus.ADMITTED, diagnosis="Suspected hypertensive episode",
            condition_note="Stable, under observation", admitted_at=utcnow() - timedelta(hours=3),
        )
        bed1.status = BedStatus.OCCUPIED
        db.add(adm)
        db.flush()
        db.add(PatientUpdate(
            admission_id=adm.id, doctor_id=doctor.id, risk_label="medium",
            message="Blood pressure is coming down after medication. No immediate worry. We are observing him.",
        ))

        # Sita: day-care patient, no bed - just to have another record
        db.add(TriageRecord(
            patient_id=sita.id, recorded_by_id=reception.id, complaint="Fever for 2 days, needs blood test",
            heart_rate=88, systolic_bp=118, diastolic_bp=76, resp_rate=16, spo2=98, temperature_c=38.4,
            disposition=Disposition.OPD_DAYCARE, confirmed_by_id=doctor.id,
        ))

        # One bed under cleaning (reserved beds come in Step 3, when registration is built)
        bed_clean = db.query(Bed).filter_by(ward_id=ward_male.id, room_number="101", bed_number=2).one()
        bed_clean.status = BedStatus.CLEANING

        # Family login for Ramesh (consent given)
        db.add(FamilyAccess(
            patient_id=ravi.id, full_name="Suma Naidu", relation="wife", username="family1",
            password_hash=pw, consent_given=True, consent_at=utcnow(),
        ))

        db.commit()
        print("Demo data added.")
        print("Staff logins : reception1, doctor1, cardio1, nephro1, nurse1, bedmgr1")
        print("Family login : family1")
        print(f"Password for all: {DEMO_PASSWORD}")
    finally:
        db.close()


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
