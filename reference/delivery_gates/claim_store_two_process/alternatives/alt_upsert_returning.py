from __future__ import annotations

import random
import sqlite3
import time
from typing import Any
import uuid


class ClaimStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._initialize_schema()

    def _open_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    def _initialize_schema(self) -> None:
        for attempt in range(40):
            conn = self._open_conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS claims (
                        key TEXT PRIMARY KEY,
                        owner TEXT NOT NULL,
                        token TEXT NOT NULL,
                        expires_at REAL NOT NULL
                    ) STRICT
                    """
                )
                conn.execute("COMMIT")
                return
            except sqlite3.OperationalError:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.OperationalError:
                    pass
                if attempt == 39:
                    raise
                time.sleep(0.01 + random.uniform(0.0, 0.01))
            finally:
                conn.close()

    def acquire_claim(
        self,
        key: str,
        owner: str,
        ttl_s: float,
        current_time: float,
    ) -> tuple[bool, str | None]:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be positive")

        candidate_token = uuid.uuid4().hex
        new_expiry = float(current_time) + float(ttl_s)
        now = float(current_time)

        for attempt in range(50):
            conn = self._open_conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    INSERT INTO claims (key, owner, token, expires_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET
                        owner = excluded.owner,
                        token = excluded.token,
                        expires_at = excluded.expires_at
                    WHERE claims.expires_at <= ?
                    RETURNING token
                    """,
                    (key, owner, candidate_token, new_expiry, now),
                )
                row = cur.fetchone()
                conn.execute("COMMIT")
                if row is not None and row[0] == candidate_token:
                    return True, str(row[0])
                return False, None
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.OperationalError:
                    pass
                if attempt < 49 and ("locked" in str(exc).lower() or "busy" in str(exc).lower()):
                    time.sleep(0.004 * (attempt + 1) + random.uniform(0.0, 0.005))
                    continue
                raise
            finally:
                conn.close()
        return False, None

    def renew_claim(
        self,
        key: str,
        token: str,
        ttl_s: float,
        current_time: float,
    ) -> bool:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be positive")

        new_expiry = float(current_time) + float(ttl_s)
        now = float(current_time)

        for attempt in range(50):
            conn = self._open_conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    UPDATE claims
                    SET expires_at = ?
                    WHERE key = ? AND token = ? AND expires_at > ?
                    RETURNING key
                    """,
                    (new_expiry, key, token, now),
                )
                row = cur.fetchone()
                conn.execute("COMMIT")
                return row is not None
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.OperationalError:
                    pass
                if attempt < 49 and ("locked" in str(exc).lower() or "busy" in str(exc).lower()):
                    time.sleep(0.004 * (attempt + 1))
                    continue
                raise
            finally:
                conn.close()
        return False

    def release_claim(self, key: str, token: str) -> bool:
        for attempt in range(50):
            conn = self._open_conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    DELETE FROM claims
                    WHERE key = ? AND token = ?
                    RETURNING key
                    """,
                    (key, token),
                )
                row = cur.fetchone()
                conn.execute("COMMIT")
                return row is not None
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.OperationalError:
                    pass
                if attempt < 49 and ("locked" in str(exc).lower() or "busy" in str(exc).lower()):
                    time.sleep(0.004 * (attempt + 1))
                    continue
                raise
            finally:
                conn.close()
        return False

    def get_claim(self, key: str, current_time: float) -> dict[str, Any] | None:
        conn = self._open_conn()
        try:
            cur = conn.execute(
                """
                SELECT key, owner, expires_at, token
                FROM claims
                WHERE key = ? AND expires_at > ?
                """,
                (key, float(current_time)),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return {
                "key": str(row[0]),
                "owner": str(row[1]),
                "expires_at": float(row[2]),
                "token": str(row[3]),
            }
        finally:
            conn.close()
