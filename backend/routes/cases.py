"""MRI Case management, upload, background analysis, predictions, and Grad-CAM endpoints."""

from __future__ import annotations

import hashlib
from io import BytesIO
from PIL import Image
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field

from backend.ml.preprocessing import ImageValidationError, validate_and_load_image
from backend.services.auth_service import AuthenticatedUser, require_roles
from backend.services.db_service import get_db_service
from backend.services.storage_service import StorageError, get_storage_service
from backend.workers.analysis_worker import enqueue_case_analysis

router = APIRouter(prefix="/api/v1/cases", tags=["MRI Cases"])


class CaseCreateRequest(BaseModel):
    patient_id: str
    assigned_doctor_id: Optional[str] = None
    clinical_notes: Optional[str] = Field(default=None, max_length=2000)


def _assert_case_access(user: AuthenticatedUser, case: dict) -> None:
    if case.get("case_code", "").startswith("VISIT-") and (
        user.role != "doctor" or not user.doctor_id or user.doctor_id != case.get("assigned_doctor_id")
    ):
        raise HTTPException(403, "Only the assigned doctor can access this consultation scan.")
    if user.role == "patient":
        if not user.patient_id or case["patient_id"] != user.patient_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized access to another patient's case.")


@router.post("", status_code=status.HTTP_201_CREATED)
def create_mri_case(
    payload: CaseCreateRequest,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    patient = db.get_patient(payload.patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")

    doctor_id = payload.assigned_doctor_id or patient["assigned_doctor_id"]
    case_code = f"MSX-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    case = db.create_case(
        case_code=case_code,
        patient_id=patient["id"],
        assigned_doctor_id=doctor_id,
        uploaded_by=user.user_id,
        clinical_notes=payload.clinical_notes or patient.get("clinical_notes"),
    )
    db.log_audit(user.user_id, user.role, "create_case", "mri_case", case["id"])
    return {"case": case}


@router.post("/{case_id}/upload")
def upload_mri_image(
    case_id: str,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    existing = get_db_service().get_case(case_id)
    if existing and existing["case_code"].startswith("VISIT-"):
        raise HTTPException(409, "Consultation uploads cannot be replaced.")
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return save_validated_scan(case_id, file, user, read_validated_scan(file))


def read_validated_scan(file: UploadFile):
    # The sync handler runs storage and database operations off the API event loop.
    image_bytes = file.file.read(15 * 1024 * 1024 + 1)
    if len(image_bytes) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Choose a scan smaller than 15 MB.")
    try:
        rgb_img = validate_and_load_image(image_bytes)
    except ImageValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return image_bytes, rgb_img


def save_validated_scan(case_id: str, file: UploadFile, user: AuthenticatedUser, scan, *, visit_only=False) -> dict:
    db = get_db_service()
    storage = get_storage_service()
    image_bytes, rgb_img = scan
    mime_type = file.content_type if file.content_type in {"image/jpeg", "image/png"} else "image/png"
    ext = "jpg" if mime_type == "image/jpeg" else "png"
    sha256 = hashlib.sha256(image_bytes).hexdigest()
    storage_path = f"cases/{case_id}/raw/{uuid.uuid4().hex}.{ext}"

    storage.upload_bytes(storage_path, image_bytes, mime_type)
    try:
        img_record = db.add_mri_image(
            {
                "case_id": case_id,
                "storage_path": storage_path,
                "original_filename": file.filename or f"mri_scan.{ext}",
                "mime_type": mime_type,
                "file_size_bytes": len(image_bytes),
                "width": rgb_img.width,
                "height": rgb_img.height,
                "sha256_hash": sha256,
                "is_valid": True,
                "validation_notes": "Validated JPEG/PNG MRI input.",
                "uploaded_by": user.user_id,
            }
        )
    except Exception:
        if visit_only:
            storage.delete_object(storage_path)
        raise
    if visit_only:
        db.update_case_stage(case_id, "registered", "Saved for consultation", 100)
    else:
        db.update_case_stage(case_id, "uploaded", "Upload Completed", 15)
    db.log_audit(user.user_id, user.role, "upload_mri", "mri_case", case_id, {"sha256": sha256})
    return {"image": img_record, "case_id": case_id, "status": "uploaded"}


@router.post("/{case_id}/analyze")
def start_case_analysis(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    case = db.get_scan_context(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    if not case["files"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please upload an MRI image before starting analysis.")
    if case["case_code"].startswith("VISIT-"):
        raise HTTPException(409, "Consultation scans are excluded from AI analysis.")

    db.update_case_stage(case_id, "validating", "Queued for AI Analysis", 18)
    job_ref = enqueue_case_analysis(case_id)
    db.log_audit(user.user_id, user.role, "start_analysis", "mri_case", case_id, {"job_ref": job_ref})
    return {"case_id": case_id, "job_ref": job_ref, "status": "queued"}


@router.get("")
def list_cases(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    review_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    date: Optional[str] = Query(default=None),
    mine_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    patient_id = user.patient_id if user.role == "patient" else None
    doctor_id = user.doctor_id if (user.role == "doctor" and mine_only) else None

    if user.role == "patient" and not patient_id:
        return {"cases": [], "count": 0}

    cases = db.list_cases(
        patient_id=patient_id,
        doctor_id=doctor_id,
        status=status_filter,
        review_status=review_status,
        search=search,
        date_filter=date,
        limit=limit,
        offset=offset,
    )

    cases = [c for c in cases if not c["case_code"].startswith("VISIT-") or
             (user.role == "doctor" and user.doctor_id and c.get("assigned_doctor_id") == user.doctor_id)]
    # Never expose raw AI predictions to patients
    if user.role == "patient":
        sanitized = []
        for c in cases:
            item = dict(c)
            item.pop("ensemble_class", None)
            item.pop("models_agree", None)
            item.pop("low_confidence_flag", None)
            sanitized.append(item)
        cases = sanitized

    return {"cases": cases, "count": len(cases), "limit": limit, "offset": offset}


@router.get("/{case_id}")
def get_case_detail(
    case_id: str,
    review: bool = False,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    if review:
        if user.role not in {"doctor", "technician"}:
            raise HTTPException(status_code=403, detail="Staff review only.")
        workspace = db.get_case_review(case_id)
        if not workspace:
            raise HTTPException(status_code=404, detail="Case not found.")
        _assert_case_access(user, workspace["case"])
        return workspace
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    _assert_case_access(user, case)

    images = db.get_case_images(case_id)
    report = db.get_report(case_id)

    if user.role == "patient":
        # Patients only see approved reports and never see AI drafts
        approved_report = None
        if report and report.get("status") == "approved":
            approved_report = {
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
        return {"case": case, "images": images, "report": approved_report}

    return {"case": case, "images": images, "report": report}


@router.get("/{case_id}/status")
def get_case_status(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    _assert_case_access(user, case)
    return {
        "case_id": case["id"],
        "case_code": case["case_code"],
        "status": case["status"],
        "current_stage": case["current_stage"],
        "stage_progress": case["stage_progress"],
        "review_status": case["review_status"],
        "error_message": case.get("error_message"),
        "updated_at": case["updated_at"],
    }


@router.get("/{case_id}/predictions")
def get_case_predictions(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    pred = db.get_ml_prediction(case_id)
    if not pred:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ML predictions not yet available for this case.")
    return {"prediction": pred}


@router.get("/{case_id}/heatmaps")
def get_case_heatmaps(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    db = get_db_service()
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    _assert_case_access(user, case)

    if user.role == "patient":
        report = db.get_report(case_id)
        if not report or report.get("status") != "approved":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Heatmaps are not available before doctor approval.")
        heatmaps = db.get_case_heatmaps(case_id, patient_only=True)
    else:
        heatmaps = db.get_case_heatmaps(case_id, patient_only=False)

    return {"heatmaps": heatmaps}


@router.get("/{case_id}/image")
def download_case_mri_image(
    case_id: str,
    thumbnail: bool = False,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> Response:
    db = get_db_service()
    storage = get_storage_service()
    case = db.get_scan_context(case_id, patient=user.role == "patient")
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    _assert_case_access(user, case)

    if user.role == "patient":
        if not case["approved"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="MRI image is available after doctor approval.")

    images = case["files"]
    if not images:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No MRI image found.")

    try:
        data = storage.download_bytes(images[0]["storage_path"])
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if thumbnail:
        with Image.open(BytesIO(data)) as source:
            source.thumbnail((112, 112))
            output = BytesIO()
            source.convert("RGB").save(output, format="JPEG", quality=82)
        return Response(content=output.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})
    return Response(content=data, media_type=images[0]["mime_type"], headers={"Cache-Control": "private, no-store"})


@router.get("/{case_id}/heatmap-file/{model_name}/{map_type}")
def download_heatmap_image(
    case_id: str,
    model_name: str,
    map_type: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> Response:
    db = get_db_service()
    storage = get_storage_service()
    case = db.get_scan_context(case_id, heatmaps=True, patient=user.role == "patient")
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    _assert_case_access(user, case)

    patient_only = user.role == "patient"
    if patient_only:
        if not case["approved"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    heatmaps = case["files"]
    match = next((h for h in heatmaps if h["model_name"] == model_name and h["map_type"] == map_type), None)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Heatmap not found or not released.")

    data = storage.download_bytes(match["storage_path"], match["id"])
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get("/{case_id}/agents")
def get_case_agents(
    case_id: str,
    activity: bool = False,
    _: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    if activity:
        result = db.get_analysis_activity(case_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Case not found.")
        return result
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return db.get_case_agent_runs(case_id)


@router.delete("/{case_id}")
def delete_case(
    case_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "super_admin")),
) -> dict:
    """Allow MRI Team or Super Admin to delete a case and its stored files."""
    db = get_db_service()
    storage = get_storage_service()
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    images = db.get_case_images(case_id)
    heatmaps = db.get_case_heatmaps(case_id)
    for item in (*images, *heatmaps):
        path = item.get("storage_path")
        if path:
            try:
                storage.delete_object(path)
            except Exception:
                pass

    if db._supabase:
        db._supabase.table("mri_cases").delete().eq("id", case_id).execute()
    else:
        with db._lock:
            conn = db._get_conn()
            conn.execute("DELETE FROM mri_cases WHERE id = ?", (case_id,))
            conn.commit()

    db.log_audit(user.user_id, user.role, "delete_case", "mri_case", case_id)
    return {"deleted": True, "case_id": case_id}
