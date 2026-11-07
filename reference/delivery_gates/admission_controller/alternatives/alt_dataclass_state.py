from __future__ import annotations

from dataclasses import dataclass, field
import ipaddress
import uuid


@dataclass
class Lease:
    token: str
    ip: str
    claimed_at: float
    last_heartbeat: float

    @property
    def last_contact(self) -> float:
        return max(self.claimed_at, self.last_heartbeat)

    def is_stale(self, current_ts: float, timeout: float) -> bool:
        return (current_ts - self.last_contact) >= timeout


@dataclass
class IPState:
    admissions: list[float] = field(default_factory=list)
    active_lease: Lease | None = None


class AdmissionController:
    def __init__(
        self,
        ip_hourly_limit: int = 10,
        global_daily_limit: int = 1000,
        stale_timeout_s: float = 1200.0,
    ) -> None:
        self.ip_hourly_limit = ip_hourly_limit
        self.global_daily_limit = global_daily_limit
        self.stale_timeout_s = stale_timeout_s
        self._ips: dict[str, IPState] = {}
        self._global_admissions: list[float] = []
        self._active_tokens: dict[str, Lease] = {}

    def _parse_ip(self, remote_addr: str, headers: dict[str, str] | None) -> str | None:
        target = ""
        if headers:
            for k, v in headers.items():
                if k.lower() == "x-forwarded-for" and v.strip():
                    target = v.split(",")[0].strip()
                    break
        if not target:
            target = remote_addr.strip() if remote_addr else ""
        try:
            ipaddress.ip_address(target)
            return target
        except ValueError:
            return None

    def evaluate_request(
        self,
        timestamp: float,
        remote_addr: str,
        headers: dict[str, str] | None = None,
    ) -> tuple[bool, str, str | None]:
        ip = self._parse_ip(remote_addr, headers)
        if ip is None:
            return (False, "REJECT_INVALID_IP", None)

        state = self._ips.setdefault(ip, IPState())

        # Ventana horaria por IP
        state.admissions = [t for t in state.admissions if (timestamp - 3600.0) < t <= timestamp]
        if len(state.admissions) >= self.ip_hourly_limit:
            return (False, "REJECT_IP_HOURLY_LIMIT", None)

        # Ventana diaria global
        self._global_admissions = [t for t in self._global_admissions if (timestamp - 86400.0) < t <= timestamp]
        if len(self._global_admissions) >= self.global_daily_limit:
            return (False, "REJECT_GLOBAL_DAILY_LIMIT", None)

        # Concurrencia por IP
        if state.active_lease is not None:
            if not state.active_lease.is_stale(timestamp, self.stale_timeout_s):
                return (False, "REJECT_CONCURRENT_ACTIVE", None)
            self._active_tokens.pop(state.active_lease.token, None)
            state.active_lease = None

        # Admisión
        new_token = uuid.uuid4().hex
        lease = Lease(token=new_token, ip=ip, claimed_at=timestamp, last_heartbeat=timestamp)
        state.admissions.append(timestamp)
        self._global_admissions.append(timestamp)
        state.active_lease = lease
        self._active_tokens[new_token] = lease

        return (True, "ADMITTED", new_token)

    def heartbeat(self, token: str, timestamp: float) -> bool:
        lease = self._active_tokens.get(token)
        if lease is None:
            return False
        if timestamp < lease.last_contact or lease.is_stale(timestamp, self.stale_timeout_s):
            return False
        lease.last_heartbeat = timestamp
        return True

    def release(self, token: str, timestamp: float) -> bool:
        lease = self._active_tokens.pop(token, None)
        if lease is None:
            return False
        ip_state = self._ips.get(lease.ip)
        if ip_state and ip_state.active_lease is lease:
            ip_state.active_lease = None
        return True
