"""MarsShotX FastAPI application entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.config import get_settings
from backend.ml.model_loader import ModelLoadError, get_model_bundle
from backend.routes import admin, appointments, auth, cases, notifications, patients, reports
from backend.routes import patient_access, patient_visits
from backend.services.auth_service import hash_password
from backend.services.db_service import get_db_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("marsshotx.api")

limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])


def seed_controlled_dev_accounts() -> None:
    """Provision controlled dev technician & doctor accounts if local DB is empty."""
    settings = get_settings()
    if settings.is_supabase_configured:
        return
    db = get_db_service()
    if not db.get_profile_by_email("admin@marsshotx.org"):
        db.create_profile(
            email="admin@marsshotx.org",
            full_name="MarsShotX Super Admin",
            role="super_admin",
            password_hash=hash_password("998877"),
            phone="+91-9800000000",
        )
    if not db.get_profile_by_email("tech@marsshotx.org"):
        db.create_profile(
            email="tech@marsshotx.org",
            full_name="Aarav Sharma (MRI Technician)",
            role="technician",
            password_hash=hash_password("112233"),
            phone="+91-9800000001",
        )
    if not db.get_profile_by_email("doctor@marsshotx.org"):
        doc_prof = db.create_profile(
            email="doctor@marsshotx.org",
            full_name="Dr. Meera Nair",
            role="doctor",
            password_hash=hash_password("445566"),
            phone="+91-9800000002",
        )
        db.create_doctor(
            profile_id=doc_prof["id"],
            specialization="Consultant Neuroradiologist",
            license_number="MCI-NR-2026-4410",
            department="Neuro-Oncology & Diagnostic Radiology",
            consultation_location="MarsShotX Neuro Suite 204, Floor 2",
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_db_service()  # Initialize the shared client before serving the first request.
    seed_controlled_dev_accounts()
    try:
        bundle = get_model_bundle()
        logger.info("ML models loaded successfully on device=%s", bundle.device)
    except ModelLoadError as exc:
        logger.error("Failed to load ML models at startup: %s", exc)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="MarsShotX — AI-Powered MRI Intelligence System",
        version="1.0.0",
        description=(
            "Healthcare Research Prototype API. Not clinically validated for autonomous diagnosis. "
            "All predictions are uncalibrated and require specialist doctor review."
        ),
        lifespan=lifespan,
    )

    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    cors_origins = list(settings.cors_origin_list)
    if settings.environment == "development":
        for dev_origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
            if dev_origin not in cors_origins:
                cors_origins.append(dev_origin)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|172\.\d+\.\d+\.\d+)(:\d+)?$"
        if settings.environment == "development"
        else None,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(patients.router)
    app.include_router(patient_access.router)
    app.include_router(patient_visits.router)
    app.include_router(cases.router)
    app.include_router(reports.router)
    app.include_router(appointments.router)
    app.include_router(notifications.router)

    @app.get("/api/v1/health", tags=["System"])
    def health_check() -> dict:
        return {
            "status": "healthy",
            "service": "MarsShotX API",
            "environment": settings.environment,
            "timezone": settings.app_timezone,
            "supabase_configured": settings.is_supabase_configured,
        }

    @app.get("/api/v1/models/status", tags=["System"])
    def models_status() -> dict:
        try:
            bundle = get_model_bundle()
            cfg = bundle.config
            return {
                "loaded": True,
                "device": str(bundle.device),
                "version": cfg.version,
                "classes": cfg.classes,
                "models": {
                    k: {"architecture": v.architecture, "image_size": v.image_size, "resize": v.resize, "weight": v.weight}
                    for k, v in cfg.models.items()
                },
                "limitations": cfg.limitations.model_dump(),
                "calibration_status": "uncalibrated",
            }
        except ModelLoadError as exc:
            return JSONResponse(status_code=503, content={"loaded": False, "error": str(exc)})

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API error: %s", exc)
        return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    return app


app = create_app()
