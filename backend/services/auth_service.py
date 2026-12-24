"""Authentication, JWT verification, and role-based access control."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Iterable, Optional

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from backend.config import get_settings


security_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str  # 'technician' | 'doctor' | 'patient'
    doctor_id: Optional[str] = None
    patient_id: Optional[str] = None


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"{salt_val}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_val, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_local_access_token(user: AuthenticatedUser, expires_hours: int = 12) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.user_id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "doctor_id": user.doctor_id,
        "patient_id": user.patient_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
        "iss": "marsshotx-local",
    }
    return jwt.encode(payload, settings.local_jwt_secret, algorithm="HS256")


def decode_token(token: str) -> AuthenticatedUser:
    settings = get_settings()

    # 0. Allow scoped HS256 patient-pass / PDF tokens signed with our server secret
    try:
        local_payload = jwt.decode(
            token,
            settings.local_jwt_secret,
            algorithms=["HS256"],
            issuer="marsshotx-local",
        )
        if local_payload.get("role") == "patient" and local_payload.get("patient_id"):
            return AuthenticatedUser(
                user_id=local_payload["sub"],
                email=local_payload.get("email", ""),
                full_name=local_payload.get("full_name", ""),
                role="patient",
                doctor_id=None,
                patient_id=local_payload.get("patient_id"),
            )
    except jwt.PyJWTError:
        pass

    # 1. Try Supabase JWT verification if configured
    if settings.is_supabase_configured:
        from backend.services.db_service import get_db_service

        db = get_db_service()
        user_id: Optional[str] = None
        email: str = ""
        if settings.supabase_jwt_secret:
            try:
                payload = jwt.decode(
                    token,
                    settings.supabase_jwt_secret,
                    algorithms=["HS256"],
                    audience="authenticated",
                )
                user_id = payload.get("sub")
                email = payload.get("email", "")
            except jwt.PyJWTError as exc:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid Supabase token: {exc}") from exc
        else:
            try:
                user_resp = db.verify_supabase_user(token)
                if not user_resp or not user_resp.user:
                    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Supabase session.")
                user_id = user_resp.user.id
                email = user_resp.user.email or ""
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Supabase auth check failed: {exc}") from exc

        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing user ID in token.")

        profile = db.get_session_profile(user_id)
        if not profile or not profile.get("is_active", True):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive or missing user profile.")
        return AuthenticatedUser(
            user_id=user_id,
            email=email or profile["email"],
            full_name=profile["full_name"],
            role=profile["role"],
            doctor_id=profile["doctor_id"],
            patient_id=profile["patient_id"],
        )

    # 2. Local development JWT verification
    try:
        payload = jwt.decode(token, settings.local_jwt_secret, algorithms=["HS256"])
        role = payload.get("role")
        if role not in {"super_admin", "technician", "doctor", "patient"}:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid role in token.")
        return AuthenticatedUser(
            user_id=payload["sub"],
            email=payload.get("email", ""),
            full_name=payload.get("full_name", ""),
            role=role,
            doctor_id=payload.get("doctor_id"),
            patient_id=payload.get("patient_id"),
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid or expired token: {exc}") from exc


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> AuthenticatedUser:
    token: Optional[str] = credentials.credentials if credentials else None
    if not token:
        token = request.query_params.get("token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return decode_token(token)


def require_roles(*allowed_roles: str):
    allowed = set(allowed_roles)

    async def _role_guard(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied for role '{user.role}'. Required: {', '.join(sorted(allowed))}.",
            )
        return user

    return _role_guard
