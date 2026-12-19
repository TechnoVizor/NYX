import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
import yaml

from app.contract import validate_event

ROOT = Path(__file__).resolve().parents[2] / "plugins"
CASES = {
    "projectdiscovery.subfinder": ({"type": "domain", "value": "example.com"}, {"asset", "relation"}),
    "projectdiscovery.dnsx": ({"type": "domain", "value": "example.com"}, {"asset", "relation"}),
    "projectdiscovery.httpx": ({"type": "domain", "value": "testbed.nyx-lab.test"}, {"asset"}),
    "projectdiscovery.nuclei": ({"type": "url", "value": "http://testbed.nyx-lab.test"}, {"finding"}),
    "projectdiscovery.naabu": ({"type": "domain", "value": "testbed.nyx-lab.test"}, {"asset"}),
    "projectdiscovery.tlsx": ({"type": "domain", "value": "testbed.nyx-lab.test"}, {"asset", "relation"}),
    "projectdiscovery.katana": ({"type": "url", "value": "http://testbed.nyx-lab.test"}, {"asset"}),
    "lc.gau": ({"type": "domain", "value": "example.com"}, {"asset"}),
}


@pytest.mark.parametrize("plugin", sorted(CASES))
def test_adapter_turns_fixture_into_valid_events(plugin):
    target, must_have = CASES[plugin]
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "sdk"),
        "NYX_FIXTURE": str(ROOT / plugin / "fixtures" / "output.jsonl"),
        "NYX_INPUT": json.dumps(
            {
                "run_id": "r1",
                "plugin_id": plugin,
                "plugin_version": "x",
                "target": target,
                "config": {},
                "rate_limit": 10,
            }
        ),
    }
    out = subprocess.run(
        [sys.executable, str(ROOT / plugin / "adapter.py")], env=env, capture_output=True, text=True, check=True
    )
    events = [json.loads(line) for line in out.stdout.splitlines()]
    assert all(validate_event(e) == [] for e in events)
    kinds = Counter(e["type"] for e in events)
    assert must_have <= set(kinds)
    assert kinds["progress"] == 2


def run_adapter(plugin, targets):
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "sdk"),
        "NYX_FIXTURE": str(ROOT / plugin / "fixtures" / "output.jsonl"),
        "NYX_INPUT": json.dumps(
            {
                "run_id": "r1",
                "plugin_id": plugin,
                "plugin_version": "x",
                "targets": targets,
                "target": targets[0],
                "config": {},
                "rate_limit": 10,
            }
        ),
    }
    out = subprocess.run(
        [sys.executable, str(ROOT / plugin / "adapter.py")], env=env, capture_output=True, text=True, check=True
    )
    return [json.loads(line) for line in out.stdout.splitlines()]


# The first target has no record in the fixture: events must name the host they are about, not targets[0].
@pytest.mark.parametrize(
    "plugin,targets,host",
    [
        (
            "projectdiscovery.dnsx",
            [{"type": "domain", "value": "other.example.com"}, {"type": "domain", "value": "example.com"}],
            "example.com",
        ),
        (
            "projectdiscovery.httpx",
            [{"type": "domain", "value": "x.nyx-lab.test"}, {"type": "domain", "value": "testbed.nyx-lab.test"}],
            "testbed.nyx-lab.test",
        ),
    ],
)
def test_list_adapters_name_the_host_per_event(plugin, targets, host):
    events = run_adapter(plugin, targets)
    assets = [e for e in events if e["type"] == "asset"]
    assert assets
    assert all(validate_event(e) == [] for e in events)
    assert {e["target"]["value"] for e in assets} == {host}


def test_subfinder_runs_every_domain_in_the_batch():
    events = run_adapter(
        "projectdiscovery.subfinder",
        [{"type": "domain", "value": "example.org"}, {"type": "domain", "value": "example.com"}],
    )
    relations = [e for e in events if e["type"] == "relation"]
    assert relations
    assert all(validate_event(e) == [] for e in events)
    # The fixture replays once per domain, so every domain in the batch shows up as an event target.
    assert {e["target"]["value"] for e in relations} == {"example.org", "example.com"}


def _nuclei():
    import importlib.util

    sys.path.insert(0, str(ROOT / "sdk"))
    spec = importlib.util.spec_from_file_location("nuclei_adapter", ROOT / "projectdiscovery.nuclei" / "adapter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # main() only runs under __main__
    return mod


@pytest.mark.parametrize(
    "config",
    [{}, {"severity": ["critical"]}, {"exclude_tags": ["cve"]}, {"exclude_tags": ["dos"], "severity": ["info"]}],
)
def test_nuclei_hard_exclusions_survive_any_config(config):
    m = _nuclei()
    cmd = m.command(config, 10)
    tags = cmd[cmd.index("-etags") + 1].split(",")
    assert set(m.HARD_TAGS) <= set(tags)
    assert cmd[cmd.index("-exclude-type") + 1] == ",".join(m.HARD_TYPES)
    assert "-no-interactsh" in cmd and "-duc" in cmd
    assert cmd[cmd.index("-severity") + 1] == ",".join(config.get("severity", ["low", "medium", "high", "critical"]))


def test_nuclei_fixture_maps_fields():
    target = {"type": "url", "value": "http://testbed.nyx-lab.test"}
    nyx_input = {"run_id": "r1", "plugin_id": "projectdiscovery.nuclei", "plugin_version": "x"}
    nyx_input |= {"targets": [target], "target": target, "config": {}, "rate_limit": 10}
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "sdk"),
        "NYX_FIXTURE": str(ROOT / "projectdiscovery.nuclei" / "fixtures" / "output.jsonl"),
        "NYX_INPUT": json.dumps(nyx_input),
    }
    adapter = str(ROOT / "projectdiscovery.nuclei" / "adapter.py")
    out = subprocess.run([sys.executable, adapter], env=env, capture_output=True, text=True, check=True)
    found = [e for e in map(json.loads, out.stdout.splitlines()) if e["type"] == "finding"]
    git = next(e for e in found if e["data"]["template_id"] == "git-config")
    assert git["data"]["matched_at"] == "http://testbed.nyx-lab.test/.git/config"
    assert git["data"]["severity"] == "medium"
    assert git["target"] == target
    full = next(e for e in found if e["data"].get("cve"))
    assert full["data"]["cve"] == ["CVE-2021-41773"] and full["data"]["references"] and full["data"]["curl"]


def assets(events, kind):
    return [e["data"]["value"] for e in events if e["type"] == "asset" and e["data"]["kind"] == kind]


def test_naabu_reports_each_port_once():
    # The fixture has every port twice: naabu repeats them on its verification pass.
    events = run_adapter("projectdiscovery.naabu", [{"type": "domain", "value": "testbed.nyx-lab.test"}])
    assert assets(events, "port") == ["testbed.nyx-lab.test:80", "testbed.nyx-lab.test:443"]


def test_tlsx_certificate_and_its_names():
    events = run_adapter("projectdiscovery.tlsx", [{"type": "domain", "value": "testbed.nyx-lab.test"}])
    assert len(assets(events, "certificate")) == 1
    assert assets(events, "subdomain") == ["admin.nyx-lab.test"]  # the SAN that is not the host itself
    assert not [e for e in events if e["type"] == "finding"]  # Nuclei's ssl templates own certificate findings


def test_katana_endpoints_are_unique_and_on_the_host():
    events = run_adapter("projectdiscovery.katana", [{"type": "url", "value": "http://testbed.nyx-lab.test"}])
    urls = assets(events, "endpoint")
    assert len(urls) == len(set(urls)) >= 3
    assert all(u.startswith("http://testbed.nyx-lab.test") for u in urls)


def test_gau_dedupes_archived_urls():
    events = run_adapter("lc.gau", [{"type": "domain", "value": "example.com"}])
    urls = assets(events, "endpoint")
    assert urls and len(urls) == len(set(urls))
    assert {e["target"]["value"] for e in events if e["type"] == "asset"} == {"example.com"}


# --- coverage: what a tool says on stderr is never thrown away (M1) ---


def test_sdk_passes_tool_stderr_on_even_when_the_tool_succeeds(tmp_path):
    script = tmp_path / "plugin.py"
    script.write_text(
        "import sys\nfrom nyx_plugin import run_tool\n"
        "tool = [sys.executable, '-c', \"import sys; print('{}'); sys.stderr.write('[WRN] 3 checks skipped')\"]\n"
        "seen = []\nlist(run_tool(tool, on_stderr=seen.append))\nprint(seen, file=sys.stderr)\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "sdk"), "NYX_INPUT": "{}"}
    env.pop("NYX_FIXTURE", None)
    out = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, check=True)
    assert "[WRN] 3 checks skipped" in out.stderr  # forwarded, so the runner's stderr tail keeps it
    assert "['[WRN] 3 checks skipped']" in out.stderr  # and handed to the adapter to read


NUCLEI_STDERR = """\
                     __     _
[INF] Current nuclei version: v3.11.1 (unknown) - remove '-duc' flag to enable update checks
[ERR] Could not read nuclei-ignore file: open /tmp/.config/nuclei/.nuclei-ignore: no such file or directory
[WRN] Found 3 templates with runtime error (use -validate flag for further examination)
[WRN] Loading 12 unsigned templates for scan. Use with caution.
[WRN] Found 2 templates loaded with deprecated protocol syntax, update before v3 for continued support.
[WRN] [CVE-2025-4123] Could not execute request for https://a: cause="interactsh client not initialized"
[WRN] [CVE-2024-0001] Could not execute request for https://a: cause="interactsh client not initialized"
[FTL] Could not create runner: boom
[INF] Scan completed in 3s. 0 matches found.
"""


def test_nuclei_reads_coverage_problems_from_stderr():
    lost, other = _nuclei().problems(NUCLEI_STDERR)
    assert lost == [
        "[WRN] Found 3 templates with runtime error (use -validate flag for further examination)",
        "2 template requests did not run: interactsh client not initialized",
        "[FTL] Could not create runner: boom",
    ]  # INF and the harmless missing .nuclei-ignore are not problems
    # Warnings that lose nothing are kept, but do not make the scan PARTIAL (A2).
    assert other == [
        "[WRN] Loading 12 unsigned templates for scan. Use with caution.",
        "[WRN] Found 2 templates loaded with deprecated protocol syntax, update before v3 for continued support.",
    ]


@pytest.mark.parametrize(
    "line,loses",
    [
        ("[WRN] Found 3 templates with syntax error (use -validate flag for further examination)", True),
        ("[WRN] Could not create interactsh client: could not register to servers", True),
        ("[WRN] Could not load template /templates/x.yaml: boom", True),
        ("[ERR] Something new went wrong", True),  # errors always count
        ("[WRN] Executing 12 unsigned templates. Use with caution.", False),
        ("[WRN] Scan results upload to cloud is disabled.", False),
    ],
)
def test_nuclei_warnings_lose_coverage_only_when_checks_are_lost(line, loses):
    lost, other = _nuclei().problems(line + "\n")
    assert (lost, other) == (([line], []) if loses else ([], [line]))


# nuclei 3.11.1 on a real VPS (scan 8a9d0833): a host that times out is dropped at INF level, the rest of the
# templates never run against it, and the scan still says "Scan completed".
UNRESPONSIVE = """\
[INF] Skipped d.example.com:443 from target list as found unresponsive permanently: cause="i/o timeout" address=d.example.com:443 chain="got err while executing https://d.example.com/public/x"
[INF] Skipped d.example.com:443 from target list as found unresponsive permanently: cause="i/o timeout" address=d.example.com:443
[INF] Skipped d.example.com:443 from target list as found unresponsive 30 times
[WRN] [a.example.com] Skipped a.example.com:80 from target list as found unresponsive 30 times
[INF] Skipped d.example.com:4040 from target list as found unresponsive permanently: cause="port closed or filtered" address=d.example.com:4040
[INF] Scan completed in 5m. 6 matches found.
"""  # noqa: E501


def test_nuclei_hosts_it_gave_up_on_are_lost_coverage():
    lost, other = _nuclei().problems(UNRESPONSIVE)
    assert lost == [
        "d.example.com:443 stopped answering (i/o timeout): nuclei skipped the rest of its checks there",
        "a.example.com:80 stopped answering: nuclei skipped the rest of its checks there",
    ]
    assert other == []  # a port only some template tries (4040: Spark) and nothing listens on loses nothing


def test_nuclei_counts_templates_that_need_oast(tmp_path):
    (tmp_path / "http").mkdir()
    (tmp_path / "http" / "oast.yaml").write_text("path: /?u={{interactsh-url}}\n")
    (tmp_path / "http" / "plain.yaml").write_text("path: /.git/config\n")
    (tmp_path / "dast").mkdir()
    (tmp_path / "dast" / "oast.yaml").write_text("path: /?u={{interactsh-url}}\n")  # never runs without -dast
    paths = ["http/oast.yaml", "http/plain.yaml", "http/gone.yaml", "dast/oast.yaml"]
    assert _nuclei().needs_oast(paths, tmp_path) == ["http/oast.yaml"]


def test_nuclei_lists_templates_with_the_scan_filters():
    m = _nuclei()
    cmd = m.command({"severity": ["high"]}, 10)
    tl = m.template_list(cmd)
    assert "-tl" in tl and "-jsonl" not in tl
    assert tl[tl.index("-severity") + 1] == "high" and tl[tl.index("-etags") + 1] == cmd[cmd.index("-etags") + 1]


def test_nuclei_uses_the_stacks_oast_server_when_it_has_one():
    m = _nuclei()
    cmd = m.command({}, 10, oast="http://oast.nyx.internal")
    assert cmd[cmd.index("-iserver") + 1] == "http://oast.nyx.internal"
    assert "-no-interactsh" not in cmd
    assert not m.oast_unavailable(cmd, "[INF] Using Interactsh Server: oast.nyx.internal\n")
    assert "-no-interactsh" in m.command({}, 10) and "-iserver" not in m.command({}, 10)


def test_nuclei_notices_an_oast_server_it_could_not_register_to():
    # Measured on v3.11.1: without -v, a failed registration prints nothing; the OAST templates are skipped silently.
    m = _nuclei()
    assert m.oast_unavailable(m.command({}, 10, oast="http://oast.nyx.internal"), "[INF] Scan completed in 5s.\n")
    assert m.oast_unavailable(m.command({}, 10), "")  # no server at all


def _run_nuclei(tmp_path, targets, records, env=None):
    out = tmp_path / "out.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in records))
    nyx_input = {"run_id": "r1", "plugin_id": "projectdiscovery.nuclei", "plugin_version": "x"}
    nyx_input |= {"targets": targets, "target": targets[0], "config": {}, "rate_limit": 10}
    env = {**os.environ, "PYTHONPATH": str(ROOT / "sdk"), "NYX_FIXTURE": str(out), "NYX_INPUT": json.dumps(nyx_input),
           **(env or {})}  # fmt: skip
    adapter = str(ROOT / "projectdiscovery.nuclei" / "adapter.py")
    done = subprocess.run([sys.executable, adapter], env=env, capture_output=True, text=True, check=True)
    events = [json.loads(line) for line in done.stdout.splitlines()]
    assert all(validate_event(e) == [] for e in events)
    return events


def test_nuclei_says_its_oast_is_internal_only(tmp_path):
    target = {"type": "url", "value": "http://testbed.nyx-lab.test"}
    events = _run_nuclei(tmp_path, [target], [], {"NYX_OAST_SERVER": "http://oast.nyx.internal"})
    logs = [e["data"] for e in events if e["type"] == "log"]
    note = next(d for d in logs if "oast_external_callbacks" in d)
    assert note["oast_external_callbacks"] is False and "coverage" not in note  # a limit to know, not a lost check
    assert not any(d.get("coverage") == "incomplete" for d in logs)


def test_nuclei_findings_on_endpoints_belong_to_their_web_service(tmp_path):
    targets = [  # the endpoint first: a first-match lookup must not pass by luck
        {"type": "endpoint", "value": "https://a.example.com/grafana/"},
        {"type": "url", "value": "https://a.example.com"},
    ]
    rec = {"template-id": "CVE-2025-4123", "info": {"name": "Grafana", "severity": "high"},
           "url": "https://a.example.com/grafana/", "matched-at": "https://a.example.com/grafana/public/x"}  # fmt: skip
    found = [e for e in _run_nuclei(tmp_path, targets, [rec]) if e["type"] == "finding"]
    assert found[0]["target"] == {"type": "url", "value": "https://a.example.com"}
    assert found[0]["data"]["matched_at"] == "https://a.example.com/grafana/public/x"
    # alone in its batch, an endpoint falls back to its origin
    found = [e for e in _run_nuclei(tmp_path, targets[:1], [rec]) if e["type"] == "finding"]
    assert found[0]["target"] == {"type": "url", "value": "https://a.example.com"}


def test_nuclei_findings_keep_a_web_service_with_a_path(tmp_path):
    """httpx names the service https://h/app (its asset), so findings on it and under it link there, not to https://h."""
    targets = [
        {"type": "endpoint", "value": "https://a.example.com/app/admin/"},
        {"type": "url", "value": "https://a.example.com/app"},
    ]
    recs = [
        {"template-id": "t1", "info": {"severity": "low"}, "url": "https://a.example.com/app"},
        {"template-id": "t2", "info": {"severity": "low"}, "url": "https://a.example.com/app/admin/"},
    ]
    found = [e for e in _run_nuclei(tmp_path, targets, recs) if e["type"] == "finding"]
    assert [f["target"]["value"] for f in found] == ["https://a.example.com/app"] * 2


def test_nuclei_is_not_silent_so_warnings_reach_stderr():
    assert "-silent" not in _nuclei().command({}, 10)


def test_nuclei_reports_lost_coverage_as_events(tmp_path):
    err = tmp_path / "stderr.txt"
    err.write_text(NUCLEI_STDERR)
    target = {"type": "url", "value": "http://testbed.nyx-lab.test"}
    nyx_input = {"run_id": "r1", "plugin_id": "projectdiscovery.nuclei", "plugin_version": "x"}
    nyx_input |= {"targets": [target], "target": target, "config": {}, "rate_limit": 10}
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "sdk"),
        "NYX_FIXTURE": str(ROOT / "projectdiscovery.nuclei" / "fixtures" / "output.jsonl"),
        "NYX_FIXTURE_STDERR": str(err),
        "NYX_INPUT": json.dumps(nyx_input),
    }
    adapter = str(ROOT / "projectdiscovery.nuclei" / "adapter.py")
    out = subprocess.run([sys.executable, adapter], env=env, capture_output=True, text=True, check=True)
    events = [json.loads(line) for line in out.stdout.splitlines()]
    assert all(validate_event(e) == [] for e in events)
    lost = [e["data"] for e in events if e["type"] == "log" and e["data"].get("coverage") == "incomplete"]
    assert [d["message"] for d in lost] == _nuclei().problems(NUCLEI_STDERR)[0]
    assert all(d["level"] == "warning" for d in lost)
    kept = [e["data"] for e in events if e["type"] == "log" and "coverage" not in e["data"]]
    assert [d["message"] for d in kept if d["level"] == "warning"] == _nuclei().problems(NUCLEI_STDERR)[1]
    assert "[WRN] Found 3 templates" in out.stderr  # still forwarded raw for the run's stderr


def test_httpx_passes_on_where_a_redirect_goes(tmp_path):
    rec = {"url": "http://testbed.nyx-lab.test", "input": "testbed.nyx-lab.test", "status_code": 308,
           "location": "https://testbed.nyx-lab.test/"}  # fmt: skip
    out = tmp_path / "out.jsonl"
    out.write_text(json.dumps(rec) + "\n")
    target = {"type": "domain", "value": "testbed.nyx-lab.test"}
    nyx_input = {"run_id": "r1", "plugin_id": "projectdiscovery.httpx", "plugin_version": "x", "targets": [target],
                 "target": target, "config": {}, "rate_limit": 10}  # fmt: skip
    env = {**os.environ, "PYTHONPATH": str(ROOT / "sdk"), "NYX_FIXTURE": str(out), "NYX_INPUT": json.dumps(nyx_input)}
    adapter = str(ROOT / "projectdiscovery.httpx" / "adapter.py")
    done = subprocess.run([sys.executable, adapter], env=env, capture_output=True, text=True, check=True)
    (svc,) = [json.loads(x) for x in done.stdout.splitlines() if '"asset"' in x]
    assert (svc["data"]["status_code"], svc["data"]["location"]) == (308, "https://testbed.nyx-lab.test/")
    assert "-location" in (ROOT / "projectdiscovery.httpx" / "adapter.py").read_text()


# --- nuclei shards: disjoint template sets that together are the whole run ---


def test_nuclei_shards_split_the_templates_and_the_last_takes_the_rest():
    m = _nuclei()
    n = len(m.SHARDS)
    assert n == yaml.safe_load((ROOT / "projectdiscovery.nuclei" / "plugin.yaml").read_text())["limits"]["shards"]
    whole = m.command({}, 10)
    assert whole[whole.index("-t") + 1] == "/templates"
    named = []
    for i in range(n):
        cmd = m.command({}, 10, shard={"index": i, "of": n})
        ts = [cmd[j + 1] for j, c in enumerate(cmd) if c == "-t"]
        ets = [cmd[j + 1] for j, c in enumerate(cmd) if c == "-et"]
        if i < n - 1:
            assert ets == [] and ts == [f"/templates/{d}" for d in m.SHARDS[i]]
            named += ts
        else:  # the rest: everything, minus what the other shards run
            assert ts == ["/templates"] and sorted(ets) == sorted(named)
        assert set(m.HARD_TAGS) <= set(cmd[cmd.index("-etags") + 1].split(","))  # every shard keeps the rules
    assert len(named) == len(set(named))  # no template directory in two shards


def test_nuclei_refuses_a_shard_count_it_does_not_know():
    with pytest.raises(SystemExit):
        _nuclei().command({}, 10, shard={"index": 0, "of": 7})


# --- nuclei: a host it dropped as unresponsive gets one more, slower pass before it counts as lost ---

DROPPED = '[INF] Skipped d.example.com:443 from target list as found unresponsive permanently: cause="i/o timeout"\n'


def _drive_nuclei(monkeypatch, targets, stderrs, rate=80, dead=()):
    """main() in-process with a fake nuclei: one stderr per call, records every command and stdin."""
    m = _nuclei()
    calls, events = [], []

    def fake_run_tool(cmd, stdin=None, on_stderr=None):
        calls.append((cmd, stdin))
        on_stderr(stderrs[len(calls) - 1])
        return iter(())

    monkeypatch.setattr(m, "run_tool", fake_run_tool)
    monkeypatch.setattr(m, "emit", lambda type, data, target=None: events.append((type, data)))
    monkeypatch.setattr(m, "log", lambda message, level="info": events.append(("log", {"message": message})))
    monkeypatch.setattr(m, "progress", lambda percent: None)
    monkeypatch.setattr(m, "oast_skipped", lambda cmd: [])
    monkeypatch.setattr(m, "RETRY_PAUSE", 0)
    monkeypatch.setattr(m, "answers", lambda host_port: host_port not in dead)
    monkeypatch.setattr(m, "TARGETS", targets)
    monkeypatch.setattr(m, "INPUT", {"rate_limit": rate, "targets": targets})
    monkeypatch.setattr(m, "CONFIG", {})
    monkeypatch.setenv("NYX_OAST_SERVER", "")
    m.main()
    lost = [d["message"] for t, d in events if t == "log" and d.get("coverage") == "incomplete"]
    return calls, lost, events


TWO_HOSTS = [{"type": "url", "value": "https://d.example.com"}, {"type": "url", "value": "https://e.example.com"},
             {"type": "endpoint", "value": "https://d.example.com/app/"}]  # fmt: skip


def test_nuclei_retries_a_dropped_host_slower_and_it_is_not_lost_when_it_answers(monkeypatch):
    calls, lost, events = _drive_nuclei(monkeypatch, TWO_HOSTS, [DROPPED, "[INF] Scan completed in 3s.\n"])
    assert len(calls) == 2
    (first, _), (again, stdin) = calls
    assert first[first.index("-rl") + 1] == "80"
    assert int(again[again.index("-rl") + 1]) < 80  # slower
    assert stdin.split() == ["https://d.example.com", "https://d.example.com/app/"]  # only that host's targets
    assert lost == []
    said = [d["message"] for t, d in events if t == "log"]
    assert any("d.example.com:443" in s and "again" in s for s in said)  # the retry is on record


def test_nuclei_host_dropped_again_is_lost(monkeypatch):
    calls, lost, _ = _drive_nuclei(monkeypatch, TWO_HOSTS, [DROPPED, DROPPED])
    assert len(calls) == 2  # once more, not forever
    assert lost == ["d.example.com:443 stopped answering (i/o timeout): nuclei skipped the rest of its checks there"]


def test_nuclei_does_not_retry_a_closed_template_port(monkeypatch):
    closed = '[INF] Skipped d.example.com:4040 from target list as found unresponsive permanently: cause="port closed or filtered"\n'  # noqa: E501
    calls, lost, _ = _drive_nuclei(monkeypatch, TWO_HOSTS, [closed])
    assert len(calls) == 1 and lost == []


def test_nuclei_drops_a_host_only_after_many_errors():
    """nuclei's default (30 errors per host, never reset) dropped a live server after 0.2% timeouts in a long run."""
    cmd = _nuclei().command({}, 10)
    assert int(cmd[cmd.index("-mhe") + 1]) >= 150


def test_nuclei_a_port_only_a_template_tries_is_not_lost_whatever_nuclei_says(monkeypatch):
    """A template's own port that times out instead of refusing (nuclei 3.11.1 then names no "port closed" cause)."""
    other_port = (
        "[INF] Skipped d.example.com:5814 from target list as found unresponsive permanently: GET "
        'https://d.example.com:5814/autopass giving up after 2 attempts: Get "https://d.example.com:5814/autopass": '
        "context deadline exceeded (Client.Timeout exceeded while awaiting headers)\n"
    )
    calls, lost, _ = _drive_nuclei(monkeypatch, TWO_HOSTS, [other_port])
    assert len(calls) == 1 and lost == []


def test_nuclei_retry_does_not_drop_the_host_again(monkeypatch):
    """nuclei 3.11.1 drops a live host "permanently" after a burst of timeouts from one template (CVE-2021-43798:
    50 threads of raw requests) long before -mhe errors; the retry runs every check, so it must not drop it."""
    calls, _, _ = _drive_nuclei(monkeypatch, TWO_HOSTS, [DROPPED, "[INF] Scan completed in 3s.\n"])
    (first, _), (again, _) = calls
    assert "-mhe" in first and "-nmhe" not in first  # a dead host still leaves the first pass quickly
    assert "-nmhe" in again and "-mhe" not in again


def test_nuclei_does_not_retry_a_host_that_does_not_answer(monkeypatch):
    calls, lost, _ = _drive_nuclei(monkeypatch, TWO_HOSTS, [DROPPED], dead={"d.example.com:443"})
    assert len(calls) == 1  # without errors a retry on a dead host would wait out every template
    assert lost == ["d.example.com:443 stopped answering (i/o timeout): nuclei skipped the rest of its checks there"]
