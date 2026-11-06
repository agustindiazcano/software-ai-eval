from dataclasses import dataclass
from pathlib import Path
import sqlite3
from typing import Optional


@dataclass(frozen=True)
class FencedLease:
    partition_id: str
    holder_id: str
    fencing_token: int
    expires_at: float


class StaleFencingTokenError(Exception):
    """Raised when a commit presents a stale fencing token."""


class PartitionGatekeeper:
    """
    Alternative 2: Uses single-statement SQL `INSERT INTO ... SELECT ... WHERE`
    and `UPDATE ... RETURNING` statements to verify fencing tokens atomically
    inside SQLite's query planner without multi-step read-then-write queries.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _open(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def initialize_schema(self) -> None:
        conn = self._open()
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS partition_meta (
                    partition_id TEXT PRIMARY KEY,
                    holder_id TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL,
                    expires_at REAL NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS partition_data (
                    partition_id TEXT NOT NULL,
                    record_key TEXT NOT NULL,
                    record_value BLOB NOT NULL,
                    fencing_token INTEGER NOT NULL,
                    PRIMARY KEY (partition_id, record_key)
                );
                """
            )
            conn.execute("COMMIT;")
        except BaseException:
            conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def acquire_lease(
        self,
        partition_id: str,
        holder_id: str,
        ttl_seconds: float,
        current_time: float,
    ) -> Optional[FencedLease]:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")

        new_exp = float(current_time) + float(ttl_seconds)
        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            rows = conn.execute(
                """
                INSERT INTO partition_meta (partition_id, holder_id, fencing_token, expires_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(partition_id) DO UPDATE SET
                    fencing_token = CASE
                        WHEN partition_meta.expires_at <= ? THEN partition_meta.fencing_token + 1
                        ELSE partition_meta.fencing_token
                    END,
                    holder_id = CASE
                        WHEN partition_meta.expires_at <= ? THEN excluded.holder_id
                        ELSE partition_meta.holder_id
                    END,
                    expires_at = excluded.expires_at
                WHERE partition_meta.expires_at <= ?
                   OR partition_meta.holder_id = excluded.holder_id
                RETURNING partition_id, holder_id, fencing_token, expires_at;
                """,
                (partition_id, holder_id, new_exp, current_time, current_time, current_time),
            ).fetchall()
            conn.execute("COMMIT;")

            if not rows:
                return None

            pid, hid, token, exp = rows[0]
            return FencedLease(
                partition_id=str(pid),
                holder_id=str(hid),
                fencing_token=int(token),
                expires_at=float(exp),
            )
        except BaseException:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def heartbeat(
        self,
        partition_id: str,
        fencing_token: int,
        ttl_seconds: float,
        current_time: float,
    ) -> bool:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")

        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                UPDATE partition_meta
                SET expires_at = ?
                WHERE partition_id = ?
                  AND fencing_token = ?
                  AND expires_at > ?;
                """,
                (current_time + ttl_seconds, partition_id, fencing_token, current_time),
            )
            ok = cur.rowcount == 1
            conn.execute("COMMIT;")
            return ok
        except BaseException:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def commit_mutation(
        self,
        partition_id: str,
        fencing_token: int,
        record_key: str,
        record_value: bytes,
    ) -> bool:
        if fencing_token < 1:
            raise StaleFencingTokenError("Fencing token must be >= 1")

        conn = self._open()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                INSERT INTO partition_data (partition_id, record_key, record_value, fencing_token)
                SELECT partition_id, ?, ?, fencing_token
                FROM partition_meta
                WHERE partition_id = ? AND fencing_token = ?
                ON CONFLICT(partition_id, record_key) DO UPDATE SET
                    record_value = excluded.record_value,
                    fencing_token = excluded.fencing_token
                WHERE excluded.fencing_token >= partition_data.fencing_token;
                """,
                (record_key, bytes(record_value), partition_id, fencing_token),
            )
            if cur.rowcount == 0:
                conn.execute("ROLLBACK;")
                raise StaleFencingTokenError(
                    f"Rejected write for partition={partition_id!r} with token={fencing_token}"
                )
            conn.execute("COMMIT;")
            return True
        except BaseException:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def read_partition_state(self, partition_id: str) -> dict[str, bytes]:
        conn = self._open()
        try:
            rows = conn.execute(
                "SELECT record_key, record_value FROM partition_data WHERE partition_id = ?;",
                (partition_id,),
            ).fetchall()
            return {str(k): bytes(v) for k, v in rows}
        finally:
            conn.close()
