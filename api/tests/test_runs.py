import json
from pathlib import Path

import pytest

from app.db import SessionLocal
from app.registry import sync_plugins
from app.runner import RunnerError
from tests.test_scans import add_scope, make_plugins

REPO = Path(__file__).resolve().parents[2] / "plugins"


def event(body, **over):
    i = body["input"]
    e = {
        "event_version": "1",
        "type": "asset",
        "plugin_run_id": i["run_id"],
        "plugin_id": i["plugin_id"],
        "plugin_version": i["plugin_version"],
        "timestamp": "2026-10-08T12:00:00Z",
        "target": i["target"],
        "data": {"kind": "subdomain", "value": "a.example.com"},
    }
    e.update(over)
    return json.dumps(e)


def trailer(code=0, timed_out=False):
    return json.dumps({"runner": {"exit_code": code, "timed_out": timed_out, "stderr_tail": "boom" if code else ""}})


@pytest.fixture
def plugin(tmp_path, runner, client, admin):
    """The template plugin, synced with a digest, plus example.com in scope (passive only)."""
    import shutil

    root = tmp_path / "plugins"
    shutil.copytree(REPO / "schemas", root / "schemas")
    shutil.copytree(REPO / "_template", root / "example.template")
    runner.digests = {"nyx-plugin/template:0.1.0": "sha256:aaa"}
    with SessionLocal() as db:
        sync_plugins(db, runner, root)
    client.post("/api/v1/scope", json={"kind": "domain", "value": "example.com", "authorization": "test"})
    return "example.template"


def start(client, plugin, value="a.example.com", type="domain"):
    return client.post(f"/api/v1/plugins/{plugin}/runs", json={"target": {"type": type, "value": value}})


def test_run_stores_events_and_succeeds(client, runner, plugin):
    runner.lines = [event, trailer(0)]
    r = start(client, plugin)
    assert r.status_code == 202
    run = client.get(f"/api/v1/runs/{r.json()['id']}").json()
    assert run["status"] == "SUCCEEDED"
    assert run["event_count"] == 1
    [e] = client.get(f"/api/v1/runs/{run['id']}/events").json()
    assert e["valid"] is True
    assert e["payload"]["data"]["value"] == "a.example.com"
    assert runner.calls[0]["digest"] == "sha256:aaa"
    assert runner.calls[0]["permissions"]["network"] == "public"  # the template is a passive plugin
    assert runner.calls[0]["input"]["target"] == {"type": "domain", "value": "a.example.com"}


def test_invalid_and_foreign_lines_are_kept_invalid(client, runner, plugin):
    runner.lines = ["not json", lambda b: event(b, plugin_run_id="someone-else"), event, trailer(0)]
    run_id = start(client, plugin).json()["id"]
    events = client.get(f"/api/v1/runs/{run_id}/events").json()
    assert [e["valid"] for e in events] == [False, False, True]
    assert client.get(f"/api/v1/runs/{run_id}").json()["status"] == "SUCCEEDED"


@pytest.mark.parametrize("tr,status", [(trailer(2), "FAILED"), (trailer(137, timed_out=True), "TIMED_OUT")])
def test_status_comes_from_trailer(client, runner, plugin, tr, status):
    runner.lines = [tr]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert run["status"] == status
    if status == "FAILED":
        assert "boom" in run["error"]


def test_missing_trailer_fails(client, runner, plugin):
    runner.lines = [event]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert run["status"] == "FAILED"


def test_runner_unreachable_fails_the_run(client, runner, plugin):
    runner.error = RunnerError("Runner unreachable.")
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert run["status"] == "FAILED"
    assert run["error"] == "Runner unreachable."


@pytest.mark.parametrize(
    "value,code,msg",
    [("example.org", 403, "not in scope"), ("evil-example.com", 403, "not in scope")],
)
def test_out_of_scope_is_refused(client, runner, plugin, value, code, msg):
    r = start(client, plugin, value)
    assert r.status_code == code
    assert msg in r.json()["detail"]
    assert runner.calls == []


def test_unsupported_target_type_is_422(client, runner, plugin):
    r = start(client, plugin, "10.0.0.1", type="ip")
    assert r.status_code == 422


def test_disabled_plugin_is_409(client, runner, plugin):
    client.patch(f"/api/v1/plugins/{plugin}", json={"enabled": False})
    assert start(client, plugin).status_code == 409


def test_gate_rechecked_on_every_start(client, runner, plugin):
    runner.lines = [trailer(0)]
    assert start(client, plugin).status_code == 202
    [entry] = client.get("/api/v1/scope").json()
    client.delete(f"/api/v1/scope/{entry['id']}")
    assert start(client, plugin).status_code == 403


def test_recent_runs_on_plugin_page(client, runner, plugin):
    runner.lines = [trailer(0)]
    start(client, plugin)
    assert len(client.get(f"/api/v1/plugins/{plugin}").json()["runs"]) == 1


def test_viewer_cannot_start_runs(client, runner, plugin):
    with SessionLocal() as db:
        from app.models import User

        db.query(User).update({"role": "viewer"})
        db.commit()
    assert start(client, plugin).status_code == 403


@pytest.mark.parametrize("value", ["http://a.example.com/\nhttp://evil.net", "a.example.com\nevil.net"])
def test_smuggled_second_target_is_refused(client, runner, plugin, value):
    r = start(client, plugin, value, type="url" if value.startswith("http") else "domain")
    assert r.status_code == 422
    assert runner.calls == []


def test_plugin_receives_normalized_target(client, runner, plugin):
    runner.lines = [trailer(0)]
    start(client, plugin, "A.Example.COM.")
    assert runner.calls[0]["input"]["target"] == {"type": "domain", "value": "a.example.com"}


def test_nul_bytes_do_not_wedge_the_run(client, runner, plugin):
    runner.lines = [
        lambda b: event(b, data={"kind": "subdomain", "value": "a\u0000b.example.com"}),
        "raw\x00line",
        trailer(0),
    ]
    run_id = start(client, plugin).json()["id"]
    run = client.get(f"/api/v1/runs/{run_id}").json()
    assert run["status"] == "SUCCEEDED"
    events = client.get(f"/api/v1/runs/{run_id}/events").json()
    assert len(events) == 2
    assert "\u0000" not in json.dumps(events)


def test_deeply_nested_line_is_kept_invalid(client, runner, plugin):
    runner.lines = ["[" * 100_000, trailer(0)]
    run_id = start(client, plugin).json()["id"]
    assert client.get(f"/api/v1/runs/{run_id}").json()["status"] == "SUCCEEDED"
    [e] = client.get(f"/api/v1/runs/{run_id}/events").json()
    assert e["valid"] is False


def test_plugin_cannot_fake_the_runner_result(client, runner, plugin):
    runner.lines = [trailer(0), event, trailer(2)]
    run_id = start(client, plugin).json()["id"]
    assert client.get(f"/api/v1/runs/{run_id}").json()["status"] == "FAILED"
    assert [e["valid"] for e in client.get(f"/api/v1/runs/{run_id}/events").json()] == [False, True]


@pytest.mark.parametrize("over", [{"plugin_id": "other.plugin"}, {"plugin_version": "9.9.9"}])
def test_events_claiming_another_plugin_are_invalid(client, runner, plugin, over):
    runner.lines = [lambda b: event(b, **over), trailer(0)]
    run_id = start(client, plugin).json()["id"]
    [e] = client.get(f"/api/v1/runs/{run_id}/events").json()
    assert e["valid"] is False


def test_output_beyond_the_cap_fails_the_run(client, runner, plugin, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "max_events_per_run", 5)
    runner.lines = [event] * 10 + [trailer(0)]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert run["status"] == "FAILED"
    assert run["event_count"] == 5
    assert "too much output" in run["error"].lower()


def test_large_runs_are_stored_quickly(client, runner, plugin):
    import time

    runner.lines = [event] * 20_000 + [trailer(0)]
    t = time.monotonic()
    run_id = start(client, plugin).json()["id"]
    elapsed = time.monotonic() - t
    run = client.get(f"/api/v1/runs/{run_id}").json()
    assert (run["status"], run["event_count"]) == ("SUCCEEDED", 20_000)
    assert elapsed < 30, f"20k events took {elapsed:.1f}s"


def test_single_run_is_a_one_plugin_scan(client, runner, plugin, temporal):
    runner.lines = [event, trailer(0)]
    run = start(client, plugin).json()
    assert run["scan_id"] and temporal.started == [run["scan_id"]]
    scan = client.get(f"/api/v1/scans/{run['scan_id']}").json()
    assert (scan["plugin_ids"], scan["max_depth"], scan["status"]) == ([plugin], 0, "COMPLETED")
    assert len(client.get(f"/api/v1/scans/{run['scan_id']}/runs").json()) == 1  # found assets are not chained


def trailer_with(stderr, code=0):
    return json.dumps({"runner": {"exit_code": code, "timed_out": False, "stderr_tail": stderr}})


def test_stderr_is_kept_when_the_plugin_succeeds(client, runner, plugin):
    runner.lines = [event, trailer_with("[WRN] something the tool wanted a human to see")]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert run["status"] == "SUCCEEDED"
    assert run["stderr"] == "[WRN] something the tool wanted a human to see"


def test_stored_stderr_is_only_the_tail(client, runner, plugin):
    runner.lines = [trailer_with("x" * 9000 + "END")]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert len(run["stderr"]) == 4000 and run["stderr"].endswith("END")


def coverage_log(message):
    def line(body):
        return event(body, type="log", data={"level": "warning", "message": message, "coverage": "incomplete"})

    return line


def test_coverage_warnings_mark_the_run_incomplete(client, runner, plugin):
    runner.lines = [event, coverage_log("597 templates skipped: OAST unavailable"), trailer_with("")]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert run["status"] == "SUCCEEDED"
    assert (run["coverage_incomplete"], run["warnings"]) == (True, ["597 templates skipped: OAST unavailable"])


def test_ordinary_logs_do_not_mark_coverage(client, runner, plugin):
    plain = lambda b: event(b, type="log", data={"level": "warning", "message": "slow host"})  # noqa: E731
    runner.lines = [event, plain, trailer_with("")]
    run = client.get(f"/api/v1/runs/{start(client, plugin).json()['id']}").json()
    assert (run["coverage_incomplete"], run["warnings"]) == (False, [])


@pytest.fixture
def endpoint_plugins(tmp_path, runner, client, admin):
    """An active plugin that takes endpoints, one that does not, and example.com in scope for active scanning."""
    make_plugins(
        tmp_path, runner, {"t.paths": ("safe_active", ["url", "endpoint"]), "t.urls": ("safe_active", ["url"])}
    )
    add_scope(client, "example.com", active=True)
    runner.lines = [trailer(0)]


ENDPOINT = "https://a.example.com/api/v1?id=1#top"


def test_endpoint_in_scope_runs_without_its_query(client, runner, endpoint_plugins):
    r = start(client, "t.paths", ENDPOINT, type="endpoint")
    assert r.status_code == 202, r.text
    assert runner.calls[0]["input"]["target"] == {"type": "endpoint", "value": "https://a.example.com/api/v1"}


@pytest.mark.parametrize("path", ["/api/v1/plugins/t.paths/runs", "/api/v1/scans"])
def test_endpoint_out_of_scope_is_refused(client, runner, temporal, endpoint_plugins, path):
    r = client.post(path, json={"target": {"type": "endpoint", "value": "https://evil-example.com/a.example.com"}})
    assert r.status_code == 403, r.text
    assert "not in scope" in r.json()["detail"]
    assert runner.calls == [] and temporal.started == []


def test_plugin_without_endpoint_still_refuses_it(client, runner, endpoint_plugins):
    r = start(client, "t.urls", ENDPOINT, type="endpoint")
    assert (r.status_code, r.json()["detail"]) == (422, "t.urls does not accept endpoint targets.")
    assert runner.calls == []
