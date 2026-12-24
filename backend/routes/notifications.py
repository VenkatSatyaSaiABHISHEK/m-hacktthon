"""Notification history and retry endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.services.auth_service import AuthenticatedUser, require_roles
from backend.services.db_service import get_db_service
from backend.services.email_service import send_patient_notification

router = APIRouter(prefix="/api/v1/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    if user.role == "patient":
        if not user.patient_id:
            return {"notifications": []}
        return {"notifications": db.list_notifications(patient_id=user.patient_id)}
    return {"notifications": db.list_notifications()}


@router.post("/{notification_id}/retry")
def retry_notification(
    notification_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    notif = db.get_notification(notification_id)
    if not notif:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if not notif.get("case_id") or notif["status"] not in {"preview", "failed"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only preview or failed case notifications can be retried.")

    case = db.get_case(notif["case_id"])
    appt = db.get_appointment(notif["appointment_id"]) if notif.get("appointment_id") else None
    if not case or (notif.get("appointment_id") and (not appt or appt["status"] not in {"scheduled","rescheduled"})):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Associated case or appointment not found.")

    updated = send_patient_notification(
        case=case,
        appointment=appt,
        is_reschedule=bool(appt and appt["status"] == "rescheduled"),
        existing_notification_id=notification_id,
    )
    db.log_audit(user.user_id, user.role, "retry_notification", "notification", notification_id)
    return {"notification": updated}
