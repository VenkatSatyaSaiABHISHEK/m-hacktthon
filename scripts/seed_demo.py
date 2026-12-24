"""Seed synthetic demonstration records separately from real application data."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from backend.main import seed_controlled_dev_accounts
from backend.services.auth_service import hash_password
from backend.services.db_service import get_db_service


def seed_synthetic_demo() -> None:
    seed_controlled_dev_accounts()
    db = get_db_service()

    doctors = db.list_doctors()
    if not doctors:
        raise RuntimeError("No doctors found to assign synthetic patient.")
    doctor = doctors[0]

    # Create synthetic patient if not already present
    existing = db.get_patient_by_email("patient.demo@marsshotx.org")
    if not existing:
        patient = db.create_patient(
            {
                "patient_code": "SYNTH-PAT-001",
                "full_name": "Rohan Verma (Synthetic Demo)",
                "age": 42,
                "gender": "Male",
                "phone": "+91-9800000099",
                "email": "patient.demo@marsshotx.org",
                "assigned_doctor_id": doctor["id"],
                "clinical_notes": "Synthetic demonstration patient record for prototype testing.",
            }
        )
        prof = db.create_profile(
            email="patient.demo@marsshotx.org",
            full_name="Rohan Verma (Synthetic Demo)",
            role="patient",
            password_hash=hash_password("778899"),
            phone="+91-9800000099",
        )
        db.link_patient_profile(patient["id"], prof["id"])
        print("Created synthetic patient:", patient["patient_code"])
    else:
        print("Synthetic patient already exists:", existing["patient_code"])

    # Seed doctor availability for next 3 days in Asia/Kolkata
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    for offset in range(1, 4):
        d_str = (today + timedelta(days=offset)).isoformat()
        for start, end in [("10:00", "10:30"), ("10:30", "11:00"), ("11:00", "11:30"), ("15:00", "15:30")]:
            db.upsert_doctor_availability(doctor["id"], d_str, start, end, is_blocked=False)
    print("Seeded doctor availability slots.")


if __name__ == "__main__":
    seed_synthetic_demo()
