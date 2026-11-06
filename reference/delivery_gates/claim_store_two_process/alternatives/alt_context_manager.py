from __future__ import annotations

from contextlib import contextmanager
from functools import wraps
import random
import sqlite3
import time
from typing import Any, Callable, Iterator, ParamSpec, TypeVar
import uuid

P = ParamSpec("P")
R = TypeVar("R")


def retry_on_sqlite_busy(max_retries: int = 60) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except sqlite3.OperationalError as err:
                    text = str(err).lower()
                    if ("locked" in text or "busy" in text) and attempt < max_retries - 1:
                        sleep_s = min(0.05, 0.002 * (1.25 ** attempt)) + random.uniform(0.0, 0.008)
                        time.sleep(sleep_s)
                        continue
                    raise
            raise sqlite3.OperationalError("Max SQLite busy retries exceeded")

        return wrapper

    return decorator


class ClaimStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._bootstrap()

    @contextmanager
    def _immediate_tx(self) -> Iterator[sqlite3.Cursor]:
        conn = sqlite3.connect(self.db_path, timeout=20.0, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA busy_timeout = 5000")
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.cursor()
            try:
                yield cur
                conn.execute("COMMIT")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    @retry_on_sqlite_busy()
    def _bootstrap(self) -> None:
        with self._immediate_tx() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS claims (
                    key TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    token TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_claims_key_exp ON claims(key, expires_at)"
            )

    @retry_on_sqlite_busy()
    def acquire_claim(
        self,
        key: str,
        owner: str,
        ttl_s: float,
        current_time: float,
    ) -> tuple[bool, str | None]:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be > 0")

        token = uuid.uuid4().hex
        expires_at = float(current_time) + float(ttl_s)
        now = float(current_time)

        with self._immediate_tx() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO claims (key, owner, token, expires_at) VALUES (?, ?, ?, ?)",
                (key, owner, token, expires_at),
            )
            if cur.rowcount == 1:
                return True, token

            cur.execute(
                """
                UPDATE claims
                SET owner = ?, token = ?, expires_at = ?
                WHERE key = ? AND expires_at <= ?
                """,
                (owner, token, expires_at, key, now),
            )
            if cur.rowcount == 1:
                return True, token

            return False, None

    @retry_on_sqlite_busy()
    def renew_claim(
        self,
        key: str,
        token: str,
        ttl_s: float,
        current_time: float,
    ) -> bool:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be > 0")

        expires_at = float(current_time) + float(ttl_s)
        now = float(current_time)

        with self._immediate_tx() as cur:
            cur.execute(
                """
                UPDATE claims
                SET expires_at = ?
                WHERE key = ? AND token = ? AND expires_at > ?
                """,
                (expires_at, key, token, now),
            )
            return cur.rowcount == 1

    @retry_on_sqlite_busy()
    def release_claim(self, key: str, token: str) -> bool:
        with self._immediate_tx() as cur:
            cur.execute(
                "DELETE FROM claims WHERE key = ? AND token = ?",
                (key, token),
            )
            return cur.rowcount == 1

    @retry_on_sqlite_busy()
    def get_claim(self, key: str, current_time: float) -> dict[str, Any] | None:
        now = float(current_time)
        with self._immediate_tx() as cur:
            cur.execute(
                """
                SELECT key, owner, expires_at, token
                FROM claims
                WHERE key = ? AND expires_at > ?
                """,
                (key, now),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "key": row[0],
                "owner": row[1],
                "expires_at": float(row[2]),
                "token": row[3],
            }
