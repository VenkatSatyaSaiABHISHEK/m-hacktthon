"""Super Admin management, doctor/staff provisioning, PIN reset, and system health endpoints."""

from __future__ import annotations

from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

from backend.config import get_settings
from backend.ml.model_loader import ModelLoadError, get_model_bundle
from backend.services.auth_service import AuthenticatedUser, hash_password, require_roles
from backend.services.db_service import ConflictError, get_db_service

router = APIRouter(prefix="/api/v1/admin", tags=["Super Admin"])


class CreateDoctorRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    pin: str = Field(pattern=r"^\d{6}$", description="6-digit numeric PIN")
    mri_team_id: Optional[str] = None
    phone: Optional[str] = Field(default=None, max_length=25)
    specialization: str = Field(default="Consultant Neuroradiologist", max_length=120)
    license_number: Optional[str] = Field(default=None, max_length=60)
    department: str = Field(default="Radiology & Neuro-Oncology", max_length=120)
    consultation_location: str = Field(default="MarsShotX Neuro Suite, Floor 2", max_length=200)


class UpsertMriTeamRequest(BaseModel):
    team_name: str = Field(default="MarsShotX MRI Team", min_length=2, max_length=120)
    email: EmailStr
    pin: str = Field(pattern=r"^\d{6}$", description="6-digit numeric PIN")
    phone: Optional[str] = Field(default=None, max_length=25)


class CreateStaffRequest(BaseModel):
    full_name: str = Field(default="MRI Team", min_length=2, max_length=120)
    email: EmailStr
    pin: str = Field(pattern=r"^\d{6}$", description="6-digit numeric PIN")
    phone: Optional[str] = Field(default=None, max_length=25)
    role: str = Field(default="technician", pattern="^technician$")


class AdminResetPinRequest(BaseModel):
    new_pin: str = Field(pattern=r"^\d{6}$", description="New 6-digit numeric PIN")


class AdminUpdateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    specialization: Optional[str] = Field(default=None, max_length=120)
    consultation_location: Optional[str] = Field(default=None, max_length=200)


def _provision_auth_account(email: str, pin: str, full_name: str) -> Optional[str]:
    """Create user in Supabase Auth if configured, returning the Supabase user UUID."""
    settings = get_settings()
    if not settings.is_supabase_configured:
        return None
    from supabase import create_client

    client = create_client(settings.supabase_url, settings.supabase_service_role_key)
    res = client.auth.admin.create_user(
        {
            "email": email,
            "password": pin,
            "email_confirm": True,
            "user_metadata": {"full_name": full_name},
        }
    )
    if not res or not res.user:
        raise RuntimeError("Failed to provision user in Supabase Auth.")
    return res.user.id


@router.get("/overview")
def get_admin_overview(
    _: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    db = get_db_service()
    return db.get_super_admin_overview()


@router.get("/doctors")
def list_admin_doctors(
    _: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    db = get_db_service()
    overview = db.get_super_admin_overview()
    return {"doctors": overview["doctors_status"]}


@router.post("/doctors", status_code=status.HTTP_201_CREATED)
def create_doctor_account(
    payload: CreateDoctorRequest,
    admin: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    db = get_db_service()
    norm_email = str(payload.email).strip().lower()
    if db.get_profile_by_email(norm_email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    display_name = payload.full_name.strip()
    if not display_name.lower().startswith("dr."):
        display_name = f"Dr. {display_name}"

    try:
        supabase_uid = _provision_auth_account(norm_email, payload.pin, display_name)
        profile = db.create_profile(
            email=norm_email,
            full_name=display_name,
            role="doctor",
            password_hash=None if supabase_uid else hash_password(payload.pin),
            phone=payload.phone,
            profile_id=supabase_uid,
        )
        mri_team_id = payload.mri_team_id
        if not mri_team_id:
            teams = db.list_staff(role="technician")
            if teams:
                mri_team_id = teams[0]["id"]

        doctor = db.create_doctor(
            profile_id=profile["id"],
            specialization=payload.specialization,
            license_number=payload.license_number,
            department=payload.department,
            consultation_location=payload.consultation_location,
            mri_team_id=mri_team_id,
        )
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db.log_audit(admin.user_id, admin.role, "create_doctor", "doctor", doctor["id"], {"email": norm_email})
    return {"doctor": doctor}


@router.post("/mri-team", status_code=status.HTTP_201_CREATED)
def create_or_update_mri_team(
    payload: UpsertMriTeamRequest,
    admin: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    """Create the single MRI Team entity credential (or update its PIN if already present)."""
    settings = get_settings()
    db = get_db_service()
    norm_email = str(payload.email).strip().lower()
    existing = db.get_profile_by_email(norm_email)

    if existing:
        if existing["role"] != "technician":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email belongs to a non-MRI-team account.")
        if settings.is_supabase_configured:
            from supabase import create_client

            client = create_client(settings.supabase_url, settings.supabase_service_role_key)
            client.auth.admin.update_user_by_id(existing["id"], {"password": payload.pin})
        else:
            db.update_profile_password(existing["id"], hash_password(payload.pin))
        db.log_audit(admin.user_id, admin.role, "update_mri_team", "profile", existing["id"])
        return {"mri_team": existing, "updated": True}

    supabase_uid = _provision_auth_account(norm_email, payload.pin, payload.team_name.strip())
    profile = db.create_profile(
        email=norm_email,
        full_name=payload.team_name.strip(),
        role="technician",
        password_hash=None if supabase_uid else hash_password(payload.pin),
        phone=payload.phone,
        profile_id=supabase_uid,
    )
    db.log_audit(admin.user_id, admin.role, "create_mri_team", "profile", profile["id"])
    return {"mri_team": profile, "updated": False}


@router.get("/staff")
def list_staff_accounts(
    _: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    db = get_db_service()
    return {"staff": db.list_staff()}


@router.post("/staff", status_code=status.HTTP_201_CREATED)
def create_staff_account(
    payload: CreateStaffRequest,
    admin: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    db = get_db_service()
    norm_email = str(payload.email).strip().lower()
    if db.get_profile_by_email(norm_email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    try:
        supabase_uid = _provision_auth_account(norm_email, payload.pin, payload.full_name.strip())
        profile = db.create_profile(
            email=norm_email,
            full_name=payload.full_name.strip(),
            role=payload.role,
            password_hash=None if supabase_uid else hash_password(payload.pin),
            phone=payload.phone,
            profile_id=supabase_uid,
        )
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db.log_audit(admin.user_id, admin.role, "create_staff", "profile", profile["id"], {"role": payload.role})
    return {"staff": {"id": profile["id"], "email": profile["email"], "full_name": profile["full_name"], "role": profile["role"]}}


@router.post("/users/{profile_id}/reset-pin")
def admin_reset_user_pin(
    profile_id: str,
    payload: AdminResetPinRequest,
    admin: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    settings = get_settings()
    db = get_db_service()
    profile = db.get_profile_by_id(profile_id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found.")

    if settings.is_supabase_configured:
        from supabase import create_client

        client = create_client(settings.supabase_url, settings.supabase_service_role_key)
        client.auth.admin.update_user_by_id(profile_id, {"password": payload.new_pin})
    else:
        db.update_profile_password(profile_id, hash_password(payload.new_pin))

    db.log_audit(admin.user_id, admin.role, "admin_reset_pin", "profile", profile_id)
    return {"status": "ok", "message": f"6-digit PIN updated for {profile['full_name']}."}


@router.patch("/users/{profile_id}")
def admin_update_user(
    profile_id: str,
    payload: AdminUpdateUserRequest,
    admin: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    db = get_db_service()
    profile = db.get_profile_by_id(profile_id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found.")

    clean_name = payload.full_name.strip()
    if profile["role"] == "doctor" and not clean_name.lower().startswith("dr."):
        clean_name = f"Dr. {clean_name}"

    db.update_profile_name(profile_id, clean_name)
    if profile["role"] == "doctor":
        db.update_doctor_details(
            profile_id=profile_id,
            specialization=payload.specialization,
            consultation_location=payload.consultation_location,
        )
    db.log_audit(admin.user_id, admin.role, "admin_update_user", "profile", profile_id, {"full_name": clean_name})
    return {"status": "ok", "full_name": clean_name}


@router.get("/system-health")
def get_system_health(
    _: AuthenticatedUser = Depends(require_roles("super_admin")),
) -> dict:
    settings = get_settings()
    db = get_db_service()

    # 1. ML Models check
    ml_status = {"status": "healthy", "device": "unknown", "models": []}
    try:
        bundle = get_model_bundle()
        ml_status = {
            "status": "healthy",
            "device": str(bundle.device),
            "version": bundle.config.version,
            "models": list(bundle.config.models.keys()),
        }
    except ModelLoadError as exc:
        ml_status = {"status": "error", "error": str(exc)}

    # Check model availability without generating a report or sending case data.
    groq = bool(settings.groq_api_key.strip())
    model = settings.groq_model if groq else settings.ollama_model
    llm = {"status": "offline", "provider": "Groq" if groq else "Ollama", "model": model}
    try:
        with httpx.Client(timeout=4.0) as client:
            if groq:
                resp = client.get("https://api.groq.com/openai/v1/models",
                                  headers={"Authorization": f"Bearer {settings.groq_api_key.strip()}"})
            else:
                resp = client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
            if resp.status_code in (401, 403):
                llm["status"] = "access_denied"
            elif resp.status_code == 200:
                models = resp.json()["data" if groq else "models"]
                available = any(item.get("id" if groq else "name") == model for item in models)
                llm["status"] = "available" if available else "model_missing"
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        pass

    gmail = settings.email_provider == "gmail"
    credentials = bool(settings.gmail_user.strip() and settings.gmail_app_password.get_secret_value().strip()) if gmail else bool(settings.resend_api_key)
    preview = settings.email_dev_preview and (gmail or not credentials)

    # 3. Redis check
    redis_status = {"status": "fallback_threadpool", "url": settings.redis_url}
    try:
        import redis

        r = redis.from_url(settings.redis_url, socket_connect_timeout=1.0)
        if r.ping():
            redis_status["status"] = "healthy"
    except Exception:
        pass

    # 4. Audit logs
    audit_logs = db.list_audit_logs(limit=25)

    return {
        "api": {"status": "healthy", "environment": settings.environment, "timezone": settings.app_timezone},
        "database": {"status": "healthy", "backend": "supabase" if settings.is_supabase_configured else "sqlite_local"},
        "ml_engine": ml_status,
        "report_model": llm,
        "redis_worker": redis_status,
        "email_service": {
            "provider": "Gmail" if gmail else "Resend",
            "status": "preview" if preview else "configured" if credentials else "missing_credentials",
            "from": settings.gmail_user if gmail else settings.email_from,
        },
        "audit_logs": audit_logs,
    }
