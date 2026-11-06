from __future__ import annotations

import sqlite3
import time
from pathlib import Path


class ConcurrentSqliteLeaseBarrier:
    """
    Alternative 2: Pure single-statement atomic DML with `RETURNING` in autocommit mode.
    Because each operation is a single write statement in `isolation_level=None`,
    SQLite immediately acquires the write lock for that statement, executes it atomically,
    and commits without ever holding a SHARED read lock first.
    """

    def __init__(self, db_path: str | Path, busy_timeout_ms: int = 5000) -> None:
        if busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms must be non-negative")
        self.db_path = Path(db_path)
        self.busy_timeout_ms = int(busy_timeout_ms)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=max(self.busy_timeout_ms / 1000.0, 0.1),
            isolation_level=None,  # Every single SQL statement is its own atomic transaction
        )
        conn.execute(f"PRAGMA busy_timeout = {self.busy_timeout_ms};")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def initialize_schema(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._conn()
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leases (
                    resource_id TEXT PRIMARY KEY,
                    holder_id   TEXT NOT NULL,
                    expires_at  REAL NOT NULL
                );
                """
            )
        finally:
            conn.close()

    @staticmethod
    def _validate_inputs(
        resource_id: str, holder_id: str, ttl_seconds: float | None = None
    ) -> None:
        if not isinstance(resource_id, str) or not resource_id.strip():
            raise ValueError("resource_id must be a non-empty string")
        if not isinstance(holder_id, str) or not holder_id.strip():
            raise ValueError("holder_id must be a non-empty string")
        if ttl_seconds is not None and (ttl_seconds <= 0 or ttl_seconds != ttl_seconds):
            raise ValueError("ttl_seconds must be a positive number")

    def try_acquire(self, resource_id: str, holder_id: str, ttl_seconds: float) -> bool:
        self._validate_inputs(resource_id, holder_id, ttl_seconds)
        conn = self._conn()
        try:
            now = time.monotonic()
            rows = conn.execute(
                """
                INSERT INTO leases (resource_id, holder_id, expires_at)
                VALUES (?, ?, ?)
                ON CONFLICT(resource_id) DO UPDATE SET
                    holder_id  = excluded.holder_id,
                    expires_at = excluded.expires_at
                WHERE leases.expires_at <= ?
                   OR leases.holder_id = excluded.holder_id
                RETURNING resource_id;
                """,
                (resource_id, holder_id, now + float(ttl_seconds), now),
            ).fetchall()
            return len(rows) == 1
        finally:
            conn.close()

    def renew(self, resource_id: str, holder_id: str, ttl_seconds: float) -> bool:
        self._validate_inputs(resource_id, holder_id, ttl_seconds)
        conn = self._conn()
        try:
            now = time.monotonic()
            rows = conn.execute(
                """
                UPDATE leases
                   SET expires_at = ?
                 WHERE resource_id = ?
                   AND holder_id = ?
                   AND expires_at > ?
                RETURNING resource_id;
                """,
                (now + float(ttl_seconds), resource_id, holder_id, now),
            ).fetchall()
            return len(rows) == 1
        finally:
            conn.close()

    def release(self, resource_id: str, holder_id: str) -> bool:
        self._validate_inputs(resource_id, holder_id)
        conn = self._conn()
        try:
            now = time.monotonic()
            rows = conn.execute(
                """
                DELETE FROM leases
                 WHERE resource_id = ?
                   AND holder_id = ?
                   AND expires_at > ?
                RETURNING resource_id;
                """,
                (resource_id, holder_id, now),
            ).fetchall()
            return len(rows) == 1
        finally:
            conn.close()
