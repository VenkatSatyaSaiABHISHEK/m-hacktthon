"""Database service for MarsShotX (Supabase PostgreSQL + SQLite dev fallback)."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from backend.config import get_settings


# Bound concurrent remote reads across requests. SQLite uses its own connection lock.
_read_pool = ThreadPoolExecutor(max_workers=10, thread_name_prefix="dashboard")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_ist() -> str:
    return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")


class ConflictError(ValueError):
    """Raised on unique constraint or appointment slot conflicts."""


class NotFoundError(LookupError):
    """Raised when a requested record does not exist."""


class DatabaseService:
    """Unified repository supporting Supabase PostgREST or local SQLite."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.settings = get_settings()
        self._lock = threading.RLock()
        self._supabase = None
        if self.settings.is_supabase_configured and db_path is None:
            from supabase import create_client

            self._supabase = create_client(
                self.settings.supabase_url,
                self.settings.supabase_service_role_key,
            )

        if db_path is not None:
            self.db_path = db_path
        else:
            storage_dir = Path(self.settings.local_storage_dir)
            storage_dir.mkdir(parents=True, exist_ok=True)
            self.db_path = storage_dir / "marsshotx.db"

        self._conn: Optional[sqlite3.Connection] = None
        if self._supabase is None:
            self._init_sqlite()

    def _get_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")
        return self._conn

    def _init_sqlite(self) -> None:
        with self._lock:
            conn = self._get_conn()
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('super_admin', 'technician', 'doctor', 'patient')),
                    phone TEXT,
                    password_hash TEXT,
                    invite_token TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS doctors (
                    id TEXT PRIMARY KEY,
                    profile_id TEXT UNIQUE NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    specialization TEXT NOT NULL DEFAULT 'Neuroradiology & Neurology',
                    license_number TEXT,
                    department TEXT DEFAULT 'Radiology & Neuro-Oncology',
                    consultation_location TEXT DEFAULT 'MarsShotX Consultation Suite, Floor 2',
                    mri_team_id TEXT REFERENCES profiles(id) ON DELETE SET NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS patients (
                    id TEXT PRIMARY KEY,
                    patient_code TEXT UNIQUE NOT NULL,
                    profile_id TEXT UNIQUE REFERENCES profiles(id) ON DELETE SET NULL,
                    full_name TEXT NOT NULL,
                    age INTEGER NOT NULL,
                    gender TEXT,
                    phone TEXT NOT NULL,
                    email TEXT NOT NULL,
                    assigned_doctor_id TEXT NOT NULL REFERENCES doctors(id),
                    clinical_notes TEXT,
                    created_by TEXT REFERENCES profiles(id),
                    invite_token TEXT,
                    deleted_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mri_cases (
                    id TEXT PRIMARY KEY,
                    case_code TEXT UNIQUE NOT NULL,
                    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    assigned_doctor_id TEXT NOT NULL REFERENCES doctors(id),
                    uploaded_by TEXT REFERENCES profiles(id),
                    status TEXT NOT NULL DEFAULT 'registered',
                    current_stage TEXT NOT NULL DEFAULT 'Patient Registered',
                    stage_progress INTEGER NOT NULL DEFAULT 0,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    clinical_notes TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mri_images (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    storage_path TEXT NOT NULL,
                    original_filename TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    width INTEGER,
                    height INTEGER,
                    sha256_hash TEXT NOT NULL,
                    is_valid INTEGER NOT NULL DEFAULT 1,
                    validation_notes TEXT,
                    uploaded_by TEXT REFERENCES profiles(id),
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ml_predictions (
                    id TEXT PRIMARY KEY,
                    case_id TEXT UNIQUE NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    model_version TEXT NOT NULL,
                    resnet18_class TEXT NOT NULL,
                    resnet18_scores TEXT NOT NULL,
                    efficientnet_b0_class TEXT NOT NULL,
                    efficientnet_b0_scores TEXT NOT NULL,
                    ensemble_class TEXT NOT NULL,
                    ensemble_scores TEXT NOT NULL,
                    ensemble_weights TEXT NOT NULL,
                    models_agree INTEGER NOT NULL,
                    prediction_entropy REAL NOT NULL,
                    normalized_entropy REAL NOT NULL,
                    top_two_margin REAL NOT NULL,
                    low_confidence_flag INTEGER NOT NULL,
                    manual_review_required INTEGER NOT NULL DEFAULT 1,
                    calibration_status TEXT NOT NULL DEFAULT 'uncalibrated',
                    uncertainty_flags TEXT NOT NULL,
                    limitations TEXT NOT NULL,
                    processing_time_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS heatmaps (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    target_class TEXT NOT NULL,
                    target_index INTEGER NOT NULL,
                    model_name TEXT NOT NULL,
                    map_type TEXT NOT NULL,
                    storage_path TEXT NOT NULL,
                    released_to_patient INTEGER NOT NULL DEFAULT 0,
                    disclaimer TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(case_id, model_name, map_type)
                );

                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    status TEXT NOT NULL,
                    coordinator_summary TEXT,
                    model_used TEXT NOT NULL,
                    verification_status TEXT,
                    verification_issues TEXT NOT NULL DEFAULT '[]',
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_execution_logs (
                    id TEXT PRIMARY KEY,
                    agent_run_id TEXT NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
                    case_id TEXT NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    agent_name TEXT NOT NULL,
                    step_order INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    output_json TEXT,
                    duration_ms REAL,
                    error_message TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    case_id TEXT UNIQUE NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    ai_draft_json TEXT,
                    ai_draft_text TEXT,
                    doctor_report_text TEXT,
                    clinical_observations TEXT,
                    doctor_recommendations TEXT,
                    status TEXT NOT NULL DEFAULT 'draft',
                    release_heatmaps_to_patient INTEGER NOT NULL DEFAULT 0,
                    approved_by TEXT REFERENCES doctors(id),
                    approved_at TEXT,
                    pdf_storage_path TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    version_history TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS doctor_availability (
                    id TEXT PRIMARY KEY,
                    doctor_id TEXT NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
                    available_date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    slot_duration_minutes INTEGER NOT NULL DEFAULT 30,
                    is_blocked INTEGER NOT NULL DEFAULT 0,
                    block_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(doctor_id, available_date, start_time)
                );

                CREATE TABLE IF NOT EXISTS appointments (
                    id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL REFERENCES mri_cases(id) ON DELETE CASCADE,
                    patient_id TEXT NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                    doctor_id TEXT NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
                    appointment_date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
                    status TEXT NOT NULL DEFAULT 'scheduled',
                    consultation_location TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS uq_doctor_active_slot
                    ON appointments (doctor_id, appointment_date, start_time)
                    WHERE status IN ('scheduled', 'rescheduled');

                CREATE TABLE IF NOT EXISTS notifications (
                    id TEXT PRIMARY KEY,
                    case_id TEXT REFERENCES mri_cases(id) ON DELETE SET NULL,
                    patient_id TEXT REFERENCES patients(id) ON DELETE CASCADE,
                    appointment_id TEXT REFERENCES appointments(id) ON DELETE SET NULL,
                    channel TEXT NOT NULL DEFAULT 'email',
                    recipient_email TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    provider_message_id TEXT,
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT,
                    sent_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id TEXT PRIMARY KEY,
                    actor_id TEXT,
                    actor_role TEXT,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    ip_address TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_agent_logs_case_step ON agent_execution_logs(case_id, step_order);
                CREATE INDEX IF NOT EXISTS idx_case_images_latest ON mri_images(case_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_agent_runs_latest ON agent_runs(case_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_cases_doctor_created ON mri_cases(assigned_doctor_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_notifications_case_created ON notifications(case_id, created_at DESC);
                """
            )
            for event in ("INSERT", "UPDATE"):
                conn.executescript(f"""
                    CREATE TRIGGER IF NOT EXISTS appointments_overlap_{event}
                    BEFORE {event} ON appointments
                    WHEN NEW.status IN ('scheduled', 'rescheduled')
                    BEGIN
                        SELECT RAISE(ABORT, 'Appointment unavailable')
                        WHERE EXISTS (
                            SELECT 1 FROM appointments
                            WHERE doctor_id = NEW.doctor_id AND appointment_date = NEW.appointment_date
                            AND id <> NEW.id AND status IN ('scheduled', 'rescheduled')
                            AND time(start_time) < time(NEW.end_time) AND time(end_time) > time(NEW.start_time)
                        ) OR EXISTS (
                            SELECT 1 FROM doctor_availability
                            WHERE doctor_id = NEW.doctor_id AND available_date = NEW.appointment_date AND is_blocked = 1
                            AND time(start_time) < time(NEW.end_time) AND time(end_time) > time(NEW.start_time)
                        );
                    END;
                """)
            conn.commit()

    def _row_to_dict(self, row: Optional[sqlite3.Row], json_fields: Tuple[str, ...] = ()) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        d = dict(row)
        for field in json_fields:
            if field in d and isinstance(d[field], str):
                try:
                    d[field] = json.loads(d[field])
                except Exception:
                    pass
        for bool_field in (
            "is_active",
            "is_valid",
            "models_agree",
            "low_confidence_flag",
            "manual_review_required",
            "released_to_patient",
            "release_heatmaps_to_patient",
            "is_blocked",
        ):
            if bool_field in d and isinstance(d[bool_field], int):
                d[bool_field] = bool(d[bool_field])
        return d

    # -------------------- Profiles & Doctors --------------------

    def verify_supabase_user(self, token: str):
        # Explicit JWT lookup only. Serialized + cached to avoid Windows HTTP/2 WinError 10035.
        if not token or not self._supabase:
            raise ValueError("Missing Supabase credentials")
        import time

        now = time.monotonic()
        cache = getattr(self, "_auth_cache", None)
        if cache is None:
            cache = {}
            self._auth_cache = cache

        with self._lock:
            cached = cache.get(token)
            if cached and cached[0] > now:
                return cached[1]
            last_err = None
            for _ in range(3):
                try:
                    resp = self._supabase.auth.get_user(token)
                    cache[token] = (now + 20.0, resp)
                    if len(cache) > 200:
                        for k in [k for k, v in cache.items() if v[0] <= now]:
                            cache.pop(k, None)
                    return resp
                except OSError as exc:
                    last_err = exc
                    time.sleep(0.05)
            raise last_err if last_err else RuntimeError("Supabase auth check failed.")

    def get_session_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        """Read fresh access flags and linked role IDs (serialized + 20s cache)."""
        import time

        now = time.monotonic()
        cache = getattr(self, "_session_profile_cache", None)
        if cache is None:
            cache = {}
            self._session_profile_cache = cache

        with self._lock:
            cached = cache.get(profile_id)
            if cached and cached[0] > now:
                return cached[1]
            last_err = None
            result = None
            for _ in range(3):
                try:
                    result = (
                        self._supabase.table("profiles")
                        .select("email,full_name,role,is_active,doctor:doctors!doctors_profile_id_fkey(id),patient:patients!patients_profile_id_fkey(id)")
                        .eq("id", profile_id)
                        .is_("patient.deleted_at", "null")
                        .limit(1)
                        .execute()
                    )
                    break
                except OSError as exc:
                    last_err = exc
                    time.sleep(0.05)
            if result is None and last_err is not None:
                raise last_err
            if not result or not result.data:
                cache[profile_id] = (now + 10.0, None)
                return None
            row = dict(result.data[0])
            for role in ("doctor", "patient"):
                relation = row.pop(role, None)
                if isinstance(relation, list):
                    relation = relation[0] if relation else None
                row[role + "_id"] = relation["id"] if relation and row["role"] == role else None
            cache[profile_id] = (now + 20.0, row)
            return row

    def get_profile_by_id(self, profile_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("profiles").select("*").eq("id", profile_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            return self._row_to_dict(row)

    def get_profile_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        norm = email.strip().lower()
        if self._supabase:
            res = self._supabase.table("profiles").select("*").eq("email", norm).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute("SELECT * FROM profiles WHERE lower(email) = ?", (norm,)).fetchone()
            return self._row_to_dict(row)

    def create_profile(
        self,
        email: str,
        full_name: str,
        role: str,
        password_hash: Optional[str] = None,
        phone: Optional[str] = None,
        profile_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        pid = profile_id or str(uuid.uuid4())
        now = _now_iso()
        norm_email = email.strip().lower()
        if self._supabase:
            res = (
                self._supabase.table("profiles")
                .insert(
                    {
                        "id": pid,
                        "email": norm_email,
                        "full_name": full_name,
                        "role": role,
                        "phone": phone,
                        "is_active": True,
                    }
                )
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            try:
                conn.execute(
                    """
                    INSERT INTO profiles (id, email, full_name, role, phone, password_hash, is_active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (pid, norm_email, full_name, role, phone, password_hash, now, now),
                )
                conn.commit()
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Profile with email {norm_email} already exists.") from exc
            return self.get_profile_by_id(pid)  # type: ignore[return-value]

    def update_profile_password(self, profile_id: str, password_hash: str) -> None:
        if self._supabase:
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE profiles SET password_hash = ?, updated_at = ? WHERE id = ?",
                (password_hash, _now_iso(), profile_id),
            )
            conn.commit()

    def update_profile_name(self, profile_id: str, full_name: str) -> None:
        if self._supabase:
            self._supabase.table("profiles").update({"full_name": full_name}).eq("id", profile_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE profiles SET full_name = ?, updated_at = ? WHERE id = ?",
                (full_name, _now_iso(), profile_id),
            )
            conn.commit()

    def update_doctor_details(
        self,
        profile_id: str,
        specialization: Optional[str] = None,
        consultation_location: Optional[str] = None,
    ) -> None:
        updates: Dict[str, Any] = {}
        if specialization is not None:
            updates["specialization"] = specialization
        if consultation_location is not None:
            updates["consultation_location"] = consultation_location
        if not updates:
            return
        if self._supabase:
            self._supabase.table("doctors").update(updates).eq("profile_id", profile_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            fields = [f"{k} = ?" for k in updates] + ["updated_at = ?"]
            vals = list(updates.values()) + [_now_iso(), profile_id]
            conn.execute(f"UPDATE doctors SET {', '.join(fields)} WHERE profile_id = ?", vals)
            conn.commit()

    def create_doctor(
        self,
        profile_id: str,
        specialization: str = "Neuroradiology & Neurology",
        license_number: Optional[str] = None,
        department: str = "Radiology & Neuro-Oncology",
        consultation_location: str = "MarsShotX Consultation Suite, Floor 2",
        mri_team_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        did = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = (
                self._supabase.table("doctors")
                .insert(
                    {
                        "id": did,
                        "profile_id": profile_id,
                        "specialization": specialization,
                        "license_number": license_number,
                        "department": department,
                        "consultation_location": consultation_location,
                        "mri_team_id": mri_team_id,
                        "is_active": True,
                    }
                )
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO doctors (id, profile_id, specialization, license_number, department, consultation_location, mri_team_id, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (did, profile_id, specialization, license_number, department, consultation_location, mri_team_id, now, now),
            )
            conn.commit()
            return self.get_doctor_by_id(did)  # type: ignore[return-value]

    def get_doctor_by_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("doctors").select("*, profiles!doctors_profile_id_fkey(*)").eq("profile_id", profile_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                """
                SELECT d.*, p.full_name, p.email, p.phone
                FROM doctors d
                JOIN profiles p ON p.id = d.profile_id
                WHERE d.profile_id = ?
                """,
                (profile_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def get_doctor_by_id(self, doctor_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("doctors").select("*, profiles!doctors_profile_id_fkey(*)").eq("id", doctor_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                """
                SELECT d.*, p.full_name, p.email, p.phone
                FROM doctors d
                JOIN profiles p ON p.id = d.profile_id
                WHERE d.id = ?
                """,
                (doctor_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def list_doctors(self) -> List[Dict[str, Any]]:
        if self._supabase:
            res = (
                self._supabase.table("doctors")
                .select("*, prof:profiles!doctors_profile_id_fkey(full_name, email, phone), team:profiles!doctors_mri_team_id_fkey(full_name)")
                .eq("is_active", True)
                .execute()
            )
            out = []
            for item in res.data or []:
                prof = item.pop("prof", {}) or {}
                team = item.pop("team", {}) or {}
                item["full_name"] = prof.get("full_name", "")
                item["email"] = prof.get("email", "")
                item["phone"] = prof.get("phone", "")
                item["mri_team_name"] = team.get("full_name")
                out.append(item)
            return out
        with self._lock:
            rows = self._get_conn().execute(
                """
                SELECT d.*, p.full_name, p.email, p.phone, tp.full_name AS mri_team_name
                FROM doctors d
                JOIN profiles p ON p.id = d.profile_id
                LEFT JOIN profiles tp ON tp.id = d.mri_team_id
                WHERE d.is_active = 1
                ORDER BY p.full_name ASC
                """
            ).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    # -------------------- Patients --------------------

    def create_patient(self, data: Dict[str, Any]) -> Dict[str, Any]:
        pid = str(uuid.uuid4())
        now = _now_iso()
        invite_token = str(uuid.uuid4())
        if self._supabase:
            payload = {
                "id": pid,
                "patient_code": data["patient_code"],
                "full_name": data["full_name"],
                "age": data["age"],
                "gender": data.get("gender"),
                "phone": data["phone"],
                "email": data["email"].strip().lower(),
                "assigned_doctor_id": data["assigned_doctor_id"],
                "clinical_notes": data.get("clinical_notes"),
                "created_by": data.get("created_by"),
            }
            res = self._supabase.table("patients").insert(payload).execute()
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            try:
                conn.execute(
                    """
                    INSERT INTO patients (
                        id, patient_code, profile_id, full_name, age, gender, phone, email,
                        assigned_doctor_id, clinical_notes, created_by, invite_token, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        data["patient_code"],
                        data.get("profile_id"),
                        data["full_name"],
                        data["age"],
                        data.get("gender"),
                        data["phone"],
                        data["email"].strip().lower(),
                        data["assigned_doctor_id"],
                        data.get("clinical_notes"),
                        data.get("created_by"),
                        invite_token,
                        now,
                        now,
                    ),
                )
                conn.commit()
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Patient ID '{data['patient_code']}' already exists.") from exc
            return self.get_patient(pid)  # type: ignore[return-value]

    def get_patient(self, patient_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("patients").select("*").eq("id", patient_id).is_("deleted_at", "null").limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                """
                SELECT p.*, dp.full_name AS assigned_doctor_name, d.specialization AS assigned_doctor_specialization,
                       d.consultation_location AS assigned_doctor_location
                FROM patients p
                JOIN doctors d ON d.id = p.assigned_doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                WHERE p.id = ? AND p.deleted_at IS NULL
                """,
                (patient_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def get_patient_by_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("patients").select("*").eq("profile_id", profile_id).is_("deleted_at", "null").limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                """
                SELECT p.*, dp.full_name AS assigned_doctor_name, d.specialization AS assigned_doctor_specialization,
                       d.consultation_location AS assigned_doctor_location
                FROM patients p
                JOIN doctors d ON d.id = p.assigned_doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                WHERE p.profile_id = ? AND p.deleted_at IS NULL
                """,
                (profile_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def get_patient_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        norm = email.strip().lower()
        if self._supabase:
            res = self._supabase.table("patients").select("*").eq("email", norm).is_("deleted_at", "null").limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                "SELECT * FROM patients WHERE lower(email) = ? AND deleted_at IS NULL LIMIT 1",
                (norm,),
            ).fetchone()
            return self._row_to_dict(row)

    def unlinked_patient(self, email: str) -> Optional[dict]:
        """Never guess which chart to activate when an address is shared."""
        if self._supabase:
            rows = (self._supabase.table("patients").select("id,profile_id,email,full_name,phone")
                    .eq("email", email).is_("deleted_at", "null").limit(2).execute().data)
        else:
            with self._lock:
                rows = self._get_conn().execute(
                    "SELECT * FROM patients WHERE lower(email)=? AND deleted_at IS NULL LIMIT 2", (email,)
                ).fetchall()
        if len(rows) != 1 or rows[0]["profile_id"]:
            return None
        return dict(rows[0])

    def link_patient_profile(self, patient_id: str, profile_id: str) -> None:
        if self._supabase:
            self._supabase.table("patients").update({"profile_id": profile_id}).eq("id", patient_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE patients SET profile_id = ?, updated_at = ? WHERE id = ?",
                (profile_id, _now_iso(), patient_id),
            )
            conn.commit()

    def list_patients(
        self,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        if self._supabase:
            q = self._supabase.table("patients").select("*").is_("deleted_at", "null").order("created_at", desc=True).range(offset, offset + limit - 1)
            if search:
                q = q.or_(f"full_name.ilike.%{search}%,patient_code.ilike.%{search}%")
            return q.execute().data or []
        with self._lock:
            sql = """
                SELECT p.*, dp.full_name AS assigned_doctor_name
                FROM patients p
                JOIN doctors d ON d.id = p.assigned_doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                WHERE p.deleted_at IS NULL
            """
            params: List[Any] = []
            if search:
                sql += " AND (lower(p.full_name) LIKE ? OR lower(p.patient_code) LIKE ?)"
                term = f"%{search.strip().lower()}%"
                params.extend([term, term])
            sql += " ORDER BY p.created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    # -------------------- MRI Cases & Images --------------------

    def create_case(
        self,
        case_code: str,
        patient_id: str,
        assigned_doctor_id: str,
        uploaded_by: Optional[str] = None,
        clinical_notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        cid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = (
                self._supabase.table("mri_cases")
                .insert(
                    {
                        "id": cid,
                        "case_code": case_code,
                        "patient_id": patient_id,
                        "assigned_doctor_id": assigned_doctor_id,
                        "uploaded_by": uploaded_by,
                        "status": "registered",
                        "current_stage": "Case Created",
                        "stage_progress": 5,
                        "review_status": "pending",
                        "clinical_notes": clinical_notes,
                    }
                )
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO mri_cases (
                    id, case_code, patient_id, assigned_doctor_id, uploaded_by,
                    status, current_stage, stage_progress, review_status, clinical_notes, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 'registered', 'Case Created', 5, 'pending', ?, ?, ?)
                """,
                (cid, case_code, patient_id, assigned_doctor_id, uploaded_by, clinical_notes, now, now),
            )
            conn.commit()
            return self.get_case(cid)  # type: ignore[return-value]

    @staticmethod
    def _case_fields() -> str:
        return (
            "*, patients(full_name, patient_code, age, gender, email, phone, profile_id), "
            "doctors(specialization, consultation_location, profiles!doctors_profile_id_fkey(full_name))"
        )

    @staticmethod
    def _unpack_case(item: Dict[str, Any]) -> Dict[str, Any]:
        row = dict(item)
        pat = row.pop("patients", {}) or {}
        doc = row.pop("doctors", {}) or {}
        doc_prof = doc.pop("profiles", {}) or {}
        row["patient_name"] = pat.get("full_name", "")
        row["patient_code"] = pat.get("patient_code", "")
        row["patient_age"] = pat.get("age")
        row["patient_gender"] = pat.get("gender")
        row["patient_email"] = pat.get("email", "")
        row["patient_phone"] = pat.get("phone", "")
        row["patient_profile_id"] = pat.get("profile_id")
        row["doctor_name"] = doc_prof.get("full_name", "")
        row["doctor_specialization"] = doc.get("specialization", "")
        row["doctor_location"] = doc.get("consultation_location", "")
        return row

    def get_case_review(self, case_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the staff review in one snapshot, excluding image bytes."""
        if not self._supabase:
            with self._lock:
                case = self.get_case(case_id)
                if not case:
                    return None
                return {
                    "case": case, "report": self.get_report(case_id),
                    "prediction": self.get_ml_prediction(case_id),
                    "heatmaps": self.get_case_heatmaps(case_id),
                    **self.get_case_agent_runs(case_id),
                }
        result = (
            self._supabase.table("mri_cases")
            .select(
                self._case_fields() + ", reports(*), ml_predictions(*), heatmaps(*), "
                "agent_runs(*), agent_execution_logs(id,case_id,agent_run_id,agent_name,"
                "step_order,status,summary,duration_ms,error_message,created_at)"
            )
            .eq("id", case_id).limit(1).execute()
        )
        if not result.data:
            return None
        case = self._unpack_case(result.data[0])

        def single(name: str):
            relation = case.pop(name)
            if isinstance(relation, list):
                return relation[0] if relation else None
            return relation

        return {
            "case": case,
            "report": single("reports"),
            "prediction": single("ml_predictions"),
            "heatmaps": case.pop("heatmaps") or [],
            "runs": sorted(case.pop("agent_runs") or [], key=lambda run: run["created_at"], reverse=True),
            "logs": sorted(case.pop("agent_execution_logs") or [], key=lambda log: log["step_order"]),
        }

    def get_scan_context(self, case_id: str, *, heatmaps: bool = False, patient: bool = False) -> Optional[dict]:
        """Read ownership, release status and file references together, without clinical text."""
        relation = "heatmaps" if heatmaps else "mri_images"
        if self._supabase:
            files = ("heatmaps(id,model_name,map_type,storage_path,released_to_patient)" if heatmaps
                     else "mri_images(storage_path,mime_type,created_at)")
            fields = f"id,case_code,assigned_doctor_id,patient_id,{files}" + (",reports(status)" if patient else "")
            result = self._supabase.table("mri_cases").select(fields).eq("id", case_id).limit(1).execute()
            if not result.data:
                return None
            case = result.data[0]
            report = case.get("reports")
            if isinstance(report, list):
                report = report[0] if report else None
            files = case.get(relation) or []
            if heatmaps and patient:
                files = [row for row in files if row["released_to_patient"]]
            if not heatmaps:
                files.sort(key=lambda row: row["created_at"], reverse=True)
        else:
            case = self.get_case(case_id)
            if not case:
                return None
            report = self.get_report(case_id) if patient else None
            files = self.get_case_heatmaps(case_id, patient_only=patient) if heatmaps else self.get_case_images(case_id)
        return {"assigned_doctor_id": case.get("assigned_doctor_id"), "case_code": case["case_code"], "patient_id": case["patient_id"], "files": files, "approved": (report or {}).get("status") == "approved"}

    def get_case(self, case_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("mri_cases").select(self._case_fields()).eq("id", case_id).limit(1).execute()
            return self._unpack_case(res.data[0]) if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                """
                SELECT c.*, p.full_name AS patient_name, p.patient_code, p.age AS patient_age,
                       p.gender AS patient_gender, p.email AS patient_email, p.phone AS patient_phone,
                       p.profile_id AS patient_profile_id,
                       dp.full_name AS doctor_name, d.specialization AS doctor_specialization,
                       d.consultation_location AS doctor_location
                FROM mri_cases c
                JOIN patients p ON p.id = c.patient_id
                JOIN doctors d ON d.id = c.assigned_doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                WHERE c.id = ?
                """,
                (case_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def list_cases(
        self,
        patient_id: Optional[str] = None,
        doctor_id: Optional[str] = None,
        status: Optional[str] = None,
        review_status: Optional[str] = None,
        search: Optional[str] = None,
        date_filter: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        if self._supabase:
            q = (
                self._supabase.table("mri_cases")
                .select(
                    "*, patients(full_name, patient_code, age, gender), "
                    "doctors(profiles!doctors_profile_id_fkey(full_name)), "
                    "ml_predictions(ensemble_class, models_agree, low_confidence_flag), "
                    "reports(status)"
                )
                .order("created_at", desc=True)
                .range(offset, offset + limit - 1)
            )
            if patient_id:
                q = q.eq("patient_id", patient_id)
            if doctor_id:
                q = q.eq("assigned_doctor_id", doctor_id)
            if status:
                q = q.eq("status", status)
            if review_status:
                q = q.eq("review_status", review_status)
            if date_filter:
                q = q.gte("created_at", f"{date_filter}T00:00:00").lte("created_at", f"{date_filter}T23:59:59")
            rows = q.execute().data or []
            out = []
            for item in rows:
                row = dict(item)
                pat = row.pop("patients", {}) or {}
                doc = row.pop("doctors", {}) or {}
                doc_prof = doc.pop("profiles", {}) or {}
                preds = row.pop("ml_predictions", None)
                reps = row.pop("reports", None)
                pred = preds[0] if isinstance(preds, list) and preds else (preds if isinstance(preds, dict) else {})
                rep = reps[0] if isinstance(reps, list) and reps else (reps if isinstance(reps, dict) else {})
                row["patient_name"] = pat.get("full_name", "")
                row["patient_code"] = pat.get("patient_code", "")
                row["patient_age"] = pat.get("age")
                row["patient_gender"] = pat.get("gender")
                row["doctor_name"] = doc_prof.get("full_name", "")
                row["ensemble_class"] = pred.get("ensemble_class")
                row["models_agree"] = pred.get("models_agree")
                row["low_confidence_flag"] = pred.get("low_confidence_flag")
                row["report_status"] = rep.get("status")
                if search:
                    term = search.strip().lower()
                    if (
                        term not in str(row.get("case_code", "")).lower()
                        and term not in str(row.get("patient_name", "")).lower()
                        and term not in str(row.get("patient_code", "")).lower()
                    ):
                        continue
                out.append(row)
            return out

        with self._lock:
            sql = """
                SELECT c.*, p.full_name AS patient_name, p.patient_code, p.age AS patient_age,
                       dp.full_name AS doctor_name,
                       mp.ensemble_class, mp.models_agree, mp.low_confidence_flag,
                       r.status AS report_status
                FROM mri_cases c
                JOIN patients p ON p.id = c.patient_id
                JOIN doctors d ON d.id = c.assigned_doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                LEFT JOIN ml_predictions mp ON mp.case_id = c.id
                LEFT JOIN reports r ON r.case_id = c.id
                WHERE 1=1
            """
            params: List[Any] = []
            if patient_id:
                sql += " AND c.patient_id = ?"
                params.append(patient_id)
            if doctor_id:
                sql += " AND c.assigned_doctor_id = ?"
                params.append(doctor_id)
            if status:
                sql += " AND c.status = ?"
                params.append(status)
            if review_status:
                sql += " AND c.review_status = ?"
                params.append(review_status)
            if date_filter:
                sql += " AND substr(c.created_at, 1, 10) = ?"
                params.append(date_filter)
            if search:
                sql += " AND (lower(c.case_code) LIKE ? OR lower(p.full_name) LIKE ? OR lower(p.patient_code) LIKE ?)"
                term = f"%{search.strip().lower()}%"
                params.extend([term, term, term])
            sql += " ORDER BY c.created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    def update_case_stage(
        self,
        case_id: str,
        status: str,
        current_stage: str,
        stage_progress: int,
        error_message: Optional[str] = None,
        review_status: Optional[str] = None,
    ) -> None:
        now = _now_iso()
        if self._supabase:
            payload: Dict[str, Any] = {
                "status": status,
                "current_stage": current_stage,
                "stage_progress": stage_progress,
                "error_message": error_message,
            }
            if review_status is not None:
                payload["review_status"] = review_status
            self._supabase.table("mri_cases").update(payload).eq("id", case_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            if review_status is not None:
                conn.execute(
                    """
                    UPDATE mri_cases
                    SET status = ?, current_stage = ?, stage_progress = ?, error_message = ?, review_status = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, current_stage, stage_progress, error_message, review_status, now, case_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE mri_cases
                    SET status = ?, current_stage = ?, stage_progress = ?, error_message = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, current_stage, stage_progress, error_message, now, case_id),
                )
            conn.commit()

    def add_mri_image(self, data: Dict[str, Any]) -> Dict[str, Any]:
        iid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = self._supabase.table("mri_images").insert({"id": iid, **data}).execute()
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO mri_images (
                    id, case_id, storage_path, original_filename, mime_type, file_size_bytes,
                    width, height, sha256_hash, is_valid, validation_notes, uploaded_by, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    iid,
                    data["case_id"],
                    data["storage_path"],
                    data["original_filename"],
                    data["mime_type"],
                    data["file_size_bytes"],
                    data.get("width"),
                    data.get("height"),
                    data["sha256_hash"],
                    1 if data.get("is_valid", True) else 0,
                    data.get("validation_notes"),
                    data.get("uploaded_by"),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM mri_images WHERE id = ?", (iid,)).fetchone()
            return self._row_to_dict(row)  # type: ignore[return-value]

    def get_case_images(self, case_id: str) -> List[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("mri_images").select("*").eq("case_id", case_id).order("created_at", desc=True).execute()
            return res.data or []
        with self._lock:
            rows = self._get_conn().execute(
                "SELECT * FROM mri_images WHERE case_id = ? ORDER BY created_at DESC",
                (case_id,),
            ).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    # -------------------- ML Predictions & Heatmaps --------------------

    def save_ml_prediction(self, case_id: str, pred_data: Dict[str, Any]) -> Dict[str, Any]:
        pid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            self._supabase.table("ml_predictions").delete().eq("case_id", case_id).execute()
            res = self._supabase.table("ml_predictions").insert({"id": pid, "case_id": case_id, **pred_data}).execute()
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute("DELETE FROM ml_predictions WHERE case_id = ?", (case_id,))
            conn.execute(
                """
                INSERT INTO ml_predictions (
                    id, case_id, model_version, resnet18_class, resnet18_scores,
                    efficientnet_b0_class, efficientnet_b0_scores, ensemble_class, ensemble_scores,
                    ensemble_weights, models_agree, prediction_entropy, normalized_entropy,
                    top_two_margin, low_confidence_flag, manual_review_required, calibration_status,
                    uncertainty_flags, limitations, processing_time_ms, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    case_id,
                    pred_data["model_version"],
                    pred_data["resnet18_class"],
                    json.dumps(pred_data["resnet18_scores"]),
                    pred_data["efficientnet_b0_class"],
                    json.dumps(pred_data["efficientnet_b0_scores"]),
                    pred_data["ensemble_class"],
                    json.dumps(pred_data["ensemble_scores"]),
                    json.dumps(pred_data["ensemble_weights"]),
                    1 if pred_data["models_agree"] else 0,
                    pred_data["prediction_entropy"],
                    pred_data["normalized_entropy"],
                    pred_data["top_two_margin"],
                    1 if pred_data["low_confidence_flag"] else 0,
                    1 if pred_data.get("manual_review_required", True) else 0,
                    pred_data.get("calibration_status", "uncalibrated"),
                    json.dumps(pred_data["uncertainty_flags"]),
                    json.dumps(pred_data["limitations"]),
                    pred_data["processing_time_ms"],
                    now,
                ),
            )
            conn.commit()
            return self.get_ml_prediction(case_id)  # type: ignore[return-value]

    def get_ml_prediction(self, case_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("ml_predictions").select("*").eq("case_id", case_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute("SELECT * FROM ml_predictions WHERE case_id = ?", (case_id,)).fetchone()
            return self._row_to_dict(
                row,
                json_fields=(
                    "resnet18_scores",
                    "efficientnet_b0_scores",
                    "ensemble_scores",
                    "ensemble_weights",
                    "uncertainty_flags",
                    "limitations",
                ),
            )

    def save_heatmaps(self, rows: List[Dict[str, Any]]) -> None:
        if self._supabase:
            self._supabase.table("heatmaps").upsert(
                [{"id": str(uuid.uuid4()), **row} for row in rows],
                on_conflict="case_id,model_name,map_type",
            ).execute()
        else:
            for row in rows:
                self.save_heatmap(row)

    def save_heatmap(self, data: Dict[str, Any]) -> Dict[str, Any]:
        hid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = (
                self._supabase.table("heatmaps")
                .upsert({"id": hid, **data}, on_conflict="case_id,model_name,map_type")
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "DELETE FROM heatmaps WHERE case_id = ? AND model_name = ? AND map_type = ?",
                (data["case_id"], data["model_name"], data["map_type"]),
            )
            conn.execute(
                """
                INSERT INTO heatmaps (
                    id, case_id, target_class, target_index, model_name, map_type,
                    storage_path, released_to_patient, disclaimer, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hid,
                    data["case_id"],
                    data["target_class"],
                    data["target_index"],
                    data["model_name"],
                    data["map_type"],
                    data["storage_path"],
                    1 if data.get("released_to_patient", False) else 0,
                    data["disclaimer"],
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM heatmaps WHERE id = ?", (hid,)).fetchone()
            return self._row_to_dict(row)  # type: ignore[return-value]

    def get_case_heatmaps(self, case_id: str, patient_only: bool = False) -> List[Dict[str, Any]]:
        if self._supabase:
            q = self._supabase.table("heatmaps").select("*").eq("case_id", case_id)
            if patient_only:
                q = q.eq("released_to_patient", True)
            return q.execute().data or []
        with self._lock:
            sql = "SELECT * FROM heatmaps WHERE case_id = ?"
            params: List[Any] = [case_id]
            if patient_only:
                sql += " AND released_to_patient = 1"
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    def release_heatmaps_to_patient(self, case_id: str, released: bool) -> None:
        if self._supabase:
            self._supabase.table("heatmaps").update({"released_to_patient": released}).eq("case_id", case_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE heatmaps SET released_to_patient = ? WHERE case_id = ?",
                (1 if released else 0, case_id),
            )
            conn.commit()

    # -------------------- Agent Runs & Logs --------------------

    def create_agent_run(self, case_id: str, model_used: str) -> Dict[str, Any]:
        rid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = (
                self._supabase.table("agent_runs")
                .insert({"id": rid, "case_id": case_id, "status": "running", "model_used": model_used})
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO agent_runs (id, case_id, status, model_used, started_at, created_at)
                VALUES (?, ?, 'running', ?, ?, ?)
                """,
                (rid, case_id, model_used, now, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM agent_runs WHERE id = ?", (rid,)).fetchone()
            return self._row_to_dict(row, json_fields=("verification_issues",))  # type: ignore[return-value]

    def update_agent_run(
        self,
        run_id: str,
        status: str,
        coordinator_summary: Optional[str] = None,
        verification_status: Optional[str] = None,
        verification_issues: Optional[List[str]] = None,
        error_message: Optional[str] = None,
    ) -> None:
        now = _now_iso()
        if self._supabase:
            payload: Dict[str, Any] = {
                "status": status,
                "coordinator_summary": coordinator_summary,
                "verification_status": verification_status,
                "verification_issues": verification_issues or [],
                "completed_at": now,
                "error_message": error_message,
            }
            self._supabase.table("agent_runs").update(payload).eq("id", run_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                UPDATE agent_runs
                SET status = ?, coordinator_summary = ?, verification_status = ?,
                    verification_issues = ?, completed_at = ?, error_message = ?
                WHERE id = ?
                """,
                (
                    status,
                    coordinator_summary,
                    verification_status,
                    json.dumps(verification_issues or []),
                    now,
                    error_message,
                    run_id,
                ),
            )
            conn.commit()

    def add_agent_log(
        self,
        agent_run_id: str,
        case_id: str,
        agent_name: str,
        step_order: int,
        status: str,
        summary: str,
        output_json: Optional[Dict[str, Any]] = None,
        duration_ms: Optional[float] = None,
        error_message: Optional[str] = None,
    ) -> Dict[str, Any]:
        lid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = (
                self._supabase.table("agent_execution_logs")
                .insert(
                    {
                        "id": lid,
                        "agent_run_id": agent_run_id,
                        "case_id": case_id,
                        "agent_name": agent_name,
                        "step_order": step_order,
                        "status": status,
                        "summary": summary,
                        "output_json": output_json,
                        "duration_ms": duration_ms,
                        "error_message": error_message,
                    }
                )
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO agent_execution_logs (
                    id, agent_run_id, case_id, agent_name, step_order, status,
                    summary, output_json, duration_ms, error_message, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lid,
                    agent_run_id,
                    case_id,
                    agent_name,
                    step_order,
                    status,
                    summary,
                    json.dumps(output_json) if output_json is not None else None,
                    duration_ms,
                    error_message,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM agent_execution_logs WHERE id = ?", (lid,)).fetchone()
            return self._row_to_dict(row, json_fields=("output_json",))  # type: ignore[return-value]

    def get_analysis_activity(self, case_id: str) -> Optional[dict]:
        """One small read for the live technician panel. No image bytes or report history."""
        if not self._supabase:
            if not self.get_case(case_id):
                return None
            return {**self.get_case_agent_runs(case_id), "prediction": self.get_ml_prediction(case_id)}
        result = (self._supabase.table("mri_cases").select(
            "id,agent_runs(*),agent_execution_logs(id,case_id,agent_run_id,agent_name,step_order,"
            "status,summary,duration_ms,error_message,created_at),ml_predictions(*)"
        ).eq("id", case_id).limit(1).execute())
        if not result.data:
            return None
        row = result.data[0]
        prediction = row["ml_predictions"]
        if isinstance(prediction, list):
            prediction = prediction[0] if prediction else None
        return {
            "runs": sorted(row["agent_runs"] or [], key=lambda run: run["created_at"], reverse=True),
            "logs": sorted(row["agent_execution_logs"] or [], key=lambda log: log["step_order"]),
            "prediction": prediction,
        }

    def get_case_agent_runs(self, case_id: str) -> Dict[str, Any]:
        if self._supabase:
            runs = (
                self._supabase.table("agent_runs")
                .select("*")
                .eq("case_id", case_id)
                .order("created_at", desc=True)
                .execute()
                .data
                or []
            )
            logs = (
                self._supabase.table("agent_execution_logs")
                .select("*")
                .eq("case_id", case_id)
                .order("step_order")
                .execute()
                .data
                or []
            )
            return {"runs": runs, "logs": logs}
        with self._lock:
            run_rows = self._get_conn().execute(
                "SELECT * FROM agent_runs WHERE case_id = ? ORDER BY created_at DESC",
                (case_id,),
            ).fetchall()
            log_rows = self._get_conn().execute(
                "SELECT * FROM agent_execution_logs WHERE case_id = ? ORDER BY step_order ASC, created_at ASC",
                (case_id,),
            ).fetchall()
            return {
                "runs": [self._row_to_dict(r, json_fields=("verification_issues",)) for r in run_rows],
                "logs": [self._row_to_dict(l, json_fields=("output_json",)) for l in log_rows],
            }

    # -------------------- Reports --------------------

    def upsert_ai_draft_report(
        self,
        case_id: str,
        ai_draft_json: Optional[Dict[str, Any]],
        ai_draft_text: Optional[str],
        status: str = "draft",
    ) -> Dict[str, Any]:
        now = _now_iso()
        existing = self.get_report(case_id)
        if self._supabase:
            if existing:
                res = (
                    self._supabase.table("reports")
                    .update({"ai_draft_json": ai_draft_json, "ai_draft_text": ai_draft_text, "status": status})
                    .eq("case_id", case_id)
                    .execute()
                )
            else:
                res = (
                    self._supabase.table("reports")
                    .insert(
                        {
                            "id": str(uuid.uuid4()),
                            "case_id": case_id,
                            "ai_draft_json": ai_draft_json,
                            "ai_draft_text": ai_draft_text,
                            "doctor_report_text": ai_draft_text,
                            "status": status,
                        }
                    )
                    .execute()
                )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            if existing:
                conn.execute(
                    """
                    UPDATE reports
                    SET ai_draft_json = ?, ai_draft_text = ?, status = ?, updated_at = ?
                    WHERE case_id = ?
                    """,
                    (
                        json.dumps(ai_draft_json) if ai_draft_json is not None else None,
                        ai_draft_text,
                        status,
                        now,
                        case_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO reports (
                        id, case_id, ai_draft_json, ai_draft_text, doctor_report_text,
                        status, version, version_history, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 1, '[]', ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        case_id,
                        json.dumps(ai_draft_json) if ai_draft_json is not None else None,
                        ai_draft_text,
                        ai_draft_text,
                        status,
                        now,
                        now,
                    ),
                )
            conn.commit()
            return self.get_report(case_id)  # type: ignore[return-value]

    def get_report_context(self, case_id: str, pdf_only: bool = False) -> Optional[dict]:
        if self._supabase:
            fields = "status,pdf_storage_path" if pdf_only else "*"
            result = (self._supabase.table("mri_cases")
                      .select(f"patient_id,case_code,reports({fields})").eq("id", case_id).limit(1).execute())
            if not result.data:
                return None
            case = result.data[0]
            report = case.pop("reports")
            case["report"] = (report[0] if report else None) if isinstance(report, list) else report
            return case
        case = self.get_case(case_id)
        return {**case, "report": self.get_report(case_id)} if case else None

    def get_report(self, case_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("reports").select("*").eq("case_id", case_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute("SELECT * FROM reports WHERE case_id = ?", (case_id,)).fetchone()
            return self._row_to_dict(row, json_fields=("ai_draft_json", "version_history"))

    def save_doctor_draft_report(
        self,
        case_id: str,
        doctor_report_text: str,
        clinical_observations: Optional[str],
        doctor_recommendations: Optional[str],
        release_heatmaps_to_patient: bool,
        editor_id: str,
    ) -> Dict[str, Any]:
        existing = self.get_report(case_id)
        if not existing:
            raise NotFoundError(f"Report not found for case {case_id}")
        if existing["status"] == "approved":
            raise ConflictError("Approved reports cannot be overwritten as drafts.")

        now = _now_iso()
        history = list(existing.get("version_history") or [])
        history.append(
            {
                "version": existing["version"],
                "saved_at": now,
                "saved_by": editor_id,
                "status": existing["status"],
                "doctor_report_text": existing.get("doctor_report_text"),
            }
        )
        new_version = int(existing["version"]) + 1

        if self._supabase:
            res = (
                self._supabase.table("reports")
                .update(
                    {
                        "doctor_report_text": doctor_report_text,
                        "clinical_observations": clinical_observations,
                        "doctor_recommendations": doctor_recommendations,
                        "release_heatmaps_to_patient": release_heatmaps_to_patient,
                        "version": new_version,
                        "version_history": history,
                    }
                )
                .eq("case_id", case_id)
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                UPDATE reports
                SET doctor_report_text = ?, clinical_observations = ?, doctor_recommendations = ?,
                    release_heatmaps_to_patient = ?, version = ?, version_history = ?, updated_at = ?
                WHERE case_id = ?
                """,
                (
                    doctor_report_text,
                    clinical_observations,
                    doctor_recommendations,
                    1 if release_heatmaps_to_patient else 0,
                    new_version,
                    json.dumps(history),
                    now,
                    case_id,
                ),
            )
            conn.commit()
            return self.get_report(case_id)  # type: ignore[return-value]

    def set_report_pdf_path(self, case_id: str, pdf_storage_path: str) -> None:
        now = _now_iso()
        if self._supabase:
            self._supabase.table("reports").update({"pdf_storage_path": pdf_storage_path}).eq("case_id", case_id).execute()
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "UPDATE reports SET pdf_storage_path = ?, updated_at = ? WHERE case_id = ?",
                (pdf_storage_path, now, case_id),
            )
            conn.commit()

    def _check_slot(self, doctor_id: str, day: str, start: str, end: str, exclude_id: Optional[str] = None) -> None:
        try:
            begin, finish = time.fromisoformat(start), time.fromisoformat(end)
            when = datetime.fromisoformat(day + "T" + start).replace(tzinfo=ZoneInfo("Asia/Kolkata"))
        except ValueError as exc:
            raise ConflictError("Choose a valid appointment date and time.") from exc
        if finish <= begin or when <= datetime.now(timezone.utc):
            raise ConflictError("Choose a future appointment with a valid end time.")
        if not self._supabase:
            return  # The SQLite triggers check overlaps inside the write transaction.
        appointments = (
            self._supabase.table("appointments").select("id").eq("doctor_id", doctor_id)
            .eq("appointment_date", day).in_("status", ["scheduled", "rescheduled"])
            .lt("start_time", end).gt("end_time", start)
        )
        if exclude_id:
            appointments = appointments.neq("id", exclude_id)
        if appointments.limit(1).execute().data:
            raise ConflictError("That time is already booked. Choose another visit time.")
        blocked = (
            self._supabase.table("doctor_availability").select("id").eq("doctor_id", doctor_id)
            .eq("available_date", day).eq("is_blocked", True)
            .lt("start_time", end).gt("end_time", start).limit(1).execute().data
        )
        if blocked:
            raise ConflictError("That time is blocked on the doctor calendar.")

    def approve_report_and_book_appointment(
        self,
        case_id: str,
        doctor_id: str,
        doctor_report_text: str,
        clinical_observations: Optional[str],
        doctor_recommendations: Optional[str],
        release_heatmaps_to_patient: bool,
        appointment_date: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        consultation_location: Optional[str] = None,
        appointment_notes: Optional[str] = None,
        schedule_appointment: bool = True,
    ) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], bool]:
        """Idempotent transactional approval + optional appointment booking."""
        case = self.get_case(case_id)
        if not case:
            raise NotFoundError(f"Case {case_id} not found.")
        existing_report = self.get_report(case_id)
        if not existing_report:
            raise NotFoundError(f"Report for case {case_id} not found.")

        # Idempotency check: if already approved, return existing report & appointment
        if existing_report["status"] == "approved":
            existing_appts = self.list_appointments(case_id=case_id)
            return existing_report, (existing_appts[0] if existing_appts else None), True

        now = _now_iso()
        if schedule_appointment:
            if not (appointment_date and start_time and end_time):
                raise ConflictError("Choose an appointment time.")
            self._check_slot(doctor_id, appointment_date, start_time, end_time)
        appt_id = str(uuid.uuid4())
        appt: Optional[Dict[str, Any]] = None

        if self._supabase:
            if schedule_appointment and appointment_date and start_time and end_time:
                try:
                    appt_res = (
                        self._supabase.table("appointments")
                        .insert(
                            {
                                "id": appt_id,
                                "case_id": case_id,
                                "patient_id": case["patient_id"],
                                "doctor_id": doctor_id,
                                "appointment_date": appointment_date,
                                "start_time": start_time,
                                "end_time": end_time,
                                "timezone": "Asia/Kolkata",
                                "status": "scheduled",
                                "consultation_location": consultation_location,
                                "notes": appointment_notes,
                            }
                        )
                        .execute()
                    )
                    appt = appt_res.data[0]
                except Exception as exc:
                    raise ConflictError(f"Selected appointment slot is unavailable: {exc}") from exc

            history = list(existing_report.get("version_history") or [])
            history.append(
                {
                    "version": existing_report["version"],
                    "saved_at": now,
                    "saved_by": doctor_id,
                    "status": "approved",
                }
            )
            rep_res = (
                self._supabase.table("reports")
                .update(
                    {
                        "doctor_report_text": doctor_report_text,
                        "clinical_observations": clinical_observations,
                        "doctor_recommendations": doctor_recommendations,
                        "release_heatmaps_to_patient": release_heatmaps_to_patient,
                        "status": "approved",
                        "approved_by": doctor_id,
                        "approved_at": now,
                        "version": int(existing_report["version"]) + 1,
                        "version_history": history,
                    }
                )
                .eq("case_id", case_id)
                .execute()
            )
            self.release_heatmaps_to_patient(case_id, release_heatmaps_to_patient)
            self.update_case_stage(case_id, "approved", "Doctor Approved", 100, review_status="approved")
            return rep_res.data[0], appt, False

        with self._lock:
            conn = self._get_conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                if schedule_appointment and appointment_date and start_time and end_time:
                    blocked = conn.execute(
                        """
                        SELECT 1 FROM doctor_availability
                        WHERE doctor_id = ? AND available_date = ? AND start_time = ? AND is_blocked = 1
                        """,
                        (doctor_id, appointment_date, start_time),
                    ).fetchone()
                    if blocked:
                        raise ConflictError("Selected appointment slot is blocked by the doctor.")

                    conn.execute(
                        """
                        INSERT INTO appointments (
                            id, case_id, patient_id, doctor_id, appointment_date, start_time, end_time,
                            timezone, status, consultation_location, notes, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'Asia/Kolkata', 'scheduled', ?, ?, ?, ?)
                        """,
                        (
                            appt_id,
                            case_id,
                            case["patient_id"],
                            doctor_id,
                            appointment_date,
                            start_time,
                            end_time,
                            consultation_location,
                            appointment_notes,
                            now,
                            now,
                        ),
                    )

                history = list(existing_report.get("version_history") or [])
                history.append(
                    {
                        "version": existing_report["version"],
                        "saved_at": now,
                        "saved_by": doctor_id,
                        "status": "approved",
                    }
                )
                conn.execute(
                    """
                    UPDATE reports
                    SET doctor_report_text = ?, clinical_observations = ?, doctor_recommendations = ?,
                        release_heatmaps_to_patient = ?, status = 'approved', approved_by = ?,
                        approved_at = ?, version = ?, version_history = ?, updated_at = ?
                    WHERE case_id = ?
                    """,
                    (
                        doctor_report_text,
                        clinical_observations,
                        doctor_recommendations,
                        1 if release_heatmaps_to_patient else 0,
                        doctor_id,
                        now,
                        int(existing_report["version"]) + 1,
                        json.dumps(history),
                        now,
                        case_id,
                    ),
                )
                conn.execute(
                    "UPDATE heatmaps SET released_to_patient = ? WHERE case_id = ?",
                    (1 if release_heatmaps_to_patient else 0, case_id),
                )
                conn.execute(
                    """
                    UPDATE mri_cases
                    SET status = 'approved', current_stage = 'Doctor Approved', stage_progress = 100,
                        review_status = 'approved', updated_at = ?
                    WHERE id = ?
                    """,
                    (now, case_id),
                )
                conn.commit()
            except sqlite3.IntegrityError as exc:
                conn.rollback()
                raise ConflictError("Selected appointment slot is already booked.") from exc
            except Exception:
                conn.rollback()
                raise

            return (
                self.get_report(case_id),  # type: ignore[return-value]
                self.get_appointment(appt_id) if (schedule_appointment and appointment_date) else None,
                False,
            )

    # -------------------- Availability & Appointments --------------------

    def upsert_doctor_availability(
        self,
        doctor_id: str,
        available_date: str,
        start_time: str,
        end_time: str,
        is_blocked: bool = False,
        block_reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        aid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = (
                self._supabase.table("doctor_availability")
                .upsert(
                    {
                        "id": aid,
                        "doctor_id": doctor_id,
                        "available_date": available_date,
                        "start_time": start_time,
                        "end_time": end_time,
                        "is_blocked": is_blocked,
                        "block_reason": block_reason,
                    },
                    on_conflict="doctor_id,available_date,start_time",
                )
                .execute()
            )
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                "DELETE FROM doctor_availability WHERE doctor_id = ? AND available_date = ? AND start_time = ?",
                (doctor_id, available_date, start_time),
            )
            conn.execute(
                """
                INSERT INTO doctor_availability (
                    id, doctor_id, available_date, start_time, end_time, is_blocked, block_reason, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (aid, doctor_id, available_date, start_time, end_time, 1 if is_blocked else 0, block_reason, now, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM doctor_availability WHERE id = ?", (aid,)).fetchone()
            return self._row_to_dict(row)  # type: ignore[return-value]

    def get_doctor_availability(self, doctor_id: str, date_from: Optional[str] = None) -> List[Dict[str, Any]]:
        if self._supabase:
            q = self._supabase.table("doctor_availability").select("*").eq("doctor_id", doctor_id).order("available_date")
            if date_from:
                q = q.gte("available_date", date_from)
            return q.execute().data or []
        with self._lock:
            sql = "SELECT * FROM doctor_availability WHERE doctor_id = ?"
            params: List[Any] = [doctor_id]
            if date_from:
                sql += " AND available_date >= ?"
                params.append(date_from)
            sql += " ORDER BY available_date ASC, start_time ASC"
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    def discard_unbooked_upload(self, case_id: str, code: str, uploader: str) -> bool:
        """Compensate only a newly created visit upload with no appointment."""
        if not code.startswith("VISIT-") or self.list_appointments(case_id=case_id):
            return False
        if self._supabase:
            result = (self._supabase.table("mri_cases").delete().eq("id", case_id)
                      .eq("case_code", code).eq("uploaded_by", uploader).eq("status", "registered").execute())
            return bool(result.data)
        with self._lock, self._get_conn() as conn:
            return conn.execute("""DELETE FROM mri_cases WHERE id=? AND case_code=? AND uploaded_by=?
                AND status='registered' AND NOT EXISTS (SELECT 1 FROM appointments WHERE case_id=?)""",
                (case_id, code, uploader, case_id)).rowcount == 1

    def booking_calendar(self, first: str, last: str):
        """Only select scheduling data. The public response contains times, never other patients."""
        if self._supabase:
            slots = (self._supabase.table("doctor_availability")
                     .select("doctor_id,available_date,start_time,end_time,is_blocked,"
                             "doctors!inner(is_active,consultation_location,profiles!doctors_profile_id_fkey(is_active,full_name))")
                     .gte("available_date", first).lte("available_date", last).execute().data)
            active = []
            for slot in slots:
                doctor = slot.pop("doctors")
                if doctor["is_active"] and (doctor.get("profiles") or {}).get("is_active"):
                    active.append({**slot, "location": doctor["consultation_location"], "doctor_name":doctor["profiles"]["full_name"]})
            booked = (self._supabase.table("appointments")
                      .select("doctor_id,patient_id,appointment_date,start_time,end_time")
                      .in_("status", ["scheduled", "rescheduled"]).gte("appointment_date", first)
                      .lte("appointment_date", last).execute().data)
            return active, booked
        with self._lock:
            conn = self._get_conn()
            slots = conn.execute("""
                SELECT a.*, p.full_name AS doctor_name, d.consultation_location AS location FROM doctor_availability a
                JOIN doctors d ON d.id=a.doctor_id JOIN profiles p ON p.id=d.profile_id
                WHERE a.available_date BETWEEN ? AND ? AND d.is_active=1 AND p.is_active=1
            """, (first, last)).fetchall()
            booked = conn.execute("""
                SELECT doctor_id,patient_id,appointment_date,start_time,end_time FROM appointments
                WHERE appointment_date BETWEEN ? AND ? AND status IN ('scheduled','rescheduled')
            """, (first, last)).fetchall()
            return [dict(r) for r in slots], [dict(r) for r in booked]

    def create_appointment(self, data: Dict[str, Any]) -> Dict[str, Any]:
        self._check_slot(data["doctor_id"], data["appointment_date"], data["start_time"], data["end_time"])
        aid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            try:
                res = self._supabase.table("appointments").insert({"id": aid, **data}).execute()
                return res.data[0]
            except Exception as exc:
                raise ConflictError(f"Appointment slot conflict: {exc}") from exc
        with self._lock:
            conn = self._get_conn()
            try:
                conn.execute(
                    """
                    INSERT INTO appointments (
                        id, case_id, patient_id, doctor_id, appointment_date, start_time, end_time,
                        timezone, status, consultation_location, notes, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        aid,
                        data["case_id"],
                        data["patient_id"],
                        data["doctor_id"],
                        data["appointment_date"],
                        data["start_time"],
                        data["end_time"],
                        data.get("timezone", "Asia/Kolkata"),
                        data.get("status", "scheduled"),
                        data.get("consultation_location"),
                        data.get("notes"),
                        now,
                        now,
                    ),
                )
                conn.commit()
            except sqlite3.IntegrityError as exc:
                raise ConflictError("Selected appointment slot is already booked.") from exc
            return self.get_appointment(aid)  # type: ignore[return-value]

    def get_appointment(self, appointment_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("appointments").select("*").eq("id", appointment_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute(
                """
                SELECT a.*, p.full_name AS patient_name, p.email AS patient_email,
                       dp.full_name AS doctor_name, c.case_code
                FROM appointments a
                JOIN patients p ON p.id = a.patient_id
                JOIN doctors d ON d.id = a.doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                JOIN mri_cases c ON c.id = a.case_id
                WHERE a.id = ?
                """,
                (appointment_id,),
            ).fetchone()
            return self._row_to_dict(row)

    def list_appointments(
        self,
        doctor_id: Optional[str] = None,
        patient_id: Optional[str] = None,
        case_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if self._supabase:
            q = self._supabase.table("appointments").select(
                "*,mri_cases(case_code),patients(full_name),doctors(profiles!doctors_profile_id_fkey(full_name))"
            ).order("appointment_date").order("start_time")
            if doctor_id:
                q = q.eq("doctor_id", doctor_id)
            if patient_id:
                q = q.eq("patient_id", patient_id)
            if case_id:
                q = q.eq("case_id", case_id)
            rows = q.execute().data or []
            for row in rows:
                row["case_code"] = (row.pop("mri_cases", None) or {}).get("case_code")
                row["patient_name"] = (row.pop("patients", None) or {}).get("full_name")
                doctor = row.pop("doctors", None) or {}
                row["doctor_name"] = (doctor.get("profiles") or {}).get("full_name")
            return rows
        with self._lock:
            sql = """
                SELECT a.*, p.full_name AS patient_name, p.email AS patient_email,
                       dp.full_name AS doctor_name, c.case_code
                FROM appointments a
                JOIN patients p ON p.id = a.patient_id
                JOIN doctors d ON d.id = a.doctor_id
                JOIN profiles dp ON dp.id = d.profile_id
                JOIN mri_cases c ON c.id = a.case_id
                WHERE 1=1
            """
            params: List[Any] = []
            if doctor_id:
                sql += " AND a.doctor_id = ?"
                params.append(doctor_id)
            if patient_id:
                sql += " AND a.patient_id = ?"
                params.append(patient_id)
            if case_id:
                sql += " AND a.case_id = ?"
                params.append(case_id)
            sql += " ORDER BY a.appointment_date ASC, a.start_time ASC"
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    def update_appointment(self, appointment_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        existing = self.get_appointment(appointment_id)
        if not existing:
            raise NotFoundError(f"Appointment {appointment_id} not found.")
        slot = {**existing, **updates}
        if slot["status"] in {"scheduled", "rescheduled"}:
            self._check_slot(slot["doctor_id"], slot["appointment_date"], slot["start_time"], slot["end_time"], appointment_id)
        now = _now_iso()
        if self._supabase:
            try:
                res = self._supabase.table("appointments").update(updates).eq("id", appointment_id).execute()
                return res.data[0]
            except Exception as exc:
                raise ConflictError(f"Appointment update conflict: {exc}") from exc
        with self._lock:
            conn = self._get_conn()
            fields = []
            values: List[Any] = []
            for k in ("appointment_date", "start_time", "end_time", "status", "consultation_location", "notes"):
                if k in updates and updates[k] is not None:
                    fields.append(f"{k} = ?")
                    values.append(updates[k])
            if not fields:
                return existing
            fields.append("updated_at = ?")
            values.append(now)
            values.append(appointment_id)
            try:
                conn.execute(f"UPDATE appointments SET {', '.join(fields)} WHERE id = ?", values)
                conn.commit()
            except sqlite3.IntegrityError as exc:
                raise ConflictError("Selected appointment slot is already booked.") from exc
            return self.get_appointment(appointment_id)  # type: ignore[return-value]

    # -------------------- Notifications & Audit --------------------

    def create_notification(self, data: Dict[str, Any]) -> Dict[str, Any]:
        nid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            res = self._supabase.table("notifications").insert({"id": nid, **data}).execute()
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO notifications (
                    id, case_id, patient_id, appointment_id, channel, recipient_email,
                    subject, status, provider_message_id, retry_count, error_message, sent_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    nid,
                    data.get("case_id"),
                    data.get("patient_id"),
                    data.get("appointment_id"),
                    data.get("channel", "email"),
                    data["recipient_email"],
                    data["subject"],
                    data.get("status", "pending"),
                    data.get("provider_message_id"),
                    data.get("retry_count", 0),
                    data.get("error_message"),
                    data.get("sent_at"),
                    now,
                    now,
                ),
            )
            conn.commit()
            return self.get_notification(nid)  # type: ignore[return-value]

    def update_notification(self, notification_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        now = _now_iso()
        if self._supabase:
            res = self._supabase.table("notifications").update(updates).eq("id", notification_id).execute()
            return res.data[0]
        with self._lock:
            conn = self._get_conn()
            fields = []
            values: List[Any] = []
            for k in ("status", "provider_message_id", "retry_count", "error_message", "sent_at"):
                if k in updates:
                    fields.append(f"{k} = ?")
                    values.append(updates[k])
            fields.append("updated_at = ?")
            values.append(now)
            values.append(notification_id)
            conn.execute(f"UPDATE notifications SET {', '.join(fields)} WHERE id = ?", values)
            conn.commit()
            return self.get_notification(notification_id)  # type: ignore[return-value]

    def get_notification(self, notification_id: str) -> Optional[Dict[str, Any]]:
        if self._supabase:
            res = self._supabase.table("notifications").select("*").eq("id", notification_id).limit(1).execute()
            return res.data[0] if res.data else None
        with self._lock:
            row = self._get_conn().execute("SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()
            return self._row_to_dict(row)

    def list_notifications(
        self,
        patient_id: Optional[str] = None,
        case_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        if self._supabase:
            q = self._supabase.table("notifications").select("*").order("created_at", desc=True).limit(limit)
            if patient_id:
                q = q.eq("patient_id", patient_id)
            if case_id:
                q = q.eq("case_id", case_id)
            return q.execute().data or []
        with self._lock:
            sql = "SELECT * FROM notifications WHERE 1=1"
            params: List[Any] = []
            if patient_id:
                sql += " AND patient_id = ?"
                params.append(patient_id)
            if case_id:
                sql += " AND case_id = ?"
                params.append(case_id)
            sql += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    def log_audit(
        self,
        actor_id: Optional[str],
        actor_role: Optional[str],
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        aid = str(uuid.uuid4())
        now = _now_iso()
        if self._supabase:
            try:
                self._supabase.table("audit_logs").insert(
                    {
                        "id": aid,
                        "actor_id": actor_id,
                        "actor_role": actor_role,
                        "action": action,
                        "resource_type": resource_type,
                        "resource_id": resource_id,
                        "metadata": metadata or {},
                        "ip_address": ip_address,
                    }
                ).execute()
            except Exception:
                pass
            return
        with self._lock:
            conn = self._get_conn()
            conn.execute(
                """
                INSERT INTO audit_logs (id, actor_id, actor_role, action, resource_type, resource_id, metadata, ip_address, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (aid, actor_id, actor_role, action, resource_type, resource_id, json.dumps(metadata or {}), ip_address, now),
            )
            conn.commit()

    # -------------------- Dashboard Statistics (Real DB Queries) --------------------

    def get_technician_stats(self) -> Dict[str, int]:
        today = _today_ist()
        if self._supabase:
            patient_count = _read_pool.submit(
                self._supabase.table("patients").select("id", count="exact", head=True).is_("deleted_at", "null").execute
            )
            cases = self._supabase.table("mri_cases").select("status, created_at").execute().data or []
            return {
                "total_patients": patient_count.result().count or 0,
                "scans_uploaded_today": sum(1 for c in cases if str(c["created_at"]).startswith(today)),
                "cases_processing": sum(1 for c in cases if c["status"] in {"uploaded", "validating", "preprocessing", "inferring", "gradcam", "agent_analysis"}),
                "completed_analyses": sum(1 for c in cases if c["status"] in {"awaiting_review", "approved", "rejected"}),
                "awaiting_doctor_review": sum(1 for c in cases if c["status"] == "awaiting_review"),
                "failed_jobs": sum(1 for c in cases if c["status"] == "failed"),
            }
        with self._lock:
            conn = self._get_conn()
            total_patients = conn.execute("SELECT COUNT(*) FROM patients WHERE deleted_at IS NULL").fetchone()[0]
            scans_today = conn.execute(
                "SELECT COUNT(*) FROM mri_cases WHERE substr(created_at, 1, 10) = ?",
                (today,),
            ).fetchone()[0]
            processing = conn.execute(
                "SELECT COUNT(*) FROM mri_cases WHERE status IN ('uploaded','validating','preprocessing','inferring','gradcam','agent_analysis')"
            ).fetchone()[0]
            completed = conn.execute(
                "SELECT COUNT(*) FROM mri_cases WHERE status IN ('awaiting_review','approved','rejected')"
            ).fetchone()[0]
            awaiting = conn.execute(
                "SELECT COUNT(*) FROM mri_cases WHERE status = 'awaiting_review'"
            ).fetchone()[0]
            failed = conn.execute(
                "SELECT COUNT(*) FROM mri_cases WHERE status = 'failed'"
            ).fetchone()[0]
            return {
                "total_patients": int(total_patients),
                "scans_uploaded_today": int(scans_today),
                "cases_processing": int(processing),
                "completed_analyses": int(completed),
                "awaiting_doctor_review": int(awaiting),
                "failed_jobs": int(failed),
            }

    def get_doctor_stats(self, doctor_id: Optional[str] = None) -> Dict[str, Any]:
        today = _today_ist()
        if self._supabase:
            appointment_query = self._supabase.table("appointments").select("status,appointment_date").order("appointment_date")
            if doctor_id:
                appointment_query = appointment_query.eq("doctor_id", doctor_id)
            pending = _read_pool.submit(appointment_query.execute)
            cases = self._dashboard_cases(200, doctor_id)
            appts = pending.result().data or []
        else:
            cases = self.list_cases(doctor_id=doctor_id, limit=200)
            appts = self.list_appointments(doctor_id=doctor_id)
        return {
            "todays_cases": sum(1 for c in cases if str(c["created_at"]).startswith(today)),
            "pending_reviews": sum(1 for c in cases if c["review_status"] == "pending" and c["status"] == "awaiting_review"),
            "completed_reviews": sum(1 for c in cases if c["review_status"] in {"approved", "rejected"}),
            "flagged_cases": sum(1 for c in cases if c.get("low_confidence_flag") or (c.get("models_agree") is False)),
            "upcoming_appointments": sum(1 for a in appts if a["status"] in {"scheduled", "rescheduled"} and a["appointment_date"] >= today),
        }


    def _dashboard_cases(self, limit: int, doctor_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query = (
            self._supabase.table("mri_cases")
            .select("status,review_status,created_at,ml_predictions(ensemble_class,models_agree,low_confidence_flag)")
            .order("created_at", desc=True).limit(limit)
        )
        if doctor_id:
            query = query.eq("assigned_doctor_id", doctor_id)
        rows = query.execute().data or []
        for row in rows:
            prediction = row.pop("ml_predictions", None)
            if isinstance(prediction, list):
                prediction = prediction[0] if prediction else None
            row.update(prediction or {})
        return rows

    def _blocked_counts(self, today: str) -> Counter:
        if not self._supabase:
            with self._lock:
                rows = self._get_conn().execute(
                    "SELECT doctor_id FROM doctor_availability WHERE available_date = ? AND is_blocked = 1",
                    (today,),
                ).fetchall()
                return Counter(row["doctor_id"] for row in rows)
        counts = Counter()
        offset = 0
        while True:
            slots = (
                self._supabase.table("doctor_availability").select("doctor_id")
                .eq("available_date", today).eq("is_blocked", True)
                .order("id").range(offset, offset + 999).execute().data or []
            )
            counts.update(slot["doctor_id"] for slot in slots)
            if len(slots) < 1000:
                return counts
            offset += len(slots)

    def get_super_admin_overview(self) -> Dict[str, Any]:
        today = _today_ist()
        if self._supabase:
            table = self._supabase.table
            # Keep the same ordering and limits as the original list endpoints.
            doctor_read = _read_pool.submit(self.list_doctors)
            case_read = _read_pool.submit(self._dashboard_cases, 1000)
            blocked_read = _read_pool.submit(self._blocked_counts, today)
            patient_read = _read_pool.submit(
                table("patients").select("created_at").is_("deleted_at", "null")
                .order("created_at", desc=True).limit(1000).execute
            )
            appointment_read = _read_pool.submit(
                table("appointments").select("doctor_id,appointment_date,status").order("appointment_date").execute
            )
            notification_read = _read_pool.submit(
                table("notifications").select("status").order("created_at", desc=True).limit(1000).execute
            )
            technician_count = table("profiles").select("id", count="exact", head=True).eq("role", "technician").execute().count or 0
            doctors = doctor_read.result()
            cases = case_read.result()
            blocked = blocked_read.result()
            patients = patient_read.result().data or []
            appointments = appointment_read.result().data or []
            notifications = notification_read.result().data or []
        else:
            doctors = self.list_doctors()
            patients = self.list_patients(limit=1000)
            cases = self.list_cases(limit=1000)
            appointments = self.list_appointments()
            notifications = self.list_notifications(limit=1000)
            technician_count = len(self.list_staff(role="technician"))
            blocked = self._blocked_counts(today)

        todays_appts_by_doc: Dict[str, int] = {}
        for a in appointments:
            if a.get("appointment_date") == today and a.get("status") in {"scheduled", "rescheduled"}:
                did = a["doctor_id"]
                todays_appts_by_doc[did] = todays_appts_by_doc.get(did, 0) + 1

        doctors_status = []
        free_doctors_count = 0
        for d in doctors:
            booked_today = todays_appts_by_doc.get(d["id"], 0)
            blocked_today = blocked[d["id"]]
            is_free = booked_today < 6 and blocked_today < 4
            if is_free:
                free_doctors_count += 1
            doctors_status.append(
                {
                    **d,
                    "booked_today": booked_today,
                    "is_free_today": is_free,
                }
            )

        cases_by_status: Dict[str, int] = {}
        cases_by_class: Dict[str, int] = {}
        for c in cases:
            st = c.get("status", "unknown")
            cases_by_status[st] = cases_by_status.get(st, 0) + 1
            cls = c.get("ensemble_class")
            if cls:
                cases_by_class[cls] = cases_by_class.get(cls, 0) + 1


        return {
            "total_mri_scans": len(cases),
            "mri_scans_today": sum(1 for c in cases if str(c.get("created_at", "")).startswith(today)),
            "total_doctors": len(doctors),
            "doctors_free_today": free_doctors_count,
            "total_patients": len(patients),
            "patients_today": sum(1 for p in patients if str(p.get("created_at", "")).startswith(today)),
            "total_technicians": technician_count,
            "emails_total": len(notifications),
            "emails_sent": sum(1 for n in notifications if n.get("status") == "sent"),
            "emails_preview": sum(1 for n in notifications if n.get("status") == "preview"),
            "emails_failed": sum(1 for n in notifications if n.get("status") == "failed"),
            "cases_by_status": cases_by_status,
            "cases_by_class": cases_by_class,
            "doctors_status": doctors_status,
            "today_ist": today,
        }

    def list_staff(self, role: Optional[str] = None) -> List[Dict[str, Any]]:
        if self._supabase:
            q = self._supabase.table("profiles").select("id, email, full_name, role, phone, is_active, created_at").order("created_at", desc=True)
            if role:
                q = q.eq("role", role)
            else:
                q = q.in_("role", ["super_admin", "technician", "doctor"])
            return q.execute().data or []
        with self._lock:
            sql = "SELECT id, email, full_name, role, phone, is_active, created_at FROM profiles WHERE 1=1"
            params: List[Any] = []
            if role:
                sql += " AND role = ?"
                params.append(role)
            else:
                sql += " AND role IN ('super_admin', 'technician', 'doctor')"
            sql += " ORDER BY created_at DESC"
            rows = self._get_conn().execute(sql, params).fetchall()
            return [self._row_to_dict(r) for r in rows if r]  # type: ignore[misc]

    def list_audit_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        if self._supabase:
            return (
                self._supabase.table("audit_logs")
                .select("*")
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
                .data
                or []
            )
        with self._lock:
            rows = self._get_conn().execute(
                "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_dict(r, json_fields=("metadata",)) for r in rows if r]  # type: ignore[misc]


_db_instance: Optional[DatabaseService] = None
_db_lock = threading.Lock()


def get_db_service() -> DatabaseService:
    global _db_instance
    with _db_lock:
        if _db_instance is None:
            _db_instance = DatabaseService()
    return _db_instance


def reset_db_service() -> None:
    global _db_instance
    _db_instance = None
