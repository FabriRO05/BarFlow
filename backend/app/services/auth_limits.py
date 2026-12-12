from collections import deque
from ipaddress import IPv6Address, ip_address
from math import ceil
from threading import Lock
from time import monotonic

LIMITS = {
    "register": (60, 3, 30),
    "login": (60, 5, 60),
    "issue_invitation": (900, 10, 100),
    "preview_invitation": (60, 20, 200),
    "accept_invitation": (60, 20, 200),
}


def source_key(address: str | None) -> str:
    try:
        ip = ip_address(address or "")
    except ValueError:
        return "unknown"
    if isinstance(ip, IPv6Address) and ip.ipv4_mapped is not None:
        return str(ip.ipv4_mapped)
    return str(ip)


class AuthLimiter:
    def __init__(self) -> None:
        self._lock = Lock()
        self._total = {action: deque() for action in LIMITS}
        self._sources = {action: {} for action in LIMITS}

    def retry_after(self, action: str, address: str | None) -> int | None:
        source = source_key(address)
        window, source_limit, total_limit = LIMITS[action]
        with self._lock:
            now = monotonic()
            cutoff = now - window
            total = self._total[action]
            sources = self._sources[action]
            while total and total[0] <= cutoff:
                total.popleft()
            for key, attempts in list(sources.items()):
                while attempts and attempts[0] <= cutoff:
                    attempts.popleft()
                if not attempts:
                    del sources[key]

            previous = sources.get(source)
            ready = now
            if previous and len(previous) >= source_limit:
                ready = previous[0] + window
            if len(total) >= total_limit:
                ready = max(ready, total[0] + window)
            if ready > now:
                return ceil(ready - now)

            sources.setdefault(source, deque()).append(now)
            total.append(now)
            return None
