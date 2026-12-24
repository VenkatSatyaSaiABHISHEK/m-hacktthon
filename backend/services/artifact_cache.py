"""Disposable encrypted copies of private storage objects on the API host."""
import hashlib
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class ArtifactCache:
    def __init__(self, root: Path, project: str, key: str, limit: int = 256 * 1024**2):
        self.path = root / "artifacts.sqlite3"
        self.cipher = AESGCM(bytes.fromhex(key))
        self.project = project
        self.limit = limit
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS artifacts (id BLOB PRIMARY KEY, revision TEXT, saved INTEGER, data BLOB)")
            conn.execute("CREATE INDEX IF NOT EXISTS artifacts_age ON artifacts(saved)")

    def _id(self, path: str) -> bytes:
        return hashlib.sha256(f"{self.project}/{path}".encode()).digest()

    def read(self, path: str, revision: str) -> bytes | None:
        ident = self._id(path)
        try:
            with closing(sqlite3.connect(self.path, timeout=0.1)) as conn:
                row = conn.execute("SELECT data FROM artifacts WHERE id=? AND revision=? AND saved>?",
                                   (ident, revision, time.time() - 86400)).fetchone()
            if row:
                data = row[0]
                return self.cipher.decrypt(data[:12], data[12:], ident + revision.encode())
        except (sqlite3.Error, InvalidTag, ValueError):
            pass
        return None

    def write(self, path: str, revision: str, payload: bytes | None) -> None:
        ident = self._id(path)
        now = int(time.time())
        try:
            with closing(sqlite3.connect(self.path, timeout=0.25)) as conn, conn:
                conn.execute("DELETE FROM artifacts WHERE id=? OR saved<=?", (ident, now - 86400))
                if payload is None or len(payload) + 28 > self.limit:
                    return
                nonce = os.urandom(12)
                data = nonce + self.cipher.encrypt(nonce, payload, ident + revision.encode())
                conn.execute("INSERT INTO artifacts VALUES(?,?,?,?)", (ident, revision, now, data))
                conn.execute("""DELETE FROM artifacts WHERE rowid IN (
                    SELECT rid FROM (SELECT rowid rid, sum(length(data)) OVER
                    (ORDER BY saved DESC, rowid DESC) total FROM artifacts) WHERE total>?)""", (self.limit,))
        except sqlite3.Error:
            # A busy or full cache must not turn a successful cloud upload into a failure.
            pass
