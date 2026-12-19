"""NYX plugin SDK. One file, stdlib only, copied into every plugin image.

The platform passes the run input as JSON in NYX_INPUT. A plugin writes one event per line to stdout
(see plugins/schemas/event.schema.json) and anything for humans to stderr. With NYX_FIXTURE set,
run_tool() replays a recorded tool output instead of running the tool, so adapters are testable offline.
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

INPUT: dict = json.loads(os.environ.get("NYX_INPUT", "{}"))
# A batch arrives in "targets"; "target" (the first one) stays so single-target adapters keep working.
TARGETS: list[dict] = INPUT.get("targets") or ([INPUT["target"]] if "target" in INPUT else [])
# Per-plugin settings chosen for this scan, already validated against the manifest's config_schema.
CONFIG: dict = INPUT.get("config") or {}


def emit(type: str, data: dict, target: dict | None = None, confidence: float | None = None) -> None:
    event = {
        "event_version": "1",
        "type": type,
        "plugin_run_id": INPUT.get("run_id", ""),
        "plugin_id": INPUT.get("plugin_id", ""),
        "plugin_version": INPUT.get("plugin_version", ""),
        "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "target": target or INPUT.get("target", {}),
        "data": data,
    }
    if confidence is not None:
        event["confidence"] = confidence
    print(json.dumps(event, separators=(",", ":")), flush=True)


def log(message: str, level: str = "info") -> None:
    emit("log", {"level": level, "message": message})


def progress(percent: int) -> None:
    emit("progress", {"percent": max(0, min(100, int(percent)))})


def run_tool(
    cmd: list[str], stdin: str | None = None, on_stderr: Callable[[str], None] | None = None
) -> Iterator[dict]:
    """Yield each JSON line the tool prints. Non-JSON lines become warnings. A failing tool exits the plugin.

    The tool's stderr is always passed on to the plugin's own stderr (the runner keeps its tail), success or not:
    a tool that skipped checks often says so only there. on_stderr gets the whole of it to read.
    """
    fixture = os.environ.get("NYX_FIXTURE")
    if fixture:
        with open(fixture, encoding="utf-8") as f:
            yield from _parse(f.read().splitlines())
        if err_fixture := os.environ.get("NYX_FIXTURE_STDERR"):
            with open(err_fixture, encoding="utf-8") as f:
                _stderr(f.read(), on_stderr)
        return
    # Stream stdout so events reach the platform while the tool is still working. stderr goes to a file in /tmp
    # (the only writable place in the sandbox) so a chatty tool cannot block on a full pipe.
    with tempfile.TemporaryFile("w+") as err:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=err,
            text=True,
        )
        if stdin is not None:
            proc.stdin.write(stdin)
            proc.stdin.close()
        yield from _parse(proc.stdout)
        code = proc.wait()
        err.seek(0)
        _stderr(err.read(), on_stderr)
        if code != 0:
            raise SystemExit(code)


def _stderr(text: str, on_stderr: Callable[[str], None] | None) -> None:
    if text:
        print(text[-4000:], file=sys.stderr, flush=True)
    if on_stderr is not None:
        on_stderr(text)


def _parse(lines) -> Iterator[dict]:
    for line in lines:
        if not line.strip():
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            log(f"Skipped a line the tool printed that is not JSON: {line.strip()[:200]}", "warning")


def resolvers() -> str:
    """The sandbox's own DNS servers (Docker's), comma-separated, or "" if there are none.

    Tools that bring a built-in list of public resolvers cannot reach them from a target_scope sandbox; these can.
    """
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as f:
            return ",".join(p[1] for p in (line.split() for line in f) if len(p) > 1 and p[0] == "nameserver")
    except OSError:
        return ""


def resolvable(hosts: list[str]) -> list[str]:
    """The hosts that resolve, in order. Replaying a fixture has no network, so every host counts as resolvable."""
    if os.environ.get("NYX_FIXTURE"):
        return list(hosts)
    out = []
    for host in hosts:
        try:
            socket.getaddrinfo(host.strip("[]"), None)
            out.append(host)
        except OSError:
            continue
    return out
