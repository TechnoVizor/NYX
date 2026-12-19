"""Per-IP request budget: every run that touches a target IP takes a share; together they never exceed it."""

import socket
import threading
import time

from app.budget import IpBudget, target_ips


def test_shares_of_one_ip_never_exceed_the_budget():
    b = IpBudget(300)
    assert b.acquire(["1.2.3.4"], 150) == 150
    assert b.acquire(["1.2.3.4"], 150) == 150
    # 0 free: a third run waits; cancelled while waiting it gets nothing
    assert b.acquire(["1.2.3.4"], 150, cancelled=lambda: True) is None
    assert b.used == {"1.2.3.4": 300}


def test_a_run_takes_what_is_left_when_it_is_at_least_half_of_what_it_wants():
    b = IpBudget(300)
    b.acquire(["1.2.3.4"], 200)
    assert b.acquire(["1.2.3.4"], 150) == 100  # 100 free >= 75
    assert b.acquire(["5.6.7.8"], 150) == 150  # another IP has its own budget


def test_a_waiting_run_starts_when_a_share_comes_back():
    b = IpBudget(100)
    b.acquire(["1.2.3.4"], 100)
    got = []
    t = threading.Thread(target=lambda: got.append(b.acquire(["1.2.3.4"], 80)))
    t.start()
    time.sleep(0.3)
    assert got == []  # still waiting
    b.release(["1.2.3.4"], 100)
    t.join(5)
    assert got == [80] and b.used == {"1.2.3.4": 80}


def test_a_run_on_several_ips_counts_against_each_and_the_tightest_decides():
    b = IpBudget(300)
    b.acquire(["1.1.1.1"], 250)
    assert b.acquire(["1.1.1.1", "2.2.2.2"], 100) == 50
    assert b.used == {"1.1.1.1": 300, "2.2.2.2": 50}
    b.release(["1.1.1.1", "2.2.2.2"], 50)
    assert b.used == {"1.1.1.1": 250}


def test_a_request_above_the_budget_is_cut_to_it():
    b = IpBudget(100)
    assert b.acquire(["1.2.3.4"], 300) == 100  # naabu's 300 on a budget of 100


def test_no_ips_no_limit():
    assert IpBudget(10).acquire([], 150) == 150


def test_concurrent_runs_stay_within_the_budget():
    b = IpBudget(300)
    peak, lock = [0], threading.Lock()

    def one():
        got = b.acquire(["9.9.9.9"], 75)
        with lock:
            peak[0] = max(peak[0], b.used["9.9.9.9"])
        time.sleep(0.02)
        b.release(["9.9.9.9"], got)

    threads = [threading.Thread(target=one) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert peak[0] <= 300 and b.used == {}


def test_names_of_one_server_share_its_ip(monkeypatch):
    addrs = {"a.example.com": "192.0.2.10", "www.example.com": "192.0.2.10"}

    def fake(host, *_a, **_k):
        if host not in addrs:
            raise socket.gaierror("no such host")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (addrs[host], 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    targets = [
        {"type": "url", "value": "https://a.example.com/x"},
        {"type": "service", "value": "www.example.com:8443"},
        {"type": "ip", "value": "10.0.0.1"},
        {"type": "endpoint", "value": "https://gone.example.com/app/"},
    ]
    # an unresolvable name is budgeted by its name, so it is still limited
    assert sorted(target_ips(targets)) == ["10.0.0.1", "192.0.2.10", "gone.example.com"]


def test_a_waiting_discovery_run_goes_before_scanners():
    """httpx and katana find what nuclei scans next: they must not wait behind a queue of nuclei shards (lab: 100 s)."""
    b = IpBudget(100)
    b.acquire(["1.2.3.4"], 100)
    got = []
    first = threading.Thread(target=lambda: got.append(("httpx", b.acquire(["1.2.3.4"], 10, first=True))))
    first.start()
    time.sleep(0.3)
    # a scanner asking now finds a discovery run waiting on that IP and gets nothing until it is in
    late = threading.Thread(target=lambda: got.append(("nuclei", b.acquire(["1.2.3.4"], 100))))
    late.start()
    time.sleep(0.3)
    b.release(["1.2.3.4"], 100)
    first.join(5)
    late.join(5)
    assert got == [("httpx", 10), ("nuclei", 90)]


def test_a_discovery_run_waiting_on_one_ip_does_not_hold_back_others():
    b = IpBudget(100)
    b.acquire(["1.2.3.4"], 100)
    t = threading.Thread(target=lambda: b.acquire(["1.2.3.4"], 10, first=True))
    t.start()
    time.sleep(0.3)
    assert b.acquire(["5.6.7.8"], 50) == 50
    b.release(["1.2.3.4"], 100)
    t.join(5)
