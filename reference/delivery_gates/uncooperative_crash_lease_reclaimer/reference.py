from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import time
from typing import Iterator, Optional


@dataclass(frozen=True)
class FencedLease:
    partition_id: str
    holder_id: str
    fencing_token: int
    expires_at: float


class StaleFencingTokenError(Exception):
    """Raised when a commit presents a stale or invalid fencing token."""


class PartitionGatekeeper:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    @contextmanager
    def _connect(self, immediate: bool = True) -> Iterator[sqlite3.Connection]:
        """
        Provide a multi-process safe SQLite connection with WAL mode and busy timeout.
        Uses manual transaction management (`isolation_level=None`) to issue explicit
        `BEGIN IMMEDIATE` statements, preventing SQLITE_BUSY deadlocks under contention.
        """
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            isolation_level=None,
            check_same_thread=False,
        )
        try:
            conn.execute("PRAGMA busy_timeout = 30000;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA foreign_keys = ON;")

            # Retry loop for acquiring the immediate write lock under heavy multiprocess load
            if immediate:
                deadline = time.monotonic() + 30.0
                while True:
                    try:
                        conn.execute("BEGIN IMMEDIATE;")
                        break
                    except sqlite3.OperationalError as exc:
                        if "locked" in str(exc).lower() and time.monotonic() < deadline:
                            time.sleep(0.005)
                            continue
                        raise
            else:
                conn.execute("BEGIN DEFERRED;")

            try:
                yield conn
                conn.execute("COMMIT;")
            except BaseException:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                raise
        finally:
            conn.close()

    def initialize_schema(self) -> None:
        with sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None) as conn:
            conn.execute("PRAGMA busy_timeout = 30000;")
            conn.execute("PRAGMA journal_mode = WAL;")

        with self._connect(immediate=True) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS partition_leases (
                    partition_id TEXT PRIMARY KEY,
                    holder_id TEXT NOT NULL,
                    fencing_token INTEGER NOT NULL CHECK (fencing_token >= 1),
                    expires_at REAL NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS partition_records (
                    partition_id TEXT NOT NULL,
                    record_key TEXT NOT NULL,
                    record_value BLOB NOT NULL,
                    commit_token INTEGER NOT NULL,
                    PRIMARY KEY (partition_id, record_key),
                    FOREIGN KEY (partition_id) REFERENCES partition_leases(partition_id)
                );
                """
            )

    def acquire_lease(
        self,
        partition_id: str,
        holder_id: str,
        ttl_seconds: float,
        current_time: float,
    ) -> Optional[FencedLease]:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be strictly positive")

        new_expires_at = float(current_time) + float(ttl_seconds)

        with self._connect(immediate=True) as conn:
            row = conn.execute(
                """
                SELECT holder_id, fencing_token, expires_at
                FROM partition_leases
                WHERE partition_id = ?;
                """,
                (partition_id,),
            ).fetchone()

            if row is None:
                fencing_token = 1
                conn.execute(
                    """
                    INSERT INTO partition_leases (partition_id, holder_id, fencing_token, expires_at)
                    VALUES (?, ?, ?, ?);
                    """,
                    (partition_id, holder_id, fencing_token, new_expires_at),
                )
                return FencedLease(
                    partition_id=partition_id,
                    holder_id=holder_id,
                    fencing_token=fencing_token,
                    expires_at=new_expires_at,
                )

            current_holder, current_token, current_expires = row

            # Active lease check
            if current_expires > current_time:
                if current_holder == holder_id:
                    # Same holder renews active lease without bumping generation token
                    conn.execute(
                        """
                        UPDATE partition_leases
                        SET expires_at = ?
                        WHERE partition_id = ?;
                        """,
                        (new_expires_at, partition_id),
                    )
                    return FencedLease(
                        partition_id=partition_id,
                        holder_id=holder_id,
                        fencing_token=int(current_token),
                        expires_at=new_expires_at,
                    )
                return None

            # Lease is expired (current_expires <= current_time): reclaim and increment token
            next_token = int(current_token) + 1
            conn.execute(
                """
                UPDATE partition_leases
                SET holder_id = ?, fencing_token = ?, expires_at = ?
                WHERE partition_id = ?;
                """,
                (holder_id, next_token, new_expires_at, partition_id),
            )
            return FencedLease(
                partition_id=partition_id,
                holder_id=holder_id,
                fencing_token=next_token,
                expires_at=new_expires_at,
            )

    def heartbeat(
        self,
        partition_id: str,
        fencing_token: int,
        ttl_seconds: float,
        current_time: float,
    ) -> bool:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be strictly positive")

        new_expires_at = float(current_time) + float(ttl_seconds)

        with self._connect(immediate=True) as conn:
            cursor = conn.execute(
                """
                UPDATE partition_leases
                SET expires_at = ?
                WHERE partition_id = ?
                  AND fencing_token = ?
                  AND expires_at > ?;
                """,
                (new_expires_at, partition_id, fencing_token, float(current_time)),
            )
            return cursor.rowcount == 1

    def commit_mutation(
        self,
        partition_id: str,
        fencing_token: int,
        record_key: str,
        record_value: bytes,
    ) -> bool:
        if not isinstance(record_value, (bytes, bytearray, memoryview)):
            raise TypeError("record_value must be bytes-like")
        if fencing_token < 1:
            raise StaleFencingTokenError(f"Invalid fencing token: {fencing_token}")

        with self._connect(immediate=True) as conn:
            row = conn.execute(
                """
                SELECT fencing_token
                FROM partition_leases
                WHERE partition_id = ?;
                """,
                (partition_id,),
            ).fetchone()

            if row is None:
                raise StaleFencingTokenError(
                    f"No lease has ever been issued for partition {partition_id!r}"
                )

            highest_issued_token = int(row[0])
            if fencing_token != highest_issued_token:
                raise StaleFencingTokenError(
                    f"Stale or invalid fencing token {fencing_token} for partition "
                    f"{partition_id!r} (highest issued token is {highest_issued_token})"
                )

            conn.execute(
                """
                INSERT INTO partition_records (partition_id, record_key, record_value, commit_token)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(partition_id, record_key) DO UPDATE SET
                    record_value = excluded.record_value,
                    commit_token = excluded.commit_token;
                """,
                (partition_id, record_key, bytes(record_value), fencing_token),
            )
            return True

    def read_partition_state(self, partition_id: str) -> dict[str, bytes]:
        with self._connect(immediate=False) as conn:
            rows = conn.execute(
                """
                SELECT record_key, record_value
                FROM partition_records
                WHERE partition_id = ?;
                """,
                (partition_id,),
            ).fetchall()
            return {str(k): bytes(v) for k, v in rows}
