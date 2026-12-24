"""Private storage service (Supabase Private Storage + local private fallback)."""

from __future__ import annotations

from pathlib import Path
import logging
import sqlite3
import threading
import time
from typing import Optional

from backend.config import get_settings
from backend.services.artifact_cache import ArtifactCache


class StorageError(RuntimeError):
    """Raised when private storage read/write fails."""


class PrivateStorageService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.bucket = "mri-private"
        self.local_root = Path(self.settings.local_storage_dir) / "private"
        self.local_root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._supabase = None
        self.cache = None
        if self.settings.is_supabase_configured:
            from supabase import create_client

            self._supabase = create_client(
                self.settings.supabase_url,
                self.settings.supabase_service_role_key,
            )
            key = self.settings.artifact_cache_key.get_secret_value()
            if key:
                try:
                    self.cache = ArtifactCache(self.local_root, self.settings.supabase_url, key)
                except (ValueError, sqlite3.Error, OSError):
                    logging.warning("Local artifact cache unavailable. Using private storage.")

    def _safe_local_path(self, storage_path: str) -> Path:
        root = self.local_root.resolve()
        target = (root / storage_path).resolve()
        if not target.is_relative_to(root) or target == root:
            raise StorageError("Invalid storage path traversal attempt.")
        return target

    def upload_bytes(self, storage_path: str, data: bytes, content_type: str, revision: str = "") -> str:
        if self._supabase is not None:
            last_exc: Optional[Exception] = None
            with self._lock:
                for attempt in range(4):
                    try:
                        self._supabase.storage.from_(self.bucket).upload(
                            path=storage_path,
                            file=data,
                            file_options={"content-type": content_type, "upsert": "true"},
                        )
                        if self.cache:
                            self.cache.write(storage_path, revision, data)
                        return storage_path
                    except Exception as exc:
                        last_exc = exc
                        if "10035" in str(exc) or isinstance(exc, OSError):
                            time.sleep(0.15 * (attempt + 1))
                            continue
                        break
            raise StorageError(f"Supabase storage upload failed: {last_exc}") from last_exc

        # Sibling Grad-CAM writes can race directory resolution on Windows.
        with self._lock:
            local_path = self._safe_local_path(storage_path)
            local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)
        return storage_path

    def download_bytes(self, storage_path: str, revision: str = "") -> bytes:
        if self._supabase is not None:
            if self.cache:
                cached = self.cache.read(storage_path, revision)
                if cached is not None:
                    return cached
            last_exc: Optional[Exception] = None
            with self._lock:
                for attempt in range(4):
                    try:
                        data = self._supabase.storage.from_(self.bucket).download(storage_path)
                        if self.cache:
                            self.cache.write(storage_path, revision, data)
                        return data
                    except Exception as exc:
                        last_exc = exc
                        if "10035" in str(exc) or isinstance(exc, OSError):
                            time.sleep(0.15 * (attempt + 1))
                            continue
                        break
            raise StorageError(f"Supabase storage download failed: {last_exc}") from last_exc

        local_path = self._safe_local_path(storage_path)
        if not local_path.is_file():
            raise StorageError(f"File not found in private storage: {storage_path}")
        return local_path.read_bytes()

    def delete_object(self, storage_path: str) -> None:
        if self.cache:
            self.cache.write(storage_path, "", None)
        if self._supabase is not None:
            try:
                self._supabase.storage.from_(self.bucket).remove([storage_path])
            except Exception:
                pass
            return

        local_path = self._safe_local_path(storage_path)
        if local_path.is_file():
            local_path.unlink()


_storage_instance: Optional[PrivateStorageService] = None


def get_storage_service() -> PrivateStorageService:
    global _storage_instance
    if _storage_instance is None:
        _storage_instance = PrivateStorageService()
    return _storage_instance
