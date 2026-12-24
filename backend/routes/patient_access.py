"""First-time activation for a single, clinic-registered patient."""

from datetime import date
import logging
import secrets
import smtplib
import ssl
import time
import uuid
from email.message import EmailMessage
from threading import Lock
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, EmailStr, Field

from backend.config import get_settings
from backend.routes.admin import _provision_auth_account
from backend.services.auth_service import (
    AuthenticatedUser,
    create_local_access_token,
    hash_password,
    verify_password,
)
from backend.services.db_service import ConflictError, get_db_service
from backend.services.storage_service import get_storage_service

router = APIRouter(prefix="/api/v1/patient-access", tags=["Patient access"])
_lock = Lock()
# Short-lived challenges are local to this development API process.
_codes: dict[str, tuple[float, str, str, int]] = {}


class Contact(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=7, max_length=25)


class Activation(Contact):
    code: str = Field(pattern=r"^[0-9]{6}$")
    pin: str = Field(pattern=r"^[0-9]{6}$")


def _send_code(email: str, code: str):
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.gmail_user
    message["To"] = email
    message["Subject"] = "CareSync patient sign-in code"
    message.set_content(f"Your CareSync verification code is {code}. It expires in 10 minutes. "
                        "Use it only on the sign-in page. If you did not request it, ignore this email.")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=15) as smtp:
            smtp.login(settings.gmail_user.strip(), settings.gmail_app_password.get_secret_value().replace(" ", ""))
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        logging.warning("Patient activation email could not be sent.")


def _match(data: Contact):
    from backend.routes.auth import phone_digits
    db = get_db_service()
    email = str(data.email).lower()
    patient = db.unlinked_patient(email)
    phone = phone_digits(data.phone)
    if patient and len(phone) >= 7 and phone == phone_digits(patient["phone"]) and not db.get_profile_by_email(email):
        return patient
    return None


@router.post("/code")
def request_code(data: Contact, background: BackgroundTasks):
    settings = get_settings()
    if settings.email_provider != "gmail" or settings.email_dev_preview or not settings.gmail_app_password.get_secret_value():
        raise HTTPException(503, "Email activation is unavailable. Contact the clinic.")
    email = str(data.email).lower()
    patient = _match(data)
    if patient:
        now = time.monotonic()
        with _lock:
            for key in [k for k, v in _codes.items() if v[0] <= now]:
                del _codes[key]
            if email not in _codes and len(_codes) < 1000:
                code = f"{secrets.randbelow(1000000):06d}"
                _codes[email] = (now + 600, patient["id"], code, 5)
                background.add_task(_send_code, email, code)
    return {"status": "requested"}


@router.post("/activate")
def activate(data: Activation):
    email = str(data.email).lower()
    with _lock:
        entry = _codes.get(email)
        if not entry or entry[0] <= time.monotonic() or entry[3] <= 0:
            raise HTTPException(400, "Code unavailable or expired. Request a new code after 10 minutes.")
        expires, patient_id, code, attempts = entry
        _codes[email] = (expires, patient_id, code, attempts - 1)
        if not secrets.compare_digest(code, data.code):
            raise HTTPException(400, "Check the verification code.")
        del _codes[email]
    patient = _match(data)
    if not patient or patient["id"] != patient_id:
        raise HTTPException(400, "Contact the clinic to verify your patient record.")
    db = get_db_service()
    uid = _provision_auth_account(email, data.pin, patient["full_name"])
    profile = db.create_profile(email=email, full_name=patient["full_name"], phone=patient["phone"],
                                role="patient", profile_id=uid, password_hash=None if uid else hash_password(data.pin))
    db.link_patient_profile(patient_id, profile["id"])
    db.log_audit(profile["id"], "patient", "activate_account_pin", "patient", patient_id)
    return {"status": "activated"}


class CheckReportRequest(BaseModel):
    email: EmailStr
    phone: str = Field(min_length=7, max_length=25)


@router.post("/check-report")
def check_patient_report(payload: CheckReportRequest):
    """Direct chatbot lookup for patient MRI reports using email and phone number."""
    from backend.routes.auth import phone_digits

    db = get_db_service()
    email = str(payload.email).strip().lower()
    all_patients = [
        p for p in db.list_patients(limit=500)
        if (p.get("email") or "").strip().lower() == email
    ]
    if not all_patients:
        return {
            "found": False,
            "status": "no_record",
            "message": (
                "You have not taken an MRI scan from our end, your data is not there. "
                "Please upload your document to book your appointment."
            ),
        }

    entered_digits = phone_digits(payload.phone)
    matching_patients = [
        p for p in all_patients
        if len(entered_digits) >= 7 and phone_digits(p.get("phone")) == entered_digits
    ]
    if not matching_patients:
        raise HTTPException(
            status_code=401,
            detail="Email and phone number did not match our clinic records.",
        )

    cases = []
    for p in matching_patients:
        for c in db.list_cases(patient_id=p["id"], limit=20):
            cases.append((p, c))

    if not cases:
        return {
            "found": True,
            "status": "no_scan",
            "patient_name": matching_patients[0]["full_name"],
            "message": (
                "You have not taken an MRI scan from our end, your data is not there. "
                "Please upload your document to book your appointment."
            ),
        }

    approved_pairs = [(p, c) for p, c in cases if c.get("report_status") == "approved"]
    if not approved_pairs:
        p0, c0 = cases[0]
        return {
            "found": True,
            "status": "pending_review",
            "patient_name": p0["full_name"],
            "case_code": c0["case_code"],
            "message": "Your MRI scan is currently under doctor review. Please check back once your doctor approves your report.",
        }

    patient, latest_case = approved_pairs[0]
    pred = db.get_ml_prediction(latest_case["id"])
    rep = db.get_report(latest_case["id"])
    appts = [
        a
        for a in db.list_appointments(patient_id=patient["id"])
        if a.get("case_id") == latest_case["id"] and a.get("status") in {"scheduled", "rescheduled"}
    ]
    appt = appts[0] if appts else None

    pdf_token = create_local_access_token(
        AuthenticatedUser(
            user_id=patient.get("profile_id") or patient["id"],
            email=email,
            full_name=patient["full_name"],
            role="patient",
            patient_id=patient["id"],
        ),
        expires_hours=1,
    )

    if appt:
        status_code = "scheduled"
        msg = "Your consultation has been scheduled. Please check the date and time below."
    elif (pred or {}).get("ensemble_class") == "notumor":
        status_code = "no_tumor"
        msg = "Your doctor has approved your MRI report."
    else:
        status_code = "followup"
        msg = "Your doctor has reviewed your MRI. Contact your clinic to discuss next steps."

    return {
        "found": True,
        "status": status_code,
        "patient_name": patient["full_name"],
        "case_id": latest_case["id"],
        "case_code": latest_case["case_code"],
        "message": msg,
        "doctor_report_text": rep.get("doctor_report_text") if rep else None,
        "doctor_recommendations": rep.get("doctor_recommendations") if rep else None,
        "approved_at": rep.get("approved_at") if rep else None,
        "appointment": appt,
        "pdf_token": pdf_token if rep and rep.get("pdf_storage_path") else None,
    }


def _fallback_slots(db) -> list[tuple[tuple[str, str, str], dict]]:
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    doctors = db.list_doctors()
    if not doctors:
        return []
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    results = []
    for doc in doctors:
        for offset in (0, 1, 2):
            d = (now.date() + timedelta(days=offset)).isoformat()
            for start, end in (("10:00", "10:30"), ("17:00", "17:30"), ("18:30", "19:00")):
                if datetime.fromisoformat(f"{d}T{start}").replace(tzinfo=ZoneInfo("Asia/Kolkata")) > now:
                    results.append(
                        (
                            (d, start, end),
                            {
                                "doctor_id": doc["id"],
                                "doctor_name": doc.get("full_name") or "Assigned Doctor",
                                "location": doc.get("consultation_location") or doc.get("room_number") or "Neurology Outpatient Clinic",
                            },
                        )
                    )
    return results


DAILY_DOCTOR_LIMIT = 20


def _daily_booked_counts(db) -> dict[tuple[str, str], int]:
    counts: dict[tuple[str, str], int] = {}
    for a in db.list_appointments():
        if a.get("status") == "cancelled":
            continue
        key = (a.get("doctor_id") or "", a.get("appointment_date") or "")
        counts[key] = counts.get(key, 0) + 1
    return counts


@router.get("/slots")
def list_public_slots():
    """List active doctors and open consultation slots for the next 7 days (max 20/doctor/day)."""
    from backend.routes.patient_visits import _choices

    db = get_db_service()
    doctors = [
        {
            "id": doc["id"],
            "full_name": doc.get("full_name") or "Doctor",
            "specialization": doc.get("specialization") or "Neurology",
            "consultation_location": doc.get("consultation_location") or doc.get("room_number") or "Outpatient Clinic",
        }
        for doc in db.list_doctors()
    ]
    booked_counts = _daily_booked_counts(db)
    raw_slots = list(_choices(""))
    if not raw_slots:
        raw_slots = _fallback_slots(db)
    seen = set()
    slots = []
    for (d, start, end), meta in sorted(raw_slots, key=lambda item: item[0]):
        doc_id = meta.get("doctor_id") or ""
        used = booked_counts.get((doc_id, d), 0)
        if used >= DAILY_DOCTOR_LIMIT:
            continue
        key = (d, start, end, doc_id)
        if key in seen:
            continue
        seen.add(key)
        slots.append(
            {
                "day": d,
                "start": start,
                "end": end,
                "doctor_id": doc_id,
                "doctor_name": meta.get("doctor_name") or "Assigned Doctor",
                "location": meta.get("location") or "Outpatient Clinic",
                "remaining": DAILY_DOCTOR_LIMIT - used,
            }
        )
    return {"daily_limit": DAILY_DOCTOR_LIMIT, "doctors": doctors, "slots": slots}


@router.post("/request-appointment", status_code=201)
def request_appointment_with_document(
    email: EmailStr = Form(...),
    phone: str = Form(..., min_length=7, max_length=25),
    full_name: str = Form(..., min_length=2, max_length=120),
    day: date = Form(...),
    start: str = Form(...),
    end: str = Form(...),
    file: UploadFile = File(...),
):
    """Upload an external PDF/MRI image and send an appointment booking directly to a doctor."""
    from backend.routes.patient_visits import _booking_lock, _choices

    allowed_types = {"application/pdf", "image/jpeg", "image/png"}
    content_type = (file.content_type or "").lower()
    filename_lower = (file.filename or "").lower()
    if content_type not in allowed_types and not (
        filename_lower.endswith(".pdf") or filename_lower.endswith(".jpg") or filename_lower.endswith(".jpeg") or filename_lower.endswith(".png")
    ):
        raise HTTPException(status_code=400, detail="Please upload a PDF, JPEG, or PNG document.")

    raw_bytes = file.file.read(15 * 1024 * 1024 + 1)
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded document must be 15 MB or smaller.")

    db = get_db_service()
    norm_email = str(email).strip().lower()
    patient = db.get_patient_by_email(norm_email)

    with _booking_lock:
        matches = [s for key, s in _choices(patient["id"] if patient else "", day) if key == (day.isoformat(), start, end)]
        if not matches:
            matches = [s for key, s in _fallback_slots(db) if key == (day.isoformat(), start, end)]
        if not matches:
            raise HTTPException(status_code=409, detail="That slot is no longer available. Please pick another time.")
        preferred_doc = patient["assigned_doctor_id"] if patient else None
        booked_counts = _daily_booked_counts(db)
        open_matches = [s for s in matches if booked_counts.get((s["doctor_id"], day.isoformat()), 0) < DAILY_DOCTOR_LIMIT]
        if not open_matches:
            raise HTTPException(
                status_code=409,
                detail="Daily limit reached: doctors already have 20 appointments on this date. Please pick another day.",
            )
        slot = min(open_matches, key=lambda s: (s["doctor_id"] != preferred_doc, s["doctor_id"]))

        if not patient:
            patient_code = f"PAT-{uuid.uuid4().hex[:8].upper()}"
            patient = db.create_patient(
                {
                    "patient_code": patient_code,
                    "full_name": full_name.strip(),
                    "age": 0,
                    "gender": None,
                    "phone": phone.strip(),
                    "email": norm_email,
                    "assigned_doctor_id": slot["doctor_id"],
                    "clinical_notes": "External document uploaded via CareSync Assistant.",
                }
            )

        case_code = f"EXT-{uuid.uuid4().hex[:10].upper()}"
        case = db.create_case(
            case_code=case_code,
            patient_id=patient["id"],
            assigned_doctor_id=slot["doctor_id"],
            clinical_notes=f"External document ({file.filename or 'document'}) uploaded by patient for consultation.",
        )

        ext = ".pdf" if (content_type == "application/pdf" or filename_lower.endswith(".pdf")) else (
            ".png" if (content_type == "image/png" or filename_lower.endswith(".png")) else ".jpg"
        )
        resolved_ct = "application/pdf" if ext == ".pdf" else ("image/png" if ext == ".png" else "image/jpeg")
        storage_path = f"external/{case['id']}/document{ext}"
        get_storage_service().upload_bytes(storage_path, raw_bytes, resolved_ct)

        try:
            appointment = db.create_appointment(
                {
                    "case_id": case["id"],
                    "patient_id": patient["id"],
                    "doctor_id": slot["doctor_id"],
                    "appointment_date": day.isoformat(),
                    "start_time": start,
                    "end_time": end,
                    "consultation_location": slot.get("location"),
                    "status": "scheduled",
                    "timezone": "Asia/Kolkata",
                    "notes": f"External document uploaded: {file.filename or 'document'}",
                }
            )
        except Exception as exc:
            if isinstance(exc, ConflictError):
                raise HTTPException(status_code=409, detail="That slot was just booked. Please select another slot.") from exc
            raise

    appointment["doctor_name"] = slot.get("doctor_name")
    appointment["case_code"] = case_code
    db.log_audit(patient["id"], "patient", "external_upload_book", "appointment", appointment["id"])
    return {
        "appointment": appointment,
        "case_code": case_code,
        "message": "Your document has been uploaded and your appointment has been sent to the doctor.",
    }


@router.get("/pass")
def render_personal_patient_pass(token: str):
    """Single dynamic HTML endpoint rendering a patient's personal appointment & report pass."""
    import html as _html
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI
    from fastapi.responses import HTMLResponse
    from backend.services.auth_service import decode_token

    try:
        user = decode_token(token)
    except HTTPException:
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:48px;text-align:center;color:#0F172A'>"
            "<h2>Link expired or invalid</h2><p>Please open CareSync Assistant on our website with your email and phone number.</p></body></html>",
            status_code=401,
        )

    db = get_db_service()
    cases = db.list_cases(patient_id=user.patient_id, limit=10) if user.patient_id else []
    approved_cases = [c for c in cases if c.get("report_status") == "approved"]
    latest_case = approved_cases[0] if approved_cases else (cases[0] if cases else None)
    rep = db.get_report(latest_case["id"]) if approved_cases else None
    if rep and rep.get("status") != "approved":
        rep = None
    appts = db.list_appointments(patient_id=user.patient_id) if user.patient_id else []
    appt = next((a for a in appts if a.get("status") in {"scheduled", "rescheduled"}), appts[0] if appts else None)

    countdown = "Report Ready"
    if appt and appt.get("appointment_date"):
        try:
            d = _dt.fromisoformat(appt["appointment_date"]).date()
            diff = (d - _dt.now(_ZI("Asia/Kolkata")).date()).days
            countdown = "Today" if diff == 0 else ("1 day left" if diff == 1 else (f"{diff} days left" if diff > 1 else "Past appointment"))
        except Exception:
            countdown = "Scheduled"

    name = _html.escape(user.full_name)
    case_code = _html.escape((latest_case or {}).get("case_code", "N/A"))
    doc_name = _html.escape((appt or {}).get("doctor_name") or (latest_case or {}).get("doctor_name") or "Attending Physician")
    appt_date = _html.escape((appt or {}).get("appointment_date", "No appointment required"))
    appt_time = _html.escape(f"{appt['start_time']} – {appt['end_time']} IST" if appt and appt.get("start_time") else "—")
    location = _html.escape((appt or {}).get("consultation_location") or "CareSync MRI Consultation Suite")
    pdf_btn = (
        f'<a href="/api/v1/reports/{latest_case["id"]}/pdf?token={_html.escape(token)}" '
        'style="display:inline-flex;align-items:center;gap:8px;padding:13px 24px;background:#2563EB;color:#fff;'
        'text-decoration:none;border-radius:12px;font-weight:600;font-size:14px">Download Approved PDF Report &darr;</a>'
        if latest_case and rep and rep.get("status") == "approved" else ""
    )

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CareSync MRI — Personal Appointment Pass</title></head>
<body style="margin:0;min-height:100vh;background:linear-gradient(135deg,#EFF6FF 0%,#F8FAFC 55%,#E0F2FE 100%);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#0F172A;display:flex;align-items:center;justify-content:center;padding:24px">
<main style="width:100%;max-width:580px;background:#fff;border-radius:28px;overflow:hidden;border:1px solid #E2E8F0;box-shadow:0 24px 60px -20px rgba(15,23,42,0.16)">
  <header style="padding:28px 32px;background:linear-gradient(135deg,#0B1F3A 0%,#102A50 100%);color:#fff;border-top:5px solid #3B82F6">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:12px">
      <strong style="font-size:19px">CareSync <span style="color:#93C5FD">MRI</span></strong>
      <span style="padding:5px 12px;background:#DBEAFE;color:#1E40AF;border-radius:999px;font-size:11px;font-weight:700">{_html.escape(countdown)}</span>
    </div>
    <h1 style="margin:18px 0 4px;font-size:26px;letter-spacing:-0.025em">Hello, {name}</h1>
    <p style="margin:0;color:#BFDBFE;font-size:14px">Your private appointment pass &amp; approved report access</p>
  </header>
  <section style="padding:28px 32px">
    <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:16px;overflow:hidden">
      <div style="display:flex;justify-content:space-between;padding:13px 18px;border-bottom:1px solid #E2E8F0;font-size:14px"><span style="color:#64748B">Case ID</span><strong>{case_code}</strong></div>
      <div style="display:flex;justify-content:space-between;padding:13px 18px;border-bottom:1px solid #E2E8F0;font-size:14px"><span style="color:#64748B">Doctor</span><strong>{doc_name}</strong></div>
      <div style="display:flex;justify-content:space-between;padding:13px 18px;border-bottom:1px solid #E2E8F0;font-size:14px"><span style="color:#64748B">Appointment Date</span><strong>{appt_date}</strong></div>
      <div style="display:flex;justify-content:space-between;padding:13px 18px;border-bottom:1px solid #E2E8F0;font-size:14px"><span style="color:#64748B">Time Slot</span><strong>{appt_time}</strong></div>
      <div style="display:flex;justify-content:space-between;padding:13px 18px;font-size:14px"><span style="color:#64748B">Location</span><strong>{location}</strong></div>
    </div>
    <div style="margin-top:24px;text-align:center">{pdf_btn}</div>
    <p style="margin:22px 0 0;font-size:12px;color:#64748B;text-align:center">This link is private and generated solely for {name}. For questions, open CareSync Assistant on our website.</p>
  </section>
</main></body></html>"""
    return HTMLResponse(page)
