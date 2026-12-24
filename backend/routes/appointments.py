"""Doctor availability and appointment scheduling endpoints (Asia/Kolkata default)."""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.services.auth_service import AuthenticatedUser, require_roles
from backend.services.db_service import ConflictError, NotFoundError, get_db_service
from backend.services.email_service import send_patient_notification

router = APIRouter(prefix="/api/v1", tags=["Appointments"])


class AvailabilitySlotRequest(BaseModel):
    available_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    is_blocked: bool = False
    block_reason: Optional[str] = Field(default=None, max_length=300)


class AppointmentCreateRequest(BaseModel):
    case_id: str
    patient_id: str
    doctor_id: Optional[str] = None
    appointment_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    consultation_location: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=1000)


class AppointmentPatchRequest(BaseModel):
    appointment_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    end_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    status: Optional[str] = Field(default=None, pattern="^(scheduled|rescheduled|cancelled|completed)$")
    consultation_location: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=1000)


@router.get("/doctors/{doctor_id}/availability")
def get_availability(
    doctor_id: str,
    date_from: Optional[str] = Query(default=None),
    _: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    slots = db.get_doctor_availability(doctor_id=doctor_id, date_from=date_from)
    booked = db.list_appointments(doctor_id=doctor_id)
    active_booked = [
        {
            "appointment_date": a["appointment_date"],
            "start_time": a["start_time"],
            "end_time": a["end_time"],
            "status": a["status"],
        }
        for a in booked
        if a["status"] in {"scheduled", "rescheduled"}
    ]
    return {"doctor_id": doctor_id, "timezone": "Asia/Kolkata", "availability": slots, "booked_slots": active_booked}


@router.put("/doctors/{doctor_id}/availability")
def set_availability(
    doctor_id: str,
    payload: AvailabilitySlotRequest,
    user: AuthenticatedUser = Depends(require_roles("doctor")),
) -> dict:
    if user.doctor_id != doctor_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Doctors can only manage their own availability.")
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="end_time must be after start_time.")

    db = get_db_service()
    slot = db.upsert_doctor_availability(
        doctor_id=doctor_id,
        available_date=payload.available_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        is_blocked=payload.is_blocked,
        block_reason=payload.block_reason,
    )
    return {"slot": slot}


@router.post("/appointments", status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreateRequest,
    user: AuthenticatedUser = Depends(require_roles("doctor")),
) -> dict:
    doctor_id = payload.doctor_id or user.doctor_id
    if not doctor_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="doctor_id is required.")
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="end_time must be after start_time.")

    db = get_db_service()
    day_count = sum(
        1
        for a in db.list_appointments(doctor_id=doctor_id)
        if a.get("appointment_date") == payload.appointment_date and a.get("status") != "cancelled"
    )
    if day_count >= 20:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Daily limit reached: this doctor already has 20 appointments on this date.",
        )
    try:
        appt = db.create_appointment(
            {
                "case_id": payload.case_id,
                "patient_id": payload.patient_id,
                "doctor_id": doctor_id,
                "appointment_date": payload.appointment_date,
                "start_time": payload.start_time,
                "end_time": payload.end_time,
                "timezone": "Asia/Kolkata",
                "status": "scheduled",
                "consultation_location": payload.consultation_location,
                "notes": payload.notes,
            }
        )
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.log_audit(user.user_id, user.role, "create_appointment", "appointment", appt["id"])
    return {"appointment": appt}


def _mark_expired_appointments(appts: list[dict]) -> list[dict]:
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    result = []
    for a in appts:
        status_val = a.get("status")
        if status_val in {"scheduled", "rescheduled"}:
            d = a.get("appointment_date")
            end = (a.get("end_time") or "23:59")[:5]
            try:
                end_dt = datetime.fromisoformat(f"{d}T{end}").replace(tzinfo=ZoneInfo("Asia/Kolkata"))
                if end_dt < now:
                    a = {**a, "status": "expired"}
            except Exception:
                pass
        result.append(a)
    return result


@router.get("/appointments")
def list_appointments(
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    if user.role == "patient":
        if not user.patient_id:
            return {"appointments": []}
        appts = db.list_appointments(patient_id=user.patient_id)
    elif user.role == "doctor":
        appts = db.list_appointments(doctor_id=user.doctor_id)
    else:
        appts = db.list_appointments()
    return {"appointments": _mark_expired_appointments(appts)}


@router.patch("/appointments/{appointment_id}")
def update_appointment(
    appointment_id: str,
    payload: AppointmentPatchRequest,
    user: AuthenticatedUser = Depends(require_roles("doctor")),
) -> dict:
    db = get_db_service()
    existing = db.get_appointment(appointment_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found.")
    if user.doctor_id and existing["doctor_id"] != user.doctor_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify another doctor's appointment.")

    updates = payload.model_dump(exclude_none=True)
    if (payload.appointment_date or payload.start_time) and "status" not in updates:
        updates["status"] = "rescheduled"

    try:
        updated = db.update_appointment(appointment_id, updates)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    if updated["status"] == "rescheduled":
        case = db.get_case(updated["case_id"])
        if case:
            send_patient_notification(case=case, appointment=updated, is_reschedule=True)

    db.log_audit(user.user_id, user.role, "update_appointment", "appointment", appointment_id, updates)
    return {"appointment": updated}
