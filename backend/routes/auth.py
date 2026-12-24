"""Authentication (Email + 6-digit PIN), controlled provisioning, doctors list, and dashboard stats."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field

from backend.config import get_settings
from backend.services.auth_service import (
    AuthenticatedUser,
    create_local_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.services.db_service import get_db_service

router = APIRouter(prefix="/api/v1", tags=["Auth & Dashboard"])


class EmailLookupRequest(BaseModel):
    email: EmailStr


class EmailLookupResponse(BaseModel):
    found: bool
    full_name: str
    role: str


class LoginRequest(BaseModel):
    email: EmailStr
    phone: Optional[str] = Field(default=None, min_length=7, max_length=25)
    pin: Optional[str] = Field(default=None, pattern=r"^\d{6}$", description="6-digit numeric PIN")
    password: Optional[str] = Field(default=None, min_length=4)

    def resolved_secret(self) -> str:
        secret = self.pin or self.password
        if not secret:
            raise ValueError("A 6-digit PIN is required.")
        return secret


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    user: AuthenticatedUser


class RefreshRequest(BaseModel):
    refresh_token: str


class PatientActivationRequest(BaseModel):
    email: EmailStr
    invite_token: str = Field(min_length=6)
    pin: str = Field(pattern=r"^\d{6}$", description="6-digit numeric PIN")


class PasswordResetRequest(BaseModel):
    email: EmailStr


class ChangePinRequest(BaseModel):
    email: Optional[EmailStr] = None
    current_pin: str = Field(pattern=r"^\d{6}$")
    new_pin: str = Field(pattern=r"^\d{6}$")


@router.post("/auth/lookup-email", response_model=EmailLookupResponse)
def lookup_email(payload: EmailLookupRequest) -> EmailLookupResponse:
    """Look up a provisioned user's display name (e.g. 'Dr. Meera Nair') before PIN entry."""
    db = get_db_service()
    profile = db.get_profile_by_email(str(payload.email))
    if not profile or not profile.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active account found for this email.",
        )
    return EmailLookupResponse(
        found=True,
        full_name=profile["full_name"],
        role=profile["role"],
    )


def phone_digits(value: Optional[str]) -> str:
    number = "".join(c for c in (value or "") if c.isdigit())
    return number[2:] if len(number) == 12 and number.startswith("91") else number


def _check_patient_phone(payload: LoginRequest, patient: Optional[dict]) -> None:
    if not payload.phone:
        raise HTTPException(401, "Enter the phone number on your patient record.")
    entered = phone_digits(payload.phone)
    if not patient or len(entered) < 7 or phone_digits(patient.get("phone")) != entered:
        raise HTTPException(status_code=401, detail="Check your patient email, phone number and PIN.")


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request) -> LoginResponse:
    settings = get_settings()
    db = get_db_service()

    try:
        secret = payload.resolved_secret()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    if settings.is_supabase_configured and settings.next_public_supabase_anon_key:
        from supabase import create_client

        client = create_client(settings.supabase_url, settings.next_public_supabase_anon_key)
        try:
            res = client.auth.sign_in_with_password({"email": str(payload.email), "password": secret})
            if not res.session or not res.user:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or 6-digit PIN.")
            profile = db.get_profile_by_id(res.user.id)
            if not profile or not profile.get("is_active", True):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User profile not provisioned.")
            doc = db.get_doctor_by_profile(res.user.id) if profile["role"] == "doctor" else None
            pat = db.get_patient_by_profile(res.user.id) if profile["role"] == "patient" else None
            if profile["role"] == "patient":
                _check_patient_phone(payload, pat)
            user = AuthenticatedUser(
                user_id=res.user.id,
                email=profile["email"],
                full_name=profile["full_name"],
                role=profile["role"],
                doctor_id=doc["id"] if doc else None,
                patient_id=pat["id"] if pat else None,
            )
            db.log_audit(user.user_id, user.role, "login_pin", "auth", user.user_id, ip_address=request.client.host if request.client else None)
            return LoginResponse(
                access_token=res.session.access_token,
                refresh_token=res.session.refresh_token,
                user=user,
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Authentication failed: {exc}") from exc

    # Local dev authentication (Email + 6-digit PIN)
    profile = db.get_profile_by_email(str(payload.email))
    if not profile or not profile.get("password_hash") or not verify_password(secret, profile["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or 6-digit PIN.")
    if not profile.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    doc = db.get_doctor_by_profile(profile["id"]) if profile["role"] == "doctor" else None
    pat = db.get_patient_by_profile(profile["id"]) if profile["role"] == "patient" else None
    if profile["role"] == "patient":
        _check_patient_phone(payload, pat)
    user = AuthenticatedUser(
        user_id=profile["id"],
        email=profile["email"],
        full_name=profile["full_name"],
        role=profile["role"],
        doctor_id=doc["id"] if doc else None,
        patient_id=pat["id"] if pat else None,
    )
    token = create_local_access_token(user)
    db.log_audit(user.user_id, user.role, "login_pin", "auth", user.user_id, ip_address=request.client.host if request.client else None)
    return LoginResponse(access_token=token, user=user)


@router.get("/auth/me", response_model=AuthenticatedUser)
def get_me(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    return user


@router.post("/auth/refresh")
def refresh_session(payload: RefreshRequest) -> dict:
    settings = get_settings()
    if not (settings.is_supabase_configured and settings.next_public_supabase_anon_key):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Refresh not needed in local mode.")
    from supabase import create_client

    client = create_client(settings.supabase_url, settings.next_public_supabase_anon_key)
    try:
        res = client.auth.refresh_session(payload.refresh_token)
        if not res.session:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
        return {
            "access_token": res.session.access_token,
            "refresh_token": res.session.refresh_token,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.") from exc


@router.post("/auth/activate-patient")
def activate_patient_account(payload: PatientActivationRequest) -> dict:
    """Allow patients to activate their account with a 6-digit PIN using a verified invitation token.

    Strictly assigns role='patient' and never allows privileged role self-assignment.
    """
    db = get_db_service()
    patient = db.get_patient_by_email(str(payload.email))
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No patient invitation found for this email.")
    if patient.get("invite_token") != payload.invite_token:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid invitation token.")
    if patient.get("profile_id"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Patient account is already activated.")

    existing_profile = db.get_profile_by_email(str(payload.email))
    if existing_profile:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    profile = db.create_profile(
        email=str(payload.email),
        full_name=patient["full_name"],
        role="patient",
        password_hash=hash_password(payload.pin),
        phone=patient.get("phone"),
    )
    db.link_patient_profile(patient["id"], profile["id"])
    db.log_audit(profile["id"], "patient", "activate_account_pin", "patient", patient["id"])
    return {"status": "activated", "email": profile["email"], "role": "patient"}


@router.post("/auth/password-reset")
def request_password_reset(payload: PasswordResetRequest) -> dict:
    settings = get_settings()
    if settings.is_supabase_configured and settings.next_public_supabase_anon_key:
        from supabase import create_client

        client = create_client(settings.supabase_url, settings.next_public_supabase_anon_key)
        client.auth.reset_password_email(str(payload.email))
    return {
        "status": "ok",
        "message": "If an account exists for that email, PIN reset instructions have been issued.",
    }


@router.post("/auth/change-pin")
def change_own_pin(payload: ChangePinRequest) -> dict:
    """Secure self-service PIN reset: verifies current 6-digit PIN before updating to new 6-digit PIN."""
    if not payload.email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email is required.")
    if payload.current_pin == payload.new_pin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New PIN must differ from current PIN.")

    settings = get_settings()
    db = get_db_service()
    profile = db.get_profile_by_email(str(payload.email))
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    if settings.is_supabase_configured and settings.next_public_supabase_anon_key:
        from supabase import create_client

        anon = create_client(settings.supabase_url, settings.next_public_supabase_anon_key)
        try:
            res = anon.auth.sign_in_with_password({"email": str(payload.email), "password": payload.current_pin})
            if not res.user:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current PIN is incorrect.")
            admin_client = create_client(settings.supabase_url, settings.supabase_service_role_key)
            admin_client.auth.admin.update_user_by_id(res.user.id, {"password": payload.new_pin})
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current PIN is incorrect.") from exc
    else:
        if not profile.get("password_hash") or not verify_password(payload.current_pin, profile["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current PIN is incorrect.")
        db.update_profile_password(profile["id"], hash_password(payload.new_pin))

    db.log_audit(profile["id"], profile["role"], "self_reset_pin", "profile", profile["id"])
    return {"status": "ok", "message": "Your 6-digit PIN has been securely updated."}


@router.get("/doctors")
def list_active_doctors(_: AuthenticatedUser = Depends(get_current_user)) -> dict:
    db = get_db_service()
    return {"doctors": db.list_doctors()}


@router.get("/dashboard/stats")
def get_dashboard_stats(user: AuthenticatedUser = Depends(get_current_user)) -> dict:
    db = get_db_service()
    if user.role == "technician":
        return {"role": "technician", "stats": db.get_technician_stats()}
    if user.role == "doctor":
        return {"role": "doctor", "stats": db.get_doctor_stats(doctor_id=user.doctor_id)}
    if user.role == "patient":
        if not user.patient_id:
            return {"role": "patient", "stats": {"cases": 0, "approved_reports": 0, "upcoming_appointments": 0}}
        cases = db.list_cases(patient_id=user.patient_id)
        appts = db.list_appointments(patient_id=user.patient_id)
        notifs = db.list_notifications(patient_id=user.patient_id, limit=10)
        return {
            "role": "patient",
            "stats": {
                "total_cases": len(cases),
                "approved_reports": sum(1 for c in cases if c.get("report_status") == "approved"),
                "upcoming_appointments": sum(1 for a in appts if a["status"] in {"scheduled", "rescheduled"}),
                "notifications_count": len(notifs),
            },
        }
    return {"role": user.role, "stats": {}}
