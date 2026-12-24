"""Comprehensive backend tests for MarsShotX ML, Grad-CAM, Agents, Auth, RBAC, and E2E workflow."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

# Ensure isolated test DB and storage
TEST_STORAGE = Path(__file__).resolve().parent / "_test_storage"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    storage_dir = tmp_path_factory.mktemp("marsshotx_test")
    os.environ["LOCAL_STORAGE_DIR"] = str(storage_dir)
    os.environ["ENVIRONMENT"] = "development"
    os.environ["RESEND_API_KEY"] = ""
    os.environ["GROQ_API_KEY"] = ""
    os.environ["EMAIL_DEV_PREVIEW"] = "true"
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:59999"  # unreachable to test graceful fallback
    os.environ["SUPABASE_URL"] = ""
    os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""

    from backend.config import get_settings
    from backend.services.db_service import reset_db_service

    get_settings.cache_clear()
    reset_db_service()

    from backend.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        yield tc


def _get_official_sample_image() -> bytes:
    sample = Path("Mars-Shot-X-Dataset-/Training/meningioma/Tr-me_1138.jpg")
    assert sample.is_file(), f"Official dataset sample missing: {sample}"
    return sample.read_bytes()


def test_model_loading_and_config():
    from backend.ml.model_loader import get_model_bundle

    bundle = get_model_bundle()
    assert bundle.config.classes == ["glioma", "meningioma", "notumor", "pituitary"]
    assert bundle.config.models["resnet18"].weight == 0.3
    assert bundle.config.models["efficientnet_b0"].weight == 0.7
    assert not bundle.resnet18.training
    assert not bundle.efficientnet_b0.training


def test_preprocessing_and_invalid_image():
    from backend.ml.model_loader import get_model_bundle
    from backend.ml.preprocessing import ImageValidationError, preprocess_for_models

    bundle = get_model_bundle()
    img_bytes = _get_official_sample_image()
    pre = preprocess_for_models(img_bytes, bundle.config)
    assert pre.resnet18_tensor.shape == (1, 3, 224, 224)
    assert pre.efficientnet_tensor.shape == (1, 3, 320, 320)

    with pytest.raises(ImageValidationError):
        preprocess_for_models(b"not-an-image", bundle.config)


def test_actual_mri_inference_and_ensemble():
    from backend.ml.inference import run_mri_inference

    img_bytes = _get_official_sample_image()
    res = run_mri_inference(img_bytes)

    assert res.calibration_status == "uncalibrated"
    assert res.uncertainty.manual_review_required is True
    assert res.ensemble_class in res.classes

    # Verify exact weighted ensemble calculation: 0.3 * resnet + 0.7 * eff
    for cls in res.classes:
        expected = 0.3 * res.resnet18.class_scores[cls] + 0.7 * res.efficientnet_b0.class_scores[cls]
        assert np.isclose(res.ensemble_scores[cls], expected, atol=1e-4)


def test_dual_gradcam_generation():
    from backend.ml.gradcam import generate_dual_gradcam

    img_bytes = _get_official_sample_image()
    cam = generate_dual_gradcam(img_bytes, target_index=1)
    assert cam.target_class == "meningioma"
    assert len(cam.original_png) > 100
    assert len(cam.resnet18_heatmap_png) > 100
    assert len(cam.resnet18_overlay_png) > 100
    assert len(cam.efficientnet_b0_heatmap_png) > 100
    assert len(cam.efficientnet_b0_overlay_png) > 100
    assert len(cam.combined_overlay_png) > 100
    assert "not a verified tumour" in cam.disclaimer.lower()


def test_end_to_end_workflow_and_rbac(client: TestClient, monkeypatch):
    # 1. Health & Model status
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    ms = client.get("/api/v1/models/status")
    assert ms.status_code == 200
    assert ms.json()["loaded"] is True

    # 2. Email lookup & Technician logs in with 6-digit PIN
    lookup = client.post("/api/v1/auth/lookup-email", json={"email": "tech@marsshotx.org"})
    assert lookup.status_code == 200
    assert lookup.json()["role"] == "technician"

    bad_pin = client.post("/api/v1/auth/login", json={"email": "tech@marsshotx.org", "pin": "000000"})
    assert bad_pin.status_code == 401

    invalid_pin_fmt = client.post("/api/v1/auth/login", json={"email": "tech@marsshotx.org", "pin": "abc"})
    assert invalid_pin_fmt.status_code == 422

    tech_login = client.post("/api/v1/auth/login", json={"email": "tech@marsshotx.org", "pin": "112233"})
    assert tech_login.status_code == 200
    tech_token = tech_login.json()["access_token"]
    tech_hdr = {"Authorization": f"Bearer {tech_token}"}

    # 3. Get doctor list & register synthetic patient
    docs = client.get("/api/v1/doctors", headers=tech_hdr).json()["doctors"]
    assert len(docs) >= 1
    doctor_id = docs[0]["id"]

    pat_res = client.post(
        "/api/v1/patients",
        headers=tech_hdr,
        json={
            "full_name": "E2E Synthetic Patient",
            "patient_code": "PAT-E2E-001",
            "age": 38,
            "gender": "Female",
            "phone": "+91-9876543210",
            "email": "e2e.patient@marsshotx.org",
            "assigned_doctor_id": doctor_id,
            "clinical_notes": "Headache and blurred vision.",
        },
    )
    assert pat_res.status_code == 201
    patient = pat_res.json()["patient"]

    # 4. Create case & upload official dataset MRI
    case_res = client.post("/api/v1/cases", headers=tech_hdr, json={"patient_id": patient["id"]})
    assert case_res.status_code == 201
    case_id = case_res.json()["case"]["id"]

    # Invalid upload must fail with 400
    bad_up = client.post(
        f"/api/v1/cases/{case_id}/upload",
        headers=tech_hdr,
        files={"file": ("bad.jpg", b"corrupt-bytes", "image/jpeg")},
    )
    assert bad_up.status_code == 400

    # Valid official MRI upload
    img_bytes = _get_official_sample_image()
    good_up = client.post(
        f"/api/v1/cases/{case_id}/upload",
        headers=tech_hdr,
        files={"file": ("Tr-me_1138.jpg", img_bytes, "image/jpeg")},
    )
    assert good_up.status_code == 200

    # 5. Run analysis synchronously via worker function (or analyze endpoint)
    from backend.workers.analysis_worker import execute_case_analysis_job

    pipeline_out = execute_case_analysis_job(case_id)
    assert pipeline_out["status"] in {"completed", "incomplete"}

    # Verify ML predictions & Grad-CAM & Agent logs exist
    preds = client.get(f"/api/v1/cases/{case_id}/predictions", headers=tech_hdr)
    assert preds.status_code == 200
    assert preds.json()["prediction"]["calibration_status"] == "uncalibrated"

    hms = client.get(f"/api/v1/cases/{case_id}/heatmaps", headers=tech_hdr)
    assert hms.status_code == 200
    assert len(hms.json()["heatmaps"]) == 6

    agents = client.get(f"/api/v1/cases/{case_id}/agents", headers=tech_hdr)
    assert agents.status_code == 200
    assert len(agents.json()["logs"]) >= 5
    activity = client.get(f"/api/v1/cases/{case_id}/agents?activity=true", headers=tech_hdr)
    assert activity.json()["prediction"] == preds.json()["prediction"]
    assert activity.json()["logs"] == agents.json()["logs"]
    thumb = client.get(f"/api/v1/cases/{case_id}/image?thumbnail=true", headers=tech_hdr)
    assert thumb.status_code == 200 and thumb.content.startswith(b"\xff\xd8")
    assert len(thumb.content) < len(img_bytes)
    assert "no-store" in thumb.headers["cache-control"]
    overlay = client.get(f"/api/v1/cases/{case_id}/heatmap-file/ensemble/combined", headers=tech_hdr)
    assert overlay.status_code == 200 and overlay.content.startswith(b"\x89PNG")

    from datetime import date, timedelta
    visit_day = (date.today() + timedelta(days=3)).isoformat()
    # 6. Technician CANNOT approve reports (403)
    tech_approve = client.post(
        f"/api/v1/reports/{case_id}/approve",
        headers=tech_hdr,
        json={
            "doctor_report_text": "Attempted technician approval.",
            "appointment_date": visit_day,
            "start_time": "10:00",
            "end_time": "10:30",
        },
    )
    assert tech_approve.status_code == 403

    # 7. Patient activates account via invite_token & 6-digit PIN, then logs in
    act = client.post(
        "/api/v1/auth/activate-patient",
        json={
            "email": "e2e.patient@marsshotx.org",
            "invite_token": patient["invite_token"],
            "pin": "654321",
        },
    )
    assert act.status_code == 200

    pat_login = client.post(
        "/api/v1/auth/login",
        json={"email": "e2e.patient@marsshotx.org", "pin": "654321", "phone": "9876543210"},
    )
    assert pat_login.status_code == 200
    pat_hdr = {"Authorization": f"Bearer {pat_login.json()['access_token']}"}

    assert client.get(f"/api/v1/cases/{case_id}?review=true", headers=pat_hdr).status_code == 403
    assert client.get(f"/api/v1/cases/{case_id}/agents?activity=true", headers=pat_hdr).status_code == 403
    assert client.get(f"/api/v1/cases/{case_id}/image?thumbnail=true", headers=pat_hdr).status_code == 403
    # Patient CANNOT see raw ML predictions, agents, or unapproved reports
    assert client.get(f"/api/v1/cases/{case_id}/predictions", headers=pat_hdr).status_code == 403
    assert client.get(f"/api/v1/cases/{case_id}/agents", headers=pat_hdr).status_code == 403
    assert client.get(f"/api/v1/reports/{case_id}", headers=pat_hdr).status_code == 403

    # 8. Doctor email lookup + 6-digit PIN login, saves draft, approves report & schedules appointment
    doc_lookup = client.post("/api/v1/auth/lookup-email", json={"email": "doctor@marsshotx.org"})
    assert doc_lookup.status_code == 200
    assert doc_lookup.json()["full_name"].startswith("Dr.")
    doc_login = client.post("/api/v1/auth/login", json={"email": "doctor@marsshotx.org", "pin": "445566"})
    assert doc_login.status_code == 200
    doc_hdr = {"Authorization": f"Bearer {doc_login.json()['access_token']}"}
    review = client.get(f"/api/v1/cases/{case_id}?review=true", headers=doc_hdr)
    assert review.status_code == 200
    workspace = review.json()
    assert workspace["case"]["id"] == case_id
    assert workspace["prediction"] == preds.json()["prediction"]
    assert workspace["heatmaps"] == hms.json()["heatmaps"]
    assert workspace["report"] == client.get(f"/api/v1/reports/{case_id}", headers=doc_hdr).json()["report"]
    assert workspace["runs"] and workspace["logs"]

    draft_save = client.put(
        f"/api/v1/reports/{case_id}/draft",
        headers=doc_hdr,
        json={
            "doctor_report_text": "MRI reviewed by Dr. Meera Nair. Further clinical correlation advised.",
            "clinical_observations": "Focal extra-axial appearance noted for clinical discussion.",
            "doctor_recommendations": "Attend scheduled neurology consultation.",
            "release_heatmaps_to_patient": False,
        },
    )
    assert draft_save.status_code == 200

    approve_res = client.post(
        f"/api/v1/reports/{case_id}/approve",
        headers=doc_hdr,
        json={
            "doctor_report_text": "MRI reviewed and approved by Dr. Meera Nair.",
            "clinical_observations": "Reviewed in radiology workstation.",
            "doctor_recommendations": "Follow up in clinic.",
            "release_heatmaps_to_patient": False,
            "appointment_date": visit_day,
            "start_time": "10:00",
            "end_time": "10:30",
        },
    )
    assert approve_res.status_code == 200
    approve_data = approve_res.json()
    assert approve_data["report"]["status"] == "approved"
    assert approve_data["appointment"]["status"] == "scheduled"
    assert approve_data["notification"]["status"] == "preview"

    # Idempotency check
    approve_again = client.post(
        f"/api/v1/reports/{case_id}/approve",
        headers=doc_hdr,
        json={
            "doctor_report_text": "MRI reviewed and approved by Dr. Meera Nair.",
            "appointment_date": visit_day,
            "start_time": "10:00",
            "end_time": "10:30",
        },
    )
    assert approve_again.status_code == 200
    assert approve_again.json()["already_approved"] is True

    # Double-booking conflict check (same doctor, date, time for another appointment)
    conflict_appt = client.post(
        "/api/v1/appointments",
        headers=doc_hdr,
        json={
            "case_id": case_id,
            "patient_id": patient["id"],
            "appointment_date": visit_day,
            "start_time": "10:00",
            "end_time": "10:30",
        },
    )
    assert conflict_appt.status_code == 409
    overlap = client.post("/api/v1/appointments", headers=doc_hdr, json={
        "case_id": case_id, "patient_id": patient["id"], "appointment_date": visit_day,
        "start_time": "10:15", "end_time": "10:45",
    })
    assert overlap.status_code == 409

    # 9. Patient can now view approved report, PDF, and appointment (without AI draft or raw scores)
    pat_report = client.get(f"/api/v1/reports/{case_id}", headers=pat_hdr)
    assert pat_report.status_code == 200
    assert "ai_draft_json" not in pat_report.json()["report"]

    pat_pdf = client.get(f"/api/v1/reports/{case_id}/pdf", headers=pat_hdr)
    assert pat_pdf.status_code == 200
    assert pat_pdf.content.startswith(b"%PDF")
    assert client.get(f"/api/v1/cases/{case_id}/image", headers=pat_hdr).content == img_bytes

    pat_appts = client.get("/api/v1/appointments", headers=pat_hdr)
    assert pat_appts.status_code == 200
    assert len(pat_appts.json()["appointments"]) == 1

    # 10. Super Admin RBAC, overview, create doctor with PIN, system health, and self PIN reset
    assert client.get("/api/v1/admin/overview", headers=tech_hdr).status_code == 403
    assert client.get("/api/v1/admin/overview", headers=doc_hdr).status_code == 403

    admin_login = client.post("/api/v1/auth/login", json={"email": "admin@marsshotx.org", "pin": "998877"})
    assert admin_login.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    ov = client.get("/api/v1/admin/overview", headers=admin_hdr)
    assert ov.status_code == 200
    assert ov.json()["total_mri_scans"] >= 1
    assert ov.json()["total_doctors"] >= 1

    new_doc = client.post(
        "/api/v1/admin/doctors",
        headers=admin_hdr,
        json={
            "full_name": "Ananya Rao",
            "email": "ananya@marsshotx.org",
            "pin": "556677",
            "specialization": "Neuroradiology",
        },
    )
    assert new_doc.status_code == 201
    assert new_doc.json()["doctor"]["full_name"] == "Dr. Ananya Rao"

    # New doctor logs in with PIN, then resets their own PIN
    new_doc_login = client.post("/api/v1/auth/login", json={"email": "ananya@marsshotx.org", "pin": "556677"})
    assert new_doc_login.status_code == 200

    pin_change = client.post(
        "/api/v1/auth/change-pin",
        json={"email": "ananya@marsshotx.org", "current_pin": "556677", "new_pin": "889900"},
    )
    assert pin_change.status_code == 200

    relogin = client.post("/api/v1/auth/login", json={"email": "ananya@marsshotx.org", "pin": "889900"})
    assert relogin.status_code == 200

    sys_health = client.get("/api/v1/admin/system-health", headers=admin_hdr)
    assert sys_health.status_code == 200
    assert sys_health.json()["api"]["status"] == "healthy"
    assert sys_health.json()["ml_engine"]["status"] == "healthy"

    login = {"email":"e2e.patient@marsshotx.org", "pin":"654321"}
    assert client.post("/api/v1/auth/login", json=login).status_code == 401
    assert client.post("/api/v1/auth/login", json={**login, "phone":"1111111111"}).status_code == 401
    visit = {"day":visit_day, "start":"15:00", "end":"15:30", "name":"E2E Synthetic Patient"}
    assert client.put(f"/api/v1/doctors/{doctor_id}/availability", headers=doc_hdr, json={
        "available_date":visit_day,"start_time":"15:00","end_time":"15:30"}).is_success
    base = "/api/v1/patient-visits"
    assert client.get(base+"/slots", headers=pat_hdr).json()["slots"]
    assert client.post(base+"/book", headers=pat_hdr, data={**visit,"case_id":case_id}).status_code == 409
    files = {"file":("visit.jpg",img_bytes,"image/jpeg")}
    from backend.services.db_service import get_db_service, ConflictError
    from unittest.mock import Mock
    db = get_db_service()
    with monkeypatch.context() as patch:
        patch.setattr(db, "create_appointment", Mock(side_effect=ConflictError("Already booked")))
        assert client.post(base+"/book",headers=pat_hdr,data=visit,files=files).status_code == 409
        assert not any(c["case_code"].startswith("VISIT-") for c in db.list_cases())
    booked = client.post(base+"/book",headers=pat_hdr,data=visit,files=files)
    assert booked.status_code == 201, booked.text
    scan_id = booked.json()["appointment"]["case_id"]
    assert client.post(base+"/book",headers=pat_hdr,data=visit,files=files).status_code == 409
    assert client.post(f"/api/v1/cases/{scan_id}/analyze",headers=doc_hdr).status_code == 409
    assert client.get(f"/api/v1/cases/{scan_id}/image",headers=doc_hdr).content == img_bytes
    assert client.get(f"/api/v1/cases/{scan_id}/image",headers=tech_hdr).status_code == 403
    db.update_appointment(pat_appts.json()["appointments"][0]["id"], {"status":"cancelled"})
    assert client.put(f"/api/v1/doctors/{doctor_id}/availability", headers=doc_hdr, json={
        "available_date":visit_day,"start_time":"16:00","end_time":"16:30"}).is_success
    followup = {**visit, "start":"16:00","end":"16:30","case_id":case_id}
    assert client.post(base+"/book",headers=pat_hdr,data=followup).status_code == 201


def test_patient_email_activation(client, monkeypatch):
    from backend.routes import patient_access
    from backend.services.db_service import get_db_service
    from unittest.mock import Mock

    db = get_db_service()
    contact = {"email": "setup@example.org", "phone": "9876543210"}
    patient = db.create_patient({**contact, "phone": "+91 9876543210", "full_name": "Test Patient",
        "patient_code": "TEST-ACTIVATION", "age": 25, "assigned_doctor_id": db.list_doctors()[0]["id"]})
    settings = Mock(email_provider="gmail", email_dev_preview=False)
    monkeypatch.setattr(patient_access, "get_settings", lambda: settings)
    send = Mock()
    monkeypatch.setattr(patient_access, "_send_code", send)
    base = "/api/v1/patient-access"
    assert client.post(base+"/code", json={**contact,"phone":"0000000000"}).is_success
    send.assert_not_called()
    for _ in range(2):
        assert client.post(base+"/code", json=contact).is_success
    send.assert_called_once()
    code = send.call_args.args[1]
    payload = {**contact, "code":code, "pin":"654321"}
    wrong = str((int(code)+1)%1000000).zfill(6)
    assert client.post(base+"/activate", json={**payload,"code":wrong}).status_code == 400
    assert client.post(base+"/activate", json=payload).is_success
    assert client.post(base+"/activate", json=payload).status_code == 400
    login = client.post("/api/v1/auth/login",json={**contact,"pin":"654321"})
    assert login.json()["user"]["patient_id"] == patient["id"]
