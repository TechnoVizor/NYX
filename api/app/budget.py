"""Requests per second a target IP takes from every run at once: all plugins, all shards, all scans.

One small server behind several names (four names, one VPS) stopped answering at ~600 req/s from
parallel nuclei runs, and nuclei then dropped it with every check not yet run. Each run that touches targets leases
a share of each target IP's budget before it starts and passes that share to its tool as the rate limit; a run
that cannot get at least half of what it wants waits for shares to come back.
"""

import socket
import threading
from collections.abc import Callable
from urllib.parse import urlsplit

from app.config import settings


class IpBudget:
    def __init__(self, per_ip: int):
        self.per_ip = per_ip
        self.used: dict[str, int] = {}
        self.first: dict[str, int] = {}  # IPs a discovery run is waiting on: scanners stay off them until it is in
        self.cond = threading.Condition()

    def _free(self, ips: list[str]) -> int:
        return min(self.per_ip - self.used.get(ip, 0) for ip in ips)

    def acquire(
        self, ips: list[str], want: int, cancelled: Callable[[], bool] = lambda: False, first: bool = False
    ) -> int | None:
        """The rate granted (at most want, at least half of it), once every IP has that much free.

        first: the run finds new targets (httpx, katana, naabu). Scanners (nuclei) that only report findings wait
        while one of those waits on their IP, or a queue of nuclei shards holds back what they would scan next.
        None if cancelled while waiting. A run with no IPs (nothing to resolve) is not limited here.
        """
        if not ips:
            return want
        want = max(1, min(want, self.per_ip))
        # ponytail: no order within a class; a big request (naabu) can wait behind a stream of small ones.
        with self.cond:
            waiting = False
            try:
                while self._free(ips) < (want + 1) // 2 or (not first and any(self.first.get(ip) for ip in ips)):
                    if cancelled():
                        return None
                    if first and not waiting:
                        waiting = True
                        for ip in ips:
                            self.first[ip] = self.first.get(ip, 0) + 1
                    self.cond.wait(1)
            finally:
                if waiting:
                    for ip in ips:
                        self.first[ip] -= 1
                        if not self.first[ip]:
                            del self.first[ip]
                    self.cond.notify_all()
            got = min(want, self._free(ips))
            for ip in ips:
                self.used[ip] = self.used.get(ip, 0) + got
            return got

    def release(self, ips: list[str], got: int) -> None:
        with self.cond:
            for ip in ips:
                self.used[ip] -= got
                if self.used[ip] <= 0:
                    del self.used[ip]
            self.cond.notify_all()


def _hostname(target: dict) -> str | None:
    value = str(target.get("value") or "")
    if target.get("type") in ("url", "endpoint", "service"):
        return urlsplit(value if "://" in value else f"//{value}").hostname
    return value or None


def target_ips(targets: list[dict]) -> list[str]:
    """Every address the batch's hosts resolve to; a name that does not resolve here is budgeted by its name."""
    out: set[str] = set()
    for host in {h for h in map(_hostname, targets) if h}:
        try:
            out |= {info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
        except (OSError, UnicodeError):
            out.add(host)
    return sorted(out)


# ponytail: one worker process runs every batch (compose), so the budget lives in its memory. Several workers
# would need it in Postgres or Redis.
BUDGET = IpBudget(settings.ip_rate_budget)
