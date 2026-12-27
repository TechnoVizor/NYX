import json
import shutil
from pathlib import Path

import pytest
import yaml
from sqlalchemy import select, update

from app.db import SessionLocal
from app.models import PluginEvent, PluginRun, PluginVersion, Scan, ScanTarget
from app.registry import sync_plugins
from app.runner import RunnerError
from app.runs import execute_run

REPO = Path(__file__).resolve().parents[2] / "plugins"


def make_plugins(tmp_path, runner, specs):
    """specs: {plugin_id: (risk_level, accepts)} -> synced plugins with digests."""
    root = tmp_path / "plugins"
    shutil.copytree(REPO / "schemas", root / "schemas")
    base = yaml.safe_load((REPO / "_template" / "plugin.yaml").read_text())
    for pid, (risk, accepts) in specs.items():
        m = json.loads(json.dumps(base))
        m["metadata"].update({"id": pid, "name": pid})
        m["runtime"]["image"] = f"nyx-plugin/{pid}:0.1.0"
        m["classification"]["risk_level"] = risk
        m["permissions"]["network"] = "public" if risk == "passive" else "target_scope"  # the schema's rule
        m["io"]["accepts"] = accepts
        (root / pid).mkdir()
        (root / pid / "plugin.yaml").write_text(yaml.safe_dump(m))
        runner.digests[f"nyx-plugin/{pid}:0.1.0"] = f"sha256:{pid}"
    with SessionLocal() as db:
        sync_plugins(db, runner, root)


def add_scope(client, value="example.com", active=False, kind="domain"):
    r = client.post(
        "/api/v1/scope", json={"kind": kind, "value": value, "active_allowed": active, "authorization": "t"}
    )
    assert r.status_code == 201, r.text


def new_scan(plugin_ids, root=("domain", "example.com"), max_depth=2, max_targets=5000):
    with SessionLocal() as db:
        scan = Scan(
            root_target={"type": root[0], "value": root[1]},
            plugin_ids=plugin_ids,
            max_depth=max_depth,
            max_targets=max_targets,
            status="RUNNING",
        )
        db.add(scan)
        db.flush()
        db.add(ScanTarget(scan_id=scan.id, type=root[0], value=root[1], depth=0, in_scope=True))
        db.commit()
        return scan.id


def add_run(scan_id, plugin_id, targets, status="PENDING", attempt=0):
    with SessionLocal() as db:
        v = db.scalar(select(PluginVersion).where(PluginVersion.plugin_id == plugin_id))
        run = PluginRun(
            plugin_version_id=v.id, scan_id=scan_id, targets=targets, status=status, attempt=attempt, event_count=0
        )
        db.add(run)
        db.commit()
        return run.id


def asset(kind, value):
    def line(body):
        i = body["input"]
        return json.dumps(
            {
                "event_version": "1",
                "type": "asset",
                "plugin_run_id": i["run_id"],
                "plugin_id": i["plugin_id"],
                "plugin_version": i["plugin_version"],
                "timestamp": "2026-10-09T12:00:00Z",
                "target": i["target"],
                "data": {"kind": kind, "value": value},
            }
        )

    return line


def trailer(code=0):
    return json.dumps({"runner": {"exit_code": code, "timed_out": False, "stderr_tail": "boom" if code else ""}})


def targets_of(scan_id):
    with SessionLocal() as db:
        rows = db.scalars(select(ScanTarget).where(ScanTarget.scan_id == scan_id)).all()
        return {(t.type, t.value): t for t in rows}


@pytest.fixture
def world(tmp_path, runner, client, admin):
    make_plugins(tmp_path, runner, {"t.sub": ("passive", ["domain"]), "t.http": ("safe_active", ["domain", "url"])})
    add_scope(client, "example.com", active=True)
    return runner


def test_assets_become_targets_one_level_deeper(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [
        asset("subdomain", "a.example.com"),
        asset("subdomain", "x.other.net"),
        asset("ip", "10.0.0.1"),
        asset("technology", "nginx"),
        trailer(0),
    ]
    execute_run(run, world)
    t = targets_of(scan)
    assert (t[("domain", "a.example.com")].depth, t[("domain", "a.example.com")].in_scope) == (1, True)
    assert t[("domain", "a.example.com")].source_run_id == run
    assert (t[("domain", "x.other.net")].in_scope, t[("domain", "x.other.net")].refusal) == (
        False,
        "x.other.net is not in scope.",
    )
    assert t[("ip", "10.0.0.1")].in_scope is False
    assert ("domain", "nginx") not in t and len(t) == 4  # root + 3; unmapped kinds are ignored


def test_open_ports_become_service_targets_and_data_kinds_do_not(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [
        asset("port", "a.example.com:8443"),
        asset("endpoint", "http://a.example.com/login"),
        asset("certificate", "ab" * 32),
        trailer(0),
    ]
    execute_run(run, world)
    t = targets_of(scan)
    assert t[("service", "a.example.com:8443")].in_scope is True
    assert len(t) == 2  # root + the port; endpoints and certificates are data, not targets


def test_harvest_skips_known_targets(world):
    scan = new_scan(["t.sub"])
    for _ in range(2):
        run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
        world.lines = [asset("subdomain", "a.example.com"), asset("subdomain", "A.Example.com."), trailer(0)]
        execute_run(run, world)
    assert len(targets_of(scan)) == 2


def test_target_cap_stops_harvest(world):
    scan = new_scan(["t.sub"], max_targets=3)
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [asset("subdomain", f"h{i}.example.com") for i in range(5)] + [trailer(0)]
    execute_run(run, world)
    assert len(targets_of(scan)) == 3
    with SessionLocal() as db:
        assert db.get(Scan, scan).error == "Stopped at 3 targets."


def test_runner_error_puts_the_run_back_and_raises(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.error = RunnerError("Runner unreachable.")
    with pytest.raises(RunnerError):
        execute_run(run, world)
    with SessionLocal() as db:
        r = db.get(PluginRun, run)
        assert (r.status, r.error, r.attempt) == ("PENDING", "Runner unreachable.", 1)


def test_retry_drops_the_previous_attempts_events(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [asset("subdomain", "a.example.com"), asset("subdomain", "b.example.com")]  # no trailer: cut off
    execute_run(run, world)
    with SessionLocal() as db:
        db.get(PluginRun, run).status = "PENDING"  # as if the worker died mid-stream
        db.commit()
    world.lines = [asset("subdomain", "a.example.com"), trailer(0)]
    execute_run(run, world)
    with SessionLocal() as db:
        r = db.get(PluginRun, run)
        events = db.scalars(select(PluginEvent).where(PluginEvent.run_id == run)).all()
        assert (r.status, r.attempt, len(events)) == ("SUCCEEDED", 2, 1)
    assert world.cancelled == [str(run)]  # the dead attempt's container is killed first


def test_cancelled_run_keeps_what_it_found(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [asset("subdomain", "a.example.com"), trailer(137)]
    execute_run(run, world, cancelled=lambda: True)
    with SessionLocal() as db:
        r = db.get(PluginRun, run)
        assert (r.status, r.error, r.event_count) == ("CANCELLED", "Cancelled.", 1)
    assert ("domain", "a.example.com") in targets_of(scan)


def test_plugin_failure_is_a_result_not_an_exception(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [trailer(2)]
    execute_run(run, world)
    with SessionLocal() as db:
        assert db.get(PluginRun, run).status == "FAILED"


def test_batch_input_carries_all_targets(world):
    scan = new_scan(["t.sub"])
    ts = [{"type": "domain", "value": "a.example.com"}, {"type": "domain", "value": "b.example.com"}]
    run = add_run(scan, "t.sub", ts)
    world.lines = [trailer(0)]
    execute_run(run, world)
    assert world.calls[0]["input"]["targets"] == ts
    assert world.calls[0]["input"]["target"] == ts[0]


from app import scans  # noqa: E402


def plan(scan_id):
    with SessionLocal() as db:
        return scans.plan(db, scan_id)


def runs_of(scan_id):
    with SessionLocal() as db:
        rows = db.execute(
            select(PluginVersion.plugin_id, PluginRun)
            .join(PluginRun, PluginRun.plugin_version_id == PluginVersion.id)
            .where(PluginRun.scan_id == scan_id)
        ).all()
        return [(pid, r) for pid, r in rows]


def test_plan_routes_by_accepts_and_gate(tmp_path, runner, client, admin):
    make_plugins(
        tmp_path,
        runner,
        {"t.dom": ("passive", ["domain"]), "t.ip": ("passive", ["ip"]), "t.act": ("safe_active", ["domain"])},
    )
    add_scope(client, "example.com", active=False)  # passive only: t.act is refused
    scan = new_scan(["t.dom", "t.ip", "t.act"])
    ids = plan(scan)
    [(pid, run)] = runs_of(scan)
    assert pid == "t.dom" and ids == [str(run.id)]
    assert run.targets == [{"type": "domain", "value": "example.com"}]
    assert targets_of(scan)[("domain", "example.com")].routed_at is not None


def test_plan_is_idempotent(world):
    scan = new_scan(["t.sub"])
    first = plan(scan)
    assert plan(scan) == first
    assert len(runs_of(scan)) == 1


def test_plan_cuts_batches_of_500(world):
    scan = new_scan(["t.sub"], max_targets=2000)
    with SessionLocal() as db:
        db.get(ScanTarget, (scan, "domain", "example.com")).routed_at = scans._now()
        for i in range(1200):
            db.add(ScanTarget(scan_id=scan, type="domain", value=f"h{i}.example.com", depth=1, in_scope=True))
        db.commit()
    plan(scan)
    sizes = sorted(len(r.targets) for pid, r in runs_of(scan) if pid == "t.sub")
    assert sizes == [200, 500, 500]


def test_plan_respects_max_depth_and_scope(world):
    scan = new_scan(["t.sub"], max_depth=1)
    with SessionLocal() as db:
        db.add(ScanTarget(scan_id=scan, type="domain", value="a.example.com", depth=1, in_scope=True))
        db.add(ScanTarget(scan_id=scan, type="domain", value="b.other.net", depth=0, in_scope=False))
        db.commit()
    plan(scan)
    assert [r.targets for _, r in runs_of(scan)] == [[{"type": "domain", "value": "example.com"}]]


def test_plugin_is_not_fed_its_own_output(world):
    scan = new_scan(["t.sub", "t.http"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}], status="SUCCEEDED")
    with SessionLocal() as db:
        db.get(ScanTarget, (scan, "domain", "example.com")).routed_at = scans._now()
        db.add(
            ScanTarget(scan_id=scan, type="domain", value="a.example.com", depth=1, in_scope=True, source_run_id=run)
        )
        db.commit()
    plan(scan)
    fed = {pid for pid, r in runs_of(scan) if r.status == "PENDING"}
    assert fed == {"t.http"}


def test_plan_skips_disabled_plugins(world, client):
    client.patch("/api/v1/plugins/t.http", json={"enabled": False})
    scan = new_scan(["t.sub", "t.http"])
    plan(scan)
    assert {pid for pid, _ in runs_of(scan)} == {"t.sub"}


@pytest.mark.parametrize(
    "statuses,cancelled,expected",
    [
        (["SUCCEEDED", "SUCCEEDED"], False, "COMPLETED"),
        (["SUCCEEDED", "FAILED"], False, "PARTIAL"),
        (["SUCCEEDED", "TIMED_OUT"], False, "PARTIAL"),
        (["FAILED", "TIMED_OUT"], False, "FAILED"),
        (["SUCCEEDED", "PENDING"], True, "CANCELLED"),
    ],
)
def test_finalize(world, statuses, cancelled, expected):
    scan = new_scan(["t.sub"])
    for s in statuses:
        add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}], status=s)
    with SessionLocal() as db:
        assert scans.finalize(db, scan, cancelled) == expected
        s = db.get(Scan, scan)
        assert s.status == expected and s.finished_at is not None
    assert all(r.status != "PENDING" for _, r in runs_of(scan))


def test_finalize_partial_when_capped(world):
    scan = new_scan(["t.sub"])
    add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}], status="SUCCEEDED")
    with SessionLocal() as db:
        db.get(Scan, scan).error = "Stopped at 5000 targets."
        db.commit()
        assert scans.finalize(db, scan, False) == "PARTIAL"


def test_finalize_without_runs(world):
    scan = new_scan(["t.sub"], root=("ip", "10.0.0.1"))
    with SessionLocal() as db:
        assert scans.finalize(db, scan, False) == "FAILED"
        assert db.get(Scan, scan).error == "No selected plugin accepts this target."


def test_set_status_never_reopens_a_finished_scan(world):
    scan = new_scan(["t.sub"])
    with SessionLocal() as db:
        scans.set_status(db, scan, "CANCELLED")
        scans.set_status(db, scan, "RUNNING")
        assert db.get(Scan, scan).status == "CANCELLED"


def test_mark_failed(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    with SessionLocal() as db:
        scans.mark_failed(db, run, "Runner unreachable.")
        r = db.get(PluginRun, run)
        assert (r.status, r.error) == ("FAILED", "Runner unreachable.") and r.finished_at


def test_run_batch_activity_cancel_kills_the_container(world, monkeypatch):
    import threading
    import time

    from temporalio.exceptions import CancelledError
    from temporalio.testing import ActivityEnvironment

    from app import activities

    monkeypatch.setattr(activities, "get_runner", lambda: world)
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])

    def lines(body):
        for _ in range(200):  # the "container" runs until the runner kills it
            if world.cancelled:
                break
            time.sleep(0.05)
        return trailer(137)

    world.lines = [asset("subdomain", "a.example.com"), lines]
    env = ActivityEnvironment()
    outcome = {}

    def go():
        try:
            env.run(activities.run_batch, str(run))
        except BaseException as e:  # noqa: BLE001
            outcome["error"] = e

    t = threading.Thread(target=go)
    t.start()
    time.sleep(1.5)
    env.cancel()
    t.join(15)
    assert isinstance(outcome.get("error"), CancelledError)
    assert world.cancelled == [str(run)]
    with SessionLocal() as db:
        assert db.get(PluginRun, run).status == "CANCELLED"


def _hold_cancelled(scan_id):
    """Another transaction (finalize) has the scan locked and CANCELLED, not yet committed."""
    from sqlalchemy.orm import Session

    from app.db import engine

    db = Session(engine)
    db.execute(select(Scan).where(Scan.id == scan_id).with_for_update())
    db.get(Scan, scan_id).status = "CANCELLED"
    db.flush()
    return db


def _in_thread(fn):
    import threading

    out = {}
    t = threading.Thread(target=lambda: out.update(result=fn()))
    t.start()
    return t, out


def test_plan_waits_for_a_finalizing_scan_and_adds_nothing(world):
    scan = new_scan(["t.sub"])
    holder = _hold_cancelled(scan)
    t, out = _in_thread(lambda: plan(scan))
    t.join(1)
    holder.commit()
    holder.close()
    t.join(10)
    assert out["result"] == [] and runs_of(scan) == []


def test_set_status_cannot_reopen_a_scan_being_finalized(world):
    scan = new_scan(["t.sub"])
    holder = _hold_cancelled(scan)

    def go():
        with SessionLocal() as db:
            scans.set_status(db, scan, "PAUSED")

    t, _ = _in_thread(go)
    t.join(1)
    holder.commit()
    holder.close()
    t.join(10)
    with SessionLocal() as db:
        assert db.get(Scan, scan).status == "CANCELLED"


# --- depth: a new host is one level deeper; the same host seen as a port or a URL is not (M2) ---


@pytest.fixture
def chain(tmp_path, runner, client, admin):
    make_plugins(
        tmp_path,
        runner,
        {
            "t.sub": ("passive", ["domain"]),
            "t.ports": ("safe_active", ["domain"]),
            "t.http": ("safe_active", ["service"]),
            "t.web": ("safe_active", ["url"]),
        },
    )
    add_scope(client, "example.com", active=True)
    return runner


def step(runner, scan, plugin, target, *lines):
    run = add_run(scan, plugin, [target])
    runner.lines = [*lines, trailer(0)]
    execute_run(run, runner)


def test_https_url_of_a_subdomain_reaches_url_plugins(chain):
    scan = new_scan(["t.sub", "t.ports", "t.http", "t.web"], max_depth=3)  # Balanced's depth
    step(chain, scan, "t.sub", {"type": "domain", "value": "example.com"}, asset("subdomain", "a.example.com"))
    step(chain, scan, "t.ports", {"type": "domain", "value": "a.example.com"}, asset("port", "a.example.com:443"))
    step(chain, scan, "t.http", {"type": "service", "value": "a.example.com:443"},
         asset("http_service", "https://a.example.com"))  # fmt: skip
    assert targets_of(scan)[("url", "https://a.example.com")].depth == 1  # same host as a.example.com
    plan(scan)
    fed = [t for pid, r in runs_of(scan) if pid == "t.web" for t in r.targets]
    assert fed == [{"type": "url", "value": "https://a.example.com"}]


def test_new_hosts_past_max_depth_are_not_routed(chain):
    scan = new_scan(["t.sub", "t.ports", "t.http", "t.web"], max_depth=2)
    step(chain, scan, "t.sub", {"type": "domain", "value": "example.com"}, asset("subdomain", "a.example.com"))
    step(chain, scan, "t.sub", {"type": "domain", "value": "a.example.com"}, asset("subdomain", "b.a.example.com"))
    step(chain, scan, "t.ports", {"type": "domain", "value": "b.a.example.com"}, asset("port", "b.a.example.com:443"))
    step(
        chain,
        scan,
        "t.http",
        {"type": "service", "value": "b.a.example.com:443"},
        asset("http_service", "https://c.example.com"),
    )  # fmt: skip  a redirect to another host is a new host
    t = targets_of(scan)
    assert t[("domain", "a.example.com")].depth == 1
    assert t[("domain", "b.a.example.com")].depth == 2
    assert t[("service", "b.a.example.com:443")].depth == 2
    assert t[("url", "https://c.example.com")].depth == 3
    with SessionLocal() as db:
        db.execute(
            update(ScanTarget).where(ScanTarget.scan_id == scan, ScanTarget.depth < 2).values(routed_at=scans._now())
        )
        db.commit()
    plan(scan)
    assert [r for _, r in runs_of(scan) if r.status == "PENDING"] == []


# --- coverage: a run that skipped checks keeps the scan from looking clean ---


def test_finalize_partial_when_a_run_lost_coverage(world):
    scan = new_scan(["t.sub"])
    add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}], status="SUCCEEDED")
    with SessionLocal() as db:
        run = db.scalars(select(PluginRun).where(PluginRun.scan_id == scan)).one()
        run.warnings = ["597 templates skipped: OAST unavailable"]
        db.commit()
        assert scans.finalize(db, scan, False) == "PARTIAL"
        assert "coverage" in db.get(Scan, scan).error.lower()


# --- M8: crawled and archived endpoints reach nuclei as directories, deduped and capped per host ---


@pytest.fixture
def crawl(tmp_path, runner, client, admin):
    make_plugins(
        tmp_path,
        runner,
        {
            "t.crawl": ("safe_active", ["url"]),
            "t.nuclei": ("safe_active", ["url", "endpoint"]),
            "t.archive": ("passive", ["domain"]),
        },
    )
    add_scope(client, "example.com", active=True)
    return runner


def test_endpoints_reach_only_endpoint_plugins_as_directories(crawl, monkeypatch):
    monkeypatch.setattr(scans, "MAX_ENDPOINT_DIRS", 10)  # the cap has its own test
    scan = new_scan(["t.crawl", "t.nuclei"], root=("url", "https://a.example.com"), max_depth=3)
    step(crawl, scan, "t.crawl", {"type": "url", "value": "https://a.example.com"},
         asset("endpoint", "https://a.example.com/app/login.php?next=/x"),
         asset("endpoint", "https://a.example.com/app/logout.php"),
         asset("endpoint", "https://a.example.com/"),
         asset("endpoint", "https://a.example.com/robots.txt"),
         asset("endpoint", "https://a.example.com/grafana/public/build/app.js"),
         asset("endpoint", "https://evil.net/admin/x"))  # fmt: skip
    t = {k: v for k, v in targets_of(scan).items() if k[0] == "endpoint"}
    assert set(t) == {
        ("endpoint", "https://a.example.com/app/"),
        ("endpoint", "https://a.example.com/grafana/"),  # an app mounted under a prefix: its base path counts
        ("endpoint", "https://a.example.com/grafana/public/"),
        ("endpoint", "https://a.example.com/grafana/public/build/"),
        ("endpoint", "https://evil.net/admin/"),
    }  # the root is the URL target itself; files and queries collapse into their directory
    assert t[("endpoint", "https://a.example.com/app/")].depth == 0  # same host as the URL it came from
    assert t[("endpoint", "https://evil.net/admin/")].in_scope is False
    plan(scan)
    fed = {pid: [x for r in rs for x in r.targets] for pid, rs in _by_plugin(runs_of(scan)).items()}
    # A crawler would crawl every directory again: endpoints are for checks only.
    assert all(x["type"] != "endpoint" for x in fed["t.crawl"])
    assert sorted(x["value"] for x in fed["t.nuclei"] if x["type"] == "endpoint") == [
        "https://a.example.com/app/",
        "https://a.example.com/grafana/",
        "https://a.example.com/grafana/public/",
        "https://a.example.com/grafana/public/build/",
    ]


def test_endpoint_directories_are_capped_per_host_shallow_first(crawl):
    scan = new_scan(["t.archive", "t.nuclei"])
    deep = [asset("endpoint", f"https://a.example.com/d{i}/x/y/z.html") for i in range(scans.MAX_ENDPOINT_DIRS - 1)]
    step(crawl, scan, "t.archive", {"type": "domain", "value": "example.com"}, *deep,
         asset("endpoint", "https://a.example.com/top/page"),
         asset("endpoint", "https://b.example.com/other/page"))  # fmt: skip
    dirs = [v for (k, v) in targets_of(scan) if k == "endpoint"]
    on_a = [d for d in dirs if d.startswith("https://a.example.com/")]
    assert len(on_a) == scans.MAX_ENDPOINT_DIRS
    assert "https://a.example.com/top/" in on_a  # shallow paths go first, whatever order they came in
    assert all(d.count("/") == 4 for d in on_a)  # every /dN/ and /top/ before any /dN/x/
    assert "https://b.example.com/other/" in dirs  # the cap is per host
    assert targets_of(scan)[("endpoint", "https://b.example.com/other/")].depth == 1  # another host than example.com


def _by_plugin(runs):
    out = {}
    for pid, r in runs:
        out.setdefault(pid, []).append(r)
    return out


# --- speed without losing coverage: per-IP budget, nuclei shards, no redirects or SSH to web plugins ---


def test_a_run_gets_its_share_of_the_ip_budget_and_gives_it_back(world, monkeypatch):
    from app import runs
    from app.budget import IpBudget

    budget = IpBudget(16)
    budget.acquire(["1.2.3.4"], 10)  # another run on the same server holds 10
    monkeypatch.setattr(runs, "BUDGET", budget)
    monkeypatch.setattr(runs, "target_ips", lambda targets: ["1.2.3.4"])
    scan = new_scan(["t.http"])
    run = add_run(scan, "t.http", [{"type": "domain", "value": "example.com"}])
    world.lines = [trailer(0)]
    execute_run(run, world)
    assert world.calls[0]["input"]["rate_limit"] == 6  # the template's 10 wanted, 6 left of 16
    assert budget.used == {"1.2.3.4": 10}  # its own share is back


def test_plugins_that_find_targets_ask_for_their_share_first(world, monkeypatch):
    from app import runs

    asked = []

    class Budget:
        used: dict = {}

        def acquire(self, ips, want, cancelled, first=False):
            asked.append(first)
            return want

        def release(self, ips, got):
            pass

    monkeypatch.setattr(runs, "BUDGET", Budget())
    monkeypatch.setattr(runs, "target_ips", lambda targets: ["1.2.3.4"])
    scan = new_scan(["t.http"])
    run = add_run(scan, "t.http", [{"type": "domain", "value": "example.com"}])
    world.lines = [trailer(0)]
    execute_run(run, world)
    with SessionLocal() as db:
        version = db.get(PluginVersion, db.get(PluginRun, run).plugin_version_id)
        version.manifest = {**version.manifest, "io": {**version.manifest["io"], "produces": ["finding", "log"]}}
        db.commit()
    run = add_run(scan, "t.http", [{"type": "domain", "value": "example.com"}])
    world.lines = [trailer(0)]
    execute_run(run, world)
    assert asked == [True, False]  # assets (httpx, katana) first; findings only (nuclei) after


def test_passive_plugins_do_not_touch_the_target_and_take_no_share(world, monkeypatch):
    from app import runs
    from app.budget import IpBudget

    budget = IpBudget(16)
    budget.acquire(["1.2.3.4"], 16)
    monkeypatch.setattr(runs, "BUDGET", budget)
    monkeypatch.setattr(runs, "target_ips", lambda targets: ["1.2.3.4"])
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [trailer(0)]
    execute_run(run, world)  # would wait forever if it asked
    assert world.calls[0]["input"]["rate_limit"] == 10


def test_a_run_cancelled_while_it_waits_for_a_share_never_starts(world, monkeypatch):
    from app import runs
    from app.budget import IpBudget

    budget = IpBudget(16)
    budget.acquire(["1.2.3.4"], 16)
    monkeypatch.setattr(runs, "BUDGET", budget)
    monkeypatch.setattr(runs, "target_ips", lambda targets: ["1.2.3.4"])
    scan = new_scan(["t.http"])
    run = add_run(scan, "t.http", [{"type": "domain", "value": "example.com"}])
    execute_run(run, world, cancelled=lambda: True)
    assert world.calls == []
    with SessionLocal() as db:
        r = db.get(PluginRun, run)
        assert (r.status, r.finished_at is not None) == ("CANCELLED", True)


def _shards(plugin_id, n):
    with SessionLocal() as db:
        v = db.scalar(select(PluginVersion).where(PluginVersion.plugin_id == plugin_id))
        v.manifest = {**v.manifest, "limits": {**v.manifest["limits"], "shards": n}}
        db.commit()


def test_a_sharded_plugin_gets_one_run_per_shard_on_the_same_targets(world):
    _shards("t.http", 3)
    scan = new_scan(["t.http"])
    plan(scan)
    rs = sorted((r for _, r in runs_of(scan)), key=lambda r: r.shard)
    assert [r.shard for r in rs] == [0, 1, 2]
    assert all(r.targets == [{"type": "domain", "value": "example.com"}] for r in rs)
    world.lines = [trailer(0)]
    execute_run(rs[1].id, world)
    assert world.calls[0]["input"]["shard"] == {"index": 1, "of": 3}


def test_an_unsharded_plugin_gets_one_run_and_no_shard(world):
    scan = new_scan(["t.http"])
    plan(scan)
    (r,) = [r for _, r in runs_of(scan)]
    assert r.shard is None
    world.lines = [trailer(0)]
    execute_run(r.id, world)
    assert "shard" not in world.calls[0]["input"]


def web(value, status, location=None):
    """An httpx http_service event with its status and redirect target."""

    def line(body):
        doc = json.loads(asset("http_service", value)(body))
        doc["data"] |= {"status_code": status, **({"location": location} if location else {})}
        return json.dumps(doc)

    return line


def test_redirects_to_https_or_a_known_url_are_not_scanned_again(chain):
    scan = new_scan(["t.sub", "t.ports", "t.http", "t.web"], max_depth=3)
    step(chain, scan, "t.sub", {"type": "domain", "value": "example.com"},
         asset("subdomain", "a.example.com"), asset("subdomain", "www.example.com"))  # fmt: skip
    step(chain, scan, "t.http", {"type": "service", "value": "example.com:443"}, web("https://example.com", 200))
    step(
        chain,
        scan,
        "t.http",
        {"type": "service", "value": "a.example.com:80"},
        web("http://a.example.com", 308, "https://a.example.com/"),  # http -> https, same host: the https one
        web("http://example.com", 301, "https://example.com/"),  # its https twin is known already
        web("https://www.example.com", 301, "https://example.com/"),
    )  # fmt: skip  a 301 to a known URL
    t = targets_of(scan)
    urls = sorted(v for k, v in t if k == "url")
    assert urls == ["https://a.example.com", "https://example.com"]


def test_redirects_elsewhere_are_still_scanned(chain):
    """A redirect to another path or an unknown host may be the only way to the app (M2): kept."""
    scan = new_scan(["t.sub", "t.ports", "t.http", "t.web"], max_depth=3)
    step(
        chain,
        scan,
        "t.http",
        {"type": "service", "value": "example.com:80"},
        web("http://example.com", 302, "https://example.com/login"),  # another path
        web("https://a.example.com", 301, "https://b.example.com/"),  # a host the scan does not know
        web("https://d.example.com", 302, "https://example.com/"),
    )  # fmt: skip  not permanent, keep
    urls = sorted(v for k, v in targets_of(scan) if k == "url")
    assert urls == ["http://example.com", "https://a.example.com", "https://d.example.com"]


def test_non_web_ports_do_not_become_service_targets(world):
    scan = new_scan(["t.sub"])
    run = add_run(scan, "t.sub", [{"type": "domain", "value": "example.com"}])
    world.lines = [asset("port", "a.example.com:22"), asset("port", "a.example.com:3306"),
                   asset("port", "a.example.com:8443"), trailer(0)]  # fmt: skip
    execute_run(run, world)
    assert sorted(v for k, v in targets_of(scan) if k == "service") == ["a.example.com:8443"]
