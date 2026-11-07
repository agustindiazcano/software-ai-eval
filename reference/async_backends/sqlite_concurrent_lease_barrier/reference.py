from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class ConcurrentSqliteLeaseBarrier:
    """
    Production-grade multi-process SQLite lease barrier.
    Uses autocommit mode (`isolation_level=None`) with explicit `BEGIN IMMEDIATE`
    transactions and WAL journaling to prevent lock-upgrade deadlocks and TOCTOU races.
    """

    def __init__(self, db_path: str | Path, busy_timeout_ms: int = 5000) -> None:
        if busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms must be non-negative")
        self._db_path = Path(db_path)
        self._busy_timeout_ms = int(busy_timeout_ms)

    def _connect(self) -> sqlite3.Connection:
        timeout_sec = max(self._busy_timeout_ms / 1000.0, 0.001)
        conn = sqlite3.connect(
            str(self._db_path),
            timeout=timeout_sec,
            isolation_level=None,  # Autocommit mode; we manage BEGIN IMMEDIATE explicitly
            check_same_thread=False,
        )
        conn.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms};")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    @contextmanager
    def _immediate_tx(self) -> Iterator[sqlite3.Connection]:
        """
        Acquires a RESERVED write lock immediately upon starting the transaction,
        preventing SHARED -> RESERVED lock-upgrade deadlocks across processes.
        Includes retry backoff for initial connection/schema contention spikes.
        """
        conn = self._connect()
        try:
            deadline = time.monotonic() + (self._busy_timeout_ms / 1000.0)
            while True:
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" in str(exc).lower() and time.monotonic() < deadline:
                        time.sleep(0.002)
                        continue
                    raise
            try:
                yield conn
                conn.execute("COMMIT;")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise
        finally:
            conn.close()

    def initialize_schema(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            deadline = time.monotonic() + (self._busy_timeout_ms / 1000.0)
            while True:
                try:
                    conn.execute("PRAGMA journal_mode = WAL;")
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS leases (
                            resource_id TEXT PRIMARY KEY NOT NULL,
                            holder_id   TEXT NOT NULL,
                            acquired_at REAL NOT NULL,
                            expires_at  REAL NOT NULL
                        ) WITHOUT ROWID;
                        """
                    )
                    conn.execute("COMMIT;")
                    break
                except sqlite3.OperationalError as exc:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK;")
                    if "locked" in str(exc).lower() and time.monotonic() < deadline:
                        time.sleep(0.005)
                        continue
                    raise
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
        with self._immediate_tx() as conn:
            now = time.monotonic()
            expires_at = now + float(ttl_seconds)
            cursor = conn.execute(
                """
                INSERT INTO leases (resource_id, holder_id, acquired_at, expires_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(resource_id) DO UPDATE SET
                    holder_id   = excluded.holder_id,
                    acquired_at = CASE
                        WHEN leases.holder_id = excluded.holder_id AND leases.expires_at > ?
                        THEN leases.acquired_at
                        ELSE excluded.acquired_at
                    END,
                    expires_at  = excluded.expires_at
                WHERE leases.expires_at <= ?
                   OR leases.holder_id = excluded.holder_id;
                """,
                (resource_id, holder_id, now, expires_at, now, now),
            )
            return cursor.rowcount == 1

    def renew(self, resource_id: str, holder_id: str, ttl_seconds: float) -> bool:
        self._validate_inputs(resource_id, holder_id, ttl_seconds)
        with self._immediate_tx() as conn:
            now = time.monotonic()
            expires_at = now + float(ttl_seconds)
            cursor = conn.execute(
                """
                UPDATE leases
                   SET expires_at = ?
                 WHERE resource_id = ?
                   AND holder_id = ?
                   AND expires_at > ?;
                """,
                (expires_at, resource_id, holder_id, now),
            )
            return cursor.rowcount == 1

    def release(self, resource_id: str, holder_id: str) -> bool:
        self._validate_inputs(resource_id, holder_id)
        with self._immediate_tx() as conn:
            now = time.monotonic()
            cursor = conn.execute(
                """
                DELETE FROM leases
                 WHERE resource_id = ?
                   AND holder_id = ?
                   AND expires_at > ?;
                """,
                (resource_id, holder_id, now),
            )
            return cursor.rowcount == 1
