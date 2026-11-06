from dataclasses import dataclass
from pathlib import Path
import sqlite3
import time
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
    Alternative 1: Enforces Kleppmann's fencing token invariant directly inside SQLite
    via BEFORE INSERT and BEFORE UPDATE triggers on the storage table.
    """

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    def initialize_schema(self) -> None:
        conn = self._get_conn()
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leases (
                    partition_id TEXT PRIMARY KEY,
                    holder_id TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL,
                    expires_at REAL NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS kv_store (
                    partition_id TEXT NOT NULL,
                    record_key TEXT NOT NULL,
                    record_value BLOB NOT NULL,
                    writer_token INTEGER NOT NULL,
                    PRIMARY KEY (partition_id, record_key)
                );
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS enforce_fencing_insert
                BEFORE INSERT ON kv_store
                BEGIN
                    SELECT CASE
                        WHEN (
                            SELECT fencing_token FROM leases
                            WHERE partition_id = NEW.partition_id
                        ) IS NULL THEN RAISE(ABORT, 'STALE_FENCING_TOKEN: Partition not leased')
                        WHEN NEW.writer_token != (
                            SELECT fencing_token FROM leases
                            WHERE partition_id = NEW.partition_id
                        ) THEN RAISE(ABORT, 'STALE_FENCING_TOKEN: Token mismatch')
                        WHEN NEW.writer_token < 1 THEN RAISE(ABORT, 'STALE_FENCING_TOKEN: Invalid token')
                    END;
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS enforce_fencing_update
                BEFORE UPDATE ON kv_store
                BEGIN
                    SELECT CASE
                        WHEN NEW.writer_token != (
                            SELECT fencing_token FROM leases
                            WHERE partition_id = NEW.partition_id
                        ) THEN RAISE(ABORT, 'STALE_FENCING_TOKEN: Token mismatch on update')
                        WHEN NEW.writer_token < OLD.writer_token THEN
                            RAISE(ABORT, 'STALE_FENCING_TOKEN: Token regression')
                    END;
                END;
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
            raise ValueError("ttl_seconds must be > 0")

        expires_at = float(current_time) + float(ttl_seconds)
        conn = self._get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                INSERT INTO leases (partition_id, holder_id, fencing_token, expires_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(partition_id) DO UPDATE SET
                    fencing_token = CASE
                        WHEN leases.expires_at <= ? THEN leases.fencing_token + 1
                        ELSE leases.fencing_token
                    END,
                    holder_id = CASE
                        WHEN leases.expires_at <= ? THEN excluded.holder_id
                        ELSE leases.holder_id
                    END,
                    expires_at = CASE
                        WHEN leases.expires_at <= ? OR leases.holder_id = excluded.holder_id
                        THEN excluded.expires_at
                        ELSE leases.expires_at
                    END;
                """,
                (partition_id, holder_id, expires_at, current_time, current_time, current_time),
            )
            row = conn.execute(
                "SELECT holder_id, fencing_token, expires_at FROM leases WHERE partition_id = ?;",
                (partition_id,),
            ).fetchone()
            conn.execute("COMMIT;")

            if row is None or row[0] != holder_id:
                return None
            return FencedLease(
                partition_id=partition_id,
                holder_id=str(row[0]),
                fencing_token=int(row[1]),
                expires_at=float(row[2]),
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
            raise ValueError("ttl_seconds must be > 0")

        conn = self._get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                UPDATE leases
                SET expires_at = ?
                WHERE partition_id = ? AND fencing_token = ? AND expires_at > ?;
                """,
                (current_time + ttl_seconds, partition_id, fencing_token, current_time),
            )
            updated = cur.rowcount == 1
            conn.execute("COMMIT;")
            return updated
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
            raise StaleFencingTokenError("Token must be >= 1")

        conn = self._get_conn()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            conn.execute(
                """
                INSERT INTO kv_store (partition_id, record_key, record_value, writer_token)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(partition_id, record_key) DO UPDATE SET
                    record_value = excluded.record_value,
                    writer_token = excluded.writer_token;
                """,
                (partition_id, record_key, bytes(record_value), fencing_token),
            )
            conn.execute("COMMIT;")
            return True
        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            if "STALE_FENCING_TOKEN" in str(exc):
                raise StaleFencingTokenError(str(exc)) from exc
            raise
        except BaseException:
            try:
                conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def read_partition_state(self, partition_id: str) -> dict[str, bytes]:
        conn = self._get_conn()
        try:
            rows = conn.execute(
                "SELECT record_key, record_value FROM kv_store WHERE partition_id = ?;",
                (partition_id,),
            ).fetchall()
            return {str(k): bytes(v) for k, v in rows}
        finally:
            conn.close()
