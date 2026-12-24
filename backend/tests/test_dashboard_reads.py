"""Regression tests for dashboard reads, using an isolated SQLite database."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from backend.services import auth_service, db_service


def test_overview_counts_only_todays_blocked_slots(tmp_path):
    db = db_service.DatabaseService(db_path=tmp_path / "dashboard.db")
    today = db_service._today_ist()
    for index in range(2):
        profile = db.create_profile(
            email=f"test{index}@example.org", full_name=f"Test {index}",
            role="doctor", password_hash="unused",
        )
        doctor = db.create_doctor(
            profile_id=profile["id"], specialization="Test", license_number=f"T{index}"
        )
        for hour in range(4):
            db.upsert_doctor_availability(
                doctor_id=doctor["id"], available_date=today,
                start_time=f"{10+hour}:00", end_time=f"{11+hour}:00",
                is_blocked=index == 0 or hour < 3,
            )
        db.upsert_doctor_availability(
            doctor_id=doctor["id"], available_date="2099-01-01",
            start_time="10:00", end_time="11:00", is_blocked=True,
        )
    result = db.get_super_admin_overview()
    assert result["doctors_free_today"] == 1
    assert [d["is_free_today"] for d in result["doctors_status"]] == [False, True]


def test_reused_client_still_checks_token_and_active_status(monkeypatch):
    db = Mock()
    db.verify_supabase_user.return_value.user = SimpleNamespace(id="test", email="test@example.org")
    profile = dict(full_name="Test", role="doctor", doctor_id="doc", patient_id=None)
    db.get_session_profile.side_effect = [dict(profile, is_active=True), dict(profile, is_active=False)]
    monkeypatch.setattr(db_service, "get_db_service", lambda: db)
    monkeypatch.setattr(auth_service, "get_settings", lambda: SimpleNamespace(
        is_supabase_configured=True, supabase_jwt_secret=None, local_jwt_secret="synthetic-test-secret-for-token-check",
    ))
    assert auth_service.decode_token("test-session").doctor_id == "doc"
    with pytest.raises(HTTPException) as denied:
        auth_service.decode_token("test-session")
    assert denied.value.status_code == 401
    assert db.verify_supabase_user.call_count == 2
    assert db.get_session_profile.call_count == 2


@pytest.mark.parametrize("available,preview", [(True, False), (False, True)])
def test_admin_reports_selected_providers(monkeypatch, available, preview):
    from unittest.mock import MagicMock
    from backend.config import Settings
    from backend.routes import admin

    settings = Settings(_env_file=None, groq_api_key="example-secret", groq_model="example-model",
                        email_provider="gmail", gmail_user="sender@example.org",
                        gmail_app_password="example-password", email_dev_preview=preview,
                        redis_url="disabled://")
    monkeypatch.setattr(admin, "get_settings", lambda: settings)
    monkeypatch.setattr(admin, "get_db_service", lambda: Mock(list_audit_logs=lambda limit: []))
    monkeypatch.setattr(admin, "get_model_bundle", lambda: MagicMock())
    client = MagicMock()
    monkeypatch.setattr(admin.httpx, "Client", client)
    response = client.return_value.__enter__.return_value.get.return_value
    response.status_code = 200
    response.json.return_value = {"data": [{"id": "example-model"}] if available else []}
    result = admin.get_system_health(None)
    assert result["report_model"]["provider"] == "Groq"
    assert result["report_model"]["status"] == ("available" if available else "model_missing")
    assert result["email_service"]["provider"] == "Gmail"
    assert result["email_service"]["status"] == ("preview" if preview else "configured")
    assert "example-secret" not in str(result) and "example-password" not in str(result)
