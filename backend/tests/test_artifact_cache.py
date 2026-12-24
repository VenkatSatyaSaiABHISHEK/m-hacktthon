import secrets
import sqlite3
from unittest.mock import Mock

from backend.services.artifact_cache import ArtifactCache
from backend.services.db_service import DatabaseService


def test_cache_persists_encrypted_and_checks_revision(tmp_path):
    key = secrets.token_hex(32)
    cache = ArtifactCache(tmp_path, "example", key)
    data = b"synthetic MRI " * 100
    cache.write("scan", "one", data)
    assert data not in cache.path.read_bytes()
    assert ArtifactCache(tmp_path, "example", key).read("scan", "one") == data
    assert cache.read("scan", "two") is None
    assert ArtifactCache(tmp_path, "other", key).read("scan", "one") is None
    assert ArtifactCache(tmp_path, "example", secrets.token_hex(32)).read("scan", "one") is None
    cache.write("scan", "", None)
    assert cache.read("scan", "one") is None


def test_cache_expires_and_evicts(tmp_path):
    cache = ArtifactCache(tmp_path, "example", secrets.token_hex(32), limit=40)
    cache.write("old", "", b"one")
    cache.write("new", "", b"two")
    assert cache.read("old", "") is None
    assert cache.read("new", "") == b"two"
    with sqlite3.connect(cache.path) as conn:
        conn.execute("UPDATE artifacts SET saved=0")
    assert cache.read("new", "") is None


def test_patient_context_filters_unreleased_files(tmp_path):
    db = DatabaseService(db_path=tmp_path / "isolated.db")
    db._supabase = Mock()
    query = db._supabase.table.return_value.select.return_value.eq.return_value.limit.return_value
    query.execute.return_value.data = [{"case_code":"TEST", "patient_id": "p", "reports": {"status": "approved"},
        "heatmaps": [{"released_to_patient": False}, {"released_to_patient": True}]}]
    result = db.get_scan_context("c", heatmaps=True, patient=True)
    assert result == {"assigned_doctor_id": None, "case_code":"TEST", "patient_id": "p", "approved": True, "files": [{"released_to_patient": True}]}
    db.save_heatmaps([{"model_name": str(i)} for i in range(6)])
    db._supabase.table.return_value.upsert.assert_called_once()
