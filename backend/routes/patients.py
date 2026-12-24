"""Patient registration and retrieval endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field

from backend.services.auth_service import AuthenticatedUser, require_roles
from backend.services.db_service import ConflictError, get_db_service

router = APIRouter(prefix="/api/v1/patients", tags=["Patients"])


class PatientCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    patient_code: Optional[str] = Field(default=None, max_length=40, description="Auto-generated if omitted")
    age: Optional[int] = Field(default=0, ge=0, le=130)
    gender: Optional[str] = Field(default=None, pattern="^(Male|Female|Other|Prefer not to say)$")
    phone: str = Field(min_length=7, max_length=25)
    email: EmailStr
    assigned_doctor_id: str
    clinical_notes: Optional[str] = Field(default=None, max_length=2000)


@router.post("", status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: PatientCreateRequest,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    doctor = db.get_doctor_by_id(payload.assigned_doctor_id)
    if not doctor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assigned doctor not found.")

    patient_code = (
        payload.patient_code.strip()
        if payload.patient_code and payload.patient_code.strip()
        else f"PAT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    )

    try:
        patient = db.create_patient(
            {
                "patient_code": patient_code,
                "full_name": payload.full_name.strip(),
                "age": payload.age if payload.age is not None else 0,
                "gender": payload.gender,
                "phone": payload.phone.strip(),
                "email": str(payload.email).strip().lower(),
                "assigned_doctor_id": payload.assigned_doctor_id,
                "clinical_notes": payload.clinical_notes,
                "created_by": user.user_id,
            }
        )
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.log_audit(user.user_id, user.role, "register_patient", "patient", patient["id"])
    return {"patient": patient}


@router.get("")
def list_patients(
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUser = Depends(require_roles("technician", "doctor")),
) -> dict:
    db = get_db_service()
    patients = db.list_patients(search=search, limit=limit, offset=offset)
    return {"patients": patients, "count": len(patients), "limit": limit, "offset": offset}


@router.get("/{patient_id}")
def get_patient_detail(
    patient_id: str,
    user: AuthenticatedUser = Depends(require_roles("technician", "doctor", "patient")),
) -> dict:
    if user.role == "patient" and user.patient_id != patient_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized access to another patient's record.")

    db = get_db_service()
    patient = db.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return {"patient": patient}
