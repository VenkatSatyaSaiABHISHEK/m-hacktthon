"""Appointment tools for the signed-in patient assistant."""
import logging
import uuid
from backend.services.storage_service import get_storage_service
from datetime import date, datetime, timedelta
from threading import Lock
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.routes.cases import read_validated_scan, save_validated_scan
from backend.services.auth_service import AuthenticatedUser, require_roles
from backend.services.db_service import ConflictError, get_db_service

router = APIRouter(prefix="/api/v1/patient-visits", tags=["Patient appointments"])
zone = ZoneInfo("Asia/Kolkata")
_booking_lock = Lock()


def _patient(user):
    patient = get_db_service().get_patient_by_profile(user.user_id)
    if not patient or patient["id"] != user.patient_id:
        raise HTTPException(403, "A linked patient account is required.")
    return patient


def _choices(patient_id: str, day: Optional[date] = None):
    now = datetime.now(zone)
    today = now.date()
    last = today + timedelta(days=6)
    if day and not today <= day <= last:
        raise HTTPException(400, "Choose a date in the next seven days.")
    slots, visits = get_db_service().booking_calendar((day or today).isoformat(), (day or last).isoformat())
    blocked = [s for s in slots if s["is_blocked"]]
    for slot in slots:
        d, start, end = slot["available_date"], slot["start_time"][:5], slot["end_time"][:5]
        if slot["is_blocked"] or start >= end or datetime.fromisoformat(f"{d}T{start}").replace(tzinfo=zone) <= now:
            continue
        def overlaps(other):
            return start < other["end_time"][:5] and end > other["start_time"][:5]
        if any(b["doctor_id"] == slot["doctor_id"] and b["available_date"] == d and overlaps(b) for b in blocked):
            continue
        if any(v["appointment_date"] == d and overlaps(v) and
               (v["doctor_id"] == slot["doctor_id"] or v["patient_id"] == patient_id) for v in visits):
            continue
        yield (d, start, end), slot


@router.get("/slots")
def list_slots(user: AuthenticatedUser = Depends(require_roles("patient"))):
    patient = _patient(user)
    times = sorted({key for key, _ in _choices(patient["id"])})
    return {"slots": [{"day": d, "start": start, "end": end} for d, start, end in times]}


@router.post("/book", status_code=201)
def book_visit(
    day: date = Form(...), start: str = Form(...), end: str = Form(...),
    name: str = Form(..., min_length=2, max_length=120),
    case_id: Optional[str] = Form(None), file: Optional[UploadFile] = File(None),
    user: AuthenticatedUser = Depends(require_roles("patient")),
):
    patient = _patient(user)
    if " ".join(name.split()).casefold() != " ".join(patient["full_name"].split()).casefold():
        raise HTTPException(400, "Use your name as recorded by the clinic.")
    if bool(case_id) == bool(file):
        raise HTTPException(400, "Choose one approved report or upload one MRI image.")
    db = get_db_service()
    if case_id:
        context = db.get_report_context(case_id, pdf_only=True)
        if not context or context["patient_id"] != user.patient_id or (context["report"] or {}).get("status") != "approved":
            raise HTTPException(403, "Choose an approved report from your account.")
    scan = read_validated_scan(file) if file else None
    with _booking_lock:
        if case_id and any(v["status"] in {"scheduled", "rescheduled"} and
                           datetime.fromisoformat(v["appointment_date"]+"T"+v["end_time"]).replace(tzinfo=zone) > datetime.now(zone)
                           for v in db.list_appointments(case_id=case_id)):
            raise HTTPException(409, "This report already has a visit. Check My Appointments.")
        matches = [s for key, s in _choices(patient["id"], day) if key == (day.isoformat(), start, end)]
        if not matches:
            raise HTTPException(409, "That time is no longer available. Refresh and choose another time.")
        slot = min(matches, key=lambda s: (s["doctor_id"] != patient["assigned_doctor_id"], s["doctor_id"]))
        if file:
            case = db.create_case(case_code="VISIT-" + uuid.uuid4().hex[:12].upper(), patient_id=patient["id"],
                                  assigned_doctor_id=slot["doctor_id"], uploaded_by=user.user_id)
            case_id = case["id"]
            file.filename = "visit-scan.jpg" if file.content_type == "image/jpeg" else "visit-scan.png"
        try:
            if file:
                save_validated_scan(case_id, file, user, scan, visit_only=True)
            appointment = db.create_appointment({
                "case_id": case_id, "patient_id": patient["id"], "doctor_id": slot["doctor_id"],
                "appointment_date": day.isoformat(), "start_time": start, "end_time": end,
                "consultation_location": slot.get("location"), "status": "scheduled", "timezone": "Asia/Kolkata",
            })
        except Exception as exc:
            if file:
                try:
                    images = db.get_case_images(case_id)
                    if db.discard_unbooked_upload(case_id, case["case_code"], user.user_id):
                        for image in images:
                            get_storage_service().delete_object(image["storage_path"])
                except Exception:
                    logging.error("Visit upload cleanup requires review for case %s", case_id)
            if isinstance(exc, ConflictError):
                raise HTTPException(409, "The visit could not be confirmed. Check your appointments before retrying.") from exc
            raise
    appointment["doctor_name"] = slot.get("doctor_name")
    appointment["case_code"] = case["case_code"] if file else context["case_code"]
    db.log_audit(user.user_id, "patient", "book_visit", "appointment", appointment["id"])
    return {"appointment": appointment}
