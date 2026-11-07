from __future__ import annotations

import sqlite3
import time
from pathlib import Path


class ConcurrentSqliteLeaseBarrier:
    """
    Alternative 1: Explicit procedural SELECT + INSERT/UPDATE inside a
    BEGIN IMMEDIATE transaction boundary. Because BEGIN IMMEDIATE acquires the
    RESERVED write lock upfront, the subsequent SELECT and write are serialized
    across all OS processes without TOCTOU races or lock-upgrade deadlocks.
    """

    def __init__(self, db_path: str | Path, busy_timeout_ms: int = 5000) -> None:
        if busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms must be non-negative")
        self.db_path = Path(db_path)
        self.busy_timeout_ms = int(busy_timeout_ms)

    def _open_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=max(self.busy_timeout_ms / 1000.0, 0.1),
            isolation_level=None,
        )
        conn.execute(f"PRAGMA busy_timeout = {self.busy_timeout_ms};")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def initialize_schema(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._open_conn()
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leases (
                    resource_id TEXT PRIMARY KEY,
                    holder_id   TEXT NOT NULL,
                    expires_at  REAL NOT NULL
                );
                """
            )
            conn.execute("COMMIT;")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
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

        conn = self._open_conn()
        cur = conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            now = time.monotonic()
            new_exp = now + float(ttl_seconds)

            cur.execute(
                "SELECT holder_id, expires_at FROM leases WHERE resource_id = ?;",
                (resource_id,),
            )
            row = cur.fetchone()

            if row is None:
                cur.execute(
                    "INSERT INTO leases (resource_id, holder_id, expires_at) VALUES (?, ?, ?);",
                    (resource_id, holder_id, new_exp),
                )
                acquired = True
            else:
                curr_holder, curr_exp = row
                if curr_exp <= now or curr_holder == holder_id:
                    cur.execute(
                        "UPDATE leases SET holder_id = ?, expires_at = ? WHERE resource_id = ?;",
                        (holder_id, new_exp, resource_id),
                    )
                    acquired = True
                else:
                    acquired = False

            cur.execute("COMMIT;")
            return acquired
        except BaseException:
            if conn.in_transaction:
                cur.execute("ROLLBACK;")
            raise
        finally:
            cur.close()
            conn.close()

    def renew(self, resource_id: str, holder_id: str, ttl_seconds: float) -> bool:
        self._validate_inputs(resource_id, holder_id, ttl_seconds)

        conn = self._open_conn()
        cur = conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            now = time.monotonic()
            cur.execute(
                "SELECT holder_id, expires_at FROM leases WHERE resource_id = ?;",
                (resource_id,),
            )
            row = cur.fetchone()
            if row is not None and row[0] == holder_id and row[1] > now:
                cur.execute(
                    "UPDATE leases SET expires_at = ? WHERE resource_id = ?;",
                    (now + float(ttl_seconds), resource_id),
                )
                cur.execute("COMMIT;")
                return True
            cur.execute("COMMIT;")
            return False
        except BaseException:
            if conn.in_transaction:
                cur.execute("ROLLBACK;")
            raise
        finally:
            cur.close()
            conn.close()

    def release(self, resource_id: str, holder_id: str) -> bool:
        self._validate_inputs(resource_id, holder_id)

        conn = self._open_conn()
        cur = conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            now = time.monotonic()
            cur.execute(
                "SELECT holder_id, expires_at FROM leases WHERE resource_id = ?;",
                (resource_id,),
            )
            row = cur.fetchone()
            if row is not None and row[0] == holder_id and row[1] > now:
                cur.execute("DELETE FROM leases WHERE resource_id = ?;", (resource_id,))
                cur.execute("COMMIT;")
                return True
            cur.execute("COMMIT;")
            return False
        except BaseException:
            if conn.in_transaction:
                cur.execute("ROLLBACK;")
            raise
        finally:
            cur.close()
            conn.close()
