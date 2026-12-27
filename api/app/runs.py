"""Running one plugin against one target: gate, hand-off to the runner, event intake."""

import hashlib
import json
import logging
import tempfile
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic

from sqlalchemy import delete

from app import evidence
from app.budget import BUDGET, target_ips
from app.config import settings
from app.contract import validate_event
from app.db import SessionLocal
from app.models import Evidence, PluginEvent, PluginRun, PluginVersion, Scan
from app.runner import RunnerClient, RunnerError
from app.scans import harvest

FINAL = ("SUCCEEDED", "FAILED", "TIMED_OUT")
log = logging.getLogger("nyx.runs")


def _now():
    return datetime.now(UTC)


class _TooMuchOutput(Exception):
    pass


MAX_STDERR = 4000  # the tail is what explains a failure; a chatty plugin must not grow the row without end
MAX_WARNINGS = 50


def _coverage_lost(payload: dict) -> bool:
    data = payload.get("data")
    return payload.get("type") == "log" and isinstance(data, dict) and data.get("coverage") == "incomplete"


def _parse(line: str) -> dict | None:
    try:
        doc = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


def _scrub(value):
    """Postgres JSONB refuses NUL characters; drop them rather than lose the event."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, dict):
        return {_scrub(k): _scrub(v) for k, v in value.items()}
    return value


def execute_run(run_id: uuid.UUID, runner: RunnerClient, cancelled: Callable[[], bool] = lambda: False) -> None:
    with SessionLocal() as db:
        run = db.get(PluginRun, run_id)
        version = db.get(PluginVersion, run.plugin_version_id)
        m = version.manifest
        # Only plugins that reach the targets themselves load them; passive ones ask third parties.
        ips = target_ips(run.targets) if m["permissions"].get("network") == "target_scope" else []
        # Plugins that find targets go first: what they find is what the scanners wait for.
        rate = BUDGET.acquire(ips, m["limits"]["default_rate_limit"], cancelled, first="asset" in m["io"]["produces"])
        log.info("run %s %s: %s req/s on %s (%s)", run.id, version.plugin_id, rate, ips, dict(BUDGET.used))
        if rate is None:
            run.status, run.error, run.finished_at = "CANCELLED", "Cancelled before it started.", _now()
            db.commit()
            return
        try:
            _execute(db, run, version, runner, cancelled, rate)
        finally:
            BUDGET.release(ips, rate)


def _execute(db, run: PluginRun, version: PluginVersion, runner: RunnerClient, cancelled, rate: int) -> None:
    m = version.manifest
    run_id = run.id
    if run.attempt > 0:
        # A previous attempt died mid-stream: its events are partial and its container may still be running.
        db.execute(delete(PluginEvent).where(PluginEvent.run_id == run.id))
        db.execute(delete(Evidence).where(Evidence.plugin_run_id == run.id))
        runner.cancel(str(run.id))
    run.attempt += 1
    run.status, run.started_at, run.error, run.exit_code = "RUNNING", _now(), None, None
    run.stderr, run.warnings = None, []
    db.commit()
    body = {
        "image": version.image,
        "digest": version.digest,
        "resources": m["resources"],
        "permissions": m["permissions"],
        "input": {
            "run_id": str(run.id),
            "plugin_id": version.plugin_id,
            "plugin_version": version.version,
            "targets": run.targets,
            "target": run.targets[0],  # single-target adapters read this one
            "config": (db.get(Scan, run.scan_id).plugin_config if run.scan_id else {}).get(version.plugin_id, {}),
            "rate_limit": rate,
        },
    }
    if run.shard is not None:  # one slice of the plugin's checks; the adapter knows which (plugin.yaml shards)
        body["input"]["shard"] = {"index": run.shard, "of": m["limits"].get("shards", 1)}
    expected = (str(run.id), version.plugin_id, version.version)
    seq, last_commit, pending = (
        0,
        monotonic(),
        None,
    )  # pending: a {"runner": ...} line, trusted only if it is the last
    # The raw output, line for line as stored: line N of the evidence object is event N.
    blob, digest, size = tempfile.SpooledTemporaryFile(max_size=8 << 20), hashlib.sha256(), 0

    def store(line: str, doc: dict | None, valid: bool) -> None:
        nonlocal seq, last_commit, size
        if seq >= settings.max_events_per_run:
            raise _TooMuchOutput
        seq += 1
        raw = (line + "\n").encode("utf-8", "replace")
        blob.write(raw)
        digest.update(raw)
        size += len(raw)
        payload = _scrub(doc) if doc is not None else {"raw": line[:4000].replace("\x00", "")}
        if valid and len(warnings) < MAX_WARNINGS and _coverage_lost(payload):
            warnings.append(str(payload["data"]["message"])[:1000])
        db.add(
            PluginEvent(
                run_id=run.id, seq=seq, type=str(payload.get("type", "invalid"))[:16], payload=payload, valid=valid
            )
        )
        # Batch commits: one per line made a 44k-line Subfinder run outlast its own timeout.
        if seq % 500 == 0 or monotonic() - last_commit > 1:
            run.event_count = seq
            db.commit()
            last_commit = monotonic()

    warnings: list[str] = []
    retry = None
    lines = runner.run(body)
    try:
        for line in lines:
            if not line.strip():
                continue
            doc = _parse(line)
            if pending is not None:
                store(*pending, valid=False)  # a result line followed by more output was not the runner's
                pending = None
            if doc is not None and set(doc) == {"runner"}:
                pending = (line, doc)
                continue
            ok = doc is not None and not validate_event(doc)
            ok = ok and (doc.get("plugin_run_id"), doc.get("plugin_id"), doc.get("plugin_version")) == expected
            store(line, doc, ok)
        trailer = pending[1]["runner"] if pending and isinstance(pending[1]["runner"], dict) else None
    except RunnerError as e:
        retry = e  # infrastructure, not the plugin: the caller (Temporal) retries the whole batch
    except _TooMuchOutput:
        run.status, run.error = "FAILED", f"Too much output: stopped after {seq} events."
    except Exception:  # noqa: BLE001  never leave a run RUNNING because one line could not be stored
        db.rollback()
        run = db.get(PluginRun, run_id)
        run.status, run.error = "FAILED", "Could not store the plugin's output."
    else:
        if trailer is None:
            run.status, run.error = "FAILED", "Runner ended without a result."
        else:
            run.exit_code = trailer.get("exit_code")
            run.stderr = (str(trailer.get("stderr_tail") or "")[-MAX_STDERR:].replace("\x00", "")) or None
            if trailer.get("timed_out"):
                run.status, run.error = "TIMED_OUT", "Stopped at the plugin's time limit."
            elif run.exit_code == 0:
                run.status = "SUCCEEDED"
            else:
                run.status, run.error = (
                    "FAILED",
                    (trailer.get("stderr_tail") or f"Exit code {run.exit_code}.")[-4000:],
                )
    finally:
        close = getattr(lines, "close", None)
        if close:
            close()
    run.event_count = db.query(PluginEvent).filter(PluginEvent.run_id == run.id).count()
    run.warnings = warnings
    if retry is not None:
        run.status, run.error, run.started_at = "PENDING", str(retry), None
        db.commit()
        raise retry
    if cancelled():
        run.status, run.error = "CANCELLED", "Cancelled."
    run.finished_at = _now()
    db.commit()
    with blob:
        evidence.keep(db, run, version, blob, digest.hexdigest(), size, seq)
    if run.scan_id is not None:
        harvest(db, run)
