from __future__ import annotations

from collections import defaultdict, deque
import ipaddress
import uuid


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

        self._ip_deques: dict[str, deque[float]] = defaultdict(deque)
        self._global_deque: deque[float] = deque()
        self._leases: dict[str, tuple[str, float]] = {}
        self._tokens: dict[str, str] = {}

    @staticmethod
    def _extract_valid_ip(remote_addr: str, headers: dict[str, str] | None) -> str | None:
        raw_ip = ""
        if headers:
            xff = next((v for k, v in headers.items() if k.lower() == "x-forwarded-for"), None)
            if xff and xff.strip():
                raw_ip = xff.split(",")[0].strip()
        if not raw_ip and remote_addr:
            raw_ip = remote_addr.strip()
        try:
            return str(ipaddress.ip_address(raw_ip)) if raw_ip else None
        except ValueError:
            return None

    def evaluate_request(
        self,
        timestamp: float,
        remote_addr: str,
        headers: dict[str, str] | None = None,
    ) -> tuple[bool, str, str | None]:
        ip = self._extract_valid_ip(remote_addr, headers)
        if not ip:
            return False, "REJECT_INVALID_IP", None

        # Poda de cola por IP: (timestamp - 3600.0, timestamp]
        ip_q = self._ip_deques[ip]
        while ip_q and ip_q[0] <= timestamp - 3600.0:
            ip_q.popleft()
        if sum(1 for t in ip_q if t <= timestamp) >= self.ip_hourly_limit:
            return False, "REJECT_IP_HOURLY_LIMIT", None

        # Poda de cola global: (timestamp - 86400.0, timestamp]
        while self._global_deque and self._global_deque[0] <= timestamp - 86400.0:
            self._global_deque.popleft()
        if sum(1 for t in self._global_deque if t <= timestamp) >= self.global_daily_limit:
            return False, "REJECT_GLOBAL_DAILY_LIMIT", None

        # Chequeo de concurrencia y stale reclaim
        if ip in self._leases:
            old_token, last_contact = self._leases[ip]
            if (timestamp - last_contact) < self.stale_timeout_s:
                return False, "REJECT_CONCURRENT_ACTIVE", None
            self._tokens.pop(old_token, None)
            del self._leases[ip]

        token = uuid.uuid4().hex
        ip_q.append(timestamp)
        self._global_deque.append(timestamp)
        self._leases[ip] = (token, timestamp)
        self._tokens[token] = ip
        return True, "ADMITTED", token

    def heartbeat(self, token: str, timestamp: float) -> bool:
        ip = self._tokens.get(token)
        if not ip or ip not in self._leases:
            return False
        active_token, last_contact = self._leases[ip]
        if active_token != token or timestamp < last_contact or (timestamp - last_contact) >= self.stale_timeout_s:
            return False
        self._leases[ip] = (token, timestamp)
        return True

    def release(self, token: str, timestamp: float) -> bool:
        ip = self._tokens.pop(token, None)
        if not ip:
            return False
        self._leases.pop(ip, None)
        return True
