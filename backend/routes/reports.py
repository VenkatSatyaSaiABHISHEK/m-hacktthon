"""Report draft editing, doctor approval, PDF download, and release endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from backend.services.auth_service import AuthenticatedUser, require_roles
from backend.services.db_service import ConflictError, NotFoundError, get_db_service
from backend.services.email_service import send_patient_notification
from backend.services.pdf_service import build_and_store_report_pdf
from backend.services.storage_service import StorageError, get_storage_service

router = APIRouter(prefix="/api/v1/reports", tags=["Reports"])


class ReportDraftUpdateRequest(BaseModel):
    doctor_report_text: str = Field(min_length=10, max_length=20000)
    clinical_observations: Optional[str] = Field(default=None, max_length=5000)
    doctor_recommendations: Optional[str] = Field(default=None, max_length=5000)
    release_heatmaps_to_patient: bool = False


class ReportApproveRequest(BaseModel):
    doctor_report_text: str = Field(min_length=10, max_length=20000)
    clinical_observations: Optional[str] = Field(default=None, max_length=5000)
    doctor_recommendations: Optional[str] = Field(default=None, max_length=5000)
    release_heatmaps_to_patient: bool = False
    schedule_appointment: bool = True
    attach_pdf: Optional[bool] = None
    appointment_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    end_time: Optional[str] = Field(default=None, pattern=r"^\d{2}:\d{2}(:\d{2})?$")
    consultation_location: Optional[str] = Field(default=None, max_length=300)
    appointment_notes: Optional[str] = Field(default=None, max_length=1000)


@router.get("/{case_id}")
def get_case_report(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    case = db.get_report_context(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if user.role == "patient" and (not user.patient_id or case["patient_id"] != user.patient_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized access.")

    report = case["report"]
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not yet generated.")

    if user.role == "patient":
        if report["status"] != "approved":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Report is awaiting doctor approval.")
        return {
            "report": {
                "id": report["id"],
                "case_id": report["case_id"],
                "status": report["status"],
                "doctor_report_text": report.get("doctor_report_text"),
                "clinical_observations": report.get("clinical_observations"),
                "doctor_recommendations": report.get("doctor_recommendations"),
                "approved_at": report.get("approved_at"),
                "release_heatmaps_to_patient": report.get("release_heatmaps_to_patient", False),
                "has_pdf": bool(report.get("pdf_storage_path")),
            }
        }
    return {"report": report}


@router.put("/{case_id}/draft")
def save_doctor_draft(
    case_id: str,
    payload: ReportDraftUpdateRequest,
    user: AuthenticatedUser = Depends(require_roles("doctor")),
) -> dict:
    db = get_db_service()
    try:
        report = db.save_doctor_draft_report(
            case_id=case_id,
            doctor_report_text=payload.doctor_report_text,
            clinical_observations=payload.clinical_observations,
            doctor_recommendations=payload.doctor_recommendations,
            release_heatmaps_to_patient=payload.release_heatmaps_to_patient,
            editor_id=user.user_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.update_case_stage(case_id, "awaiting_review", "Doctor Draft Saved", 100, review_status="in_review")
    db.log_audit(user.user_id, user.role, "save_report_draft", "report", report["id"])
    return {"report": report}


@router.post("/{case_id}/approve")
def approve_report_and_schedule(
    case_id: str,
    payload: ReportApproveRequest,
    user: AuthenticatedUser = Depends(require_roles("doctor")),
) -> dict:
    if not user.doctor_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only provisioned doctors can approve reports.")
    if payload.schedule_appointment:
        if not payload.appointment_date or not payload.start_time or not payload.end_time:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Appointment date and time slot are required when scheduling.")
        if payload.end_time <= payload.start_time:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Appointment end_time must be after start_time.")

    db = get_db_service()
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    try:
        report, appointment, already_approved = db.approve_report_and_book_appointment(
            case_id=case_id,
            doctor_id=user.doctor_id,
            doctor_report_text=payload.doctor_report_text,
            clinical_observations=payload.clinical_observations,
            doctor_recommendations=payload.doctor_recommendations,
            release_heatmaps_to_patient=payload.release_heatmaps_to_patient,
            appointment_date=payload.appointment_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            consultation_location=payload.consultation_location or case.get("doctor_location"),
            appointment_notes=payload.appointment_notes,
            schedule_appointment=payload.schedule_appointment,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    # Generate PDF if not yet generated
    if not report.get("pdf_storage_path"):
        images = db.get_case_images(case_id)
        mri_path = images[0]["storage_path"] if images else None
        pdf_path = build_and_store_report_pdf(case, report, appointment, mri_storage_path=mri_path)
        db.set_report_pdf_path(case_id, pdf_path)
        report = db.get_report(case_id) or report

    # Send or preview patient email notification (deduplicated)
    notification = send_patient_notification(
        case=case,
        appointment=appointment,
        is_reschedule=False,
        force_attach_pdf=payload.attach_pdf,
    )

    db.log_audit(
        user.user_id,
        user.role,
        "approve_report",
        "report",
        report["id"],
        {"case_id": case_id, "appointment_id": appointment["id"] if appointment else None, "idempotent": already_approved},
    )

    return {
        "report": report,
        "appointment": appointment,
        "notification": notification,
        "already_approved": already_approved,
    }


@router.get("/{case_id}/pdf")
def download_approved_report_pdf(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> Response:
    db = get_db_service()
    storage = get_storage_service()
    case = db.get_report_context(case_id, pdf_only=True)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if user.role == "patient" and (not user.patient_id or case["patient_id"] != user.patient_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized PDF access.")

    report = case["report"]
    if not report or report["status"] != "approved" or not report.get("pdf_storage_path"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approved PDF report not available.")

    try:
        pdf_bytes = storage.download_bytes(report["pdf_storage_path"])
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    filename = f"MarsShotX_Report_{case['case_code']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store"},
    )

@router.post("/{case_id}/send-pdf")
def send_approved_pdf(case_id: str, user: AuthenticatedUser = Depends(require_roles("doctor"))):
    """Explicit doctor-initiated delivery for previously approved reports."""
    db = get_db_service()
    case = db.get_case(case_id)
    report = db.get_report(case_id)
    if not case or not report or report.get("status") != "approved":
        raise HTTPException(404, "Approved report not found.")
    if not user.doctor_id or report.get("approved_by") != user.doctor_id:
        raise HTTPException(403, "Only the approving doctor can resend this report.")
    if not report.get("pdf_storage_path"):
        raise HTTPException(409, "No approved PDF is available.")
    try:
        notification = send_patient_notification(case, None, resend_pdf=True)
    except ValueError as exc:
        raise HTTPException(409, "PDF delivery requires a no-tumour report without a scheduled visit.") from exc
    db.log_audit(user.user_id, user.role, "send_approved_pdf", "report", report["id"])
    return {"notification": notification}
