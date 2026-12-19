"""Scans: which targets get which plugins, what a finished batch adds, and how a scan ends.

Plain functions over a Session. The Temporal activities (app/activities.py) are thin wrappers around them.
"""

import uuid
from collections import Counter
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.findings import index
from app.models import SCAN_FINAL, Plugin, PluginEvent, PluginRun, PluginVersion, Scan, ScanTarget, ScopeTarget
from app.registry import installed_plugins
from app.scope import find_entry, normalized_target, parse_target, refusal

# Asset kinds that are themselves something to scan, and the target type they become. Data types, not tools.
# An open port becomes a service target (host:port): only plugins that probe services take it, so web plugins see a
# port only after something confirmed HTTP on it.
# A crawled or archived endpoint becomes the directories on its path (M8): path-based checks start from a base path
# (an app mounted under /grafana/), while the file and its query add nothing without fuzzing, which is not run.
ASSET_TARGET = {
    "subdomain": "domain",
    "domain": "domain",
    "ip": "ip",
    "http_service": "url",
    "port": "service",
    "endpoint": "endpoint",
}
MAX_VALUE = 2000  # scan_targets.value
# Each directory is one more full nuclei pass over its host: measured on the lab stand (rate limit 150, nuclei
# 3.11.1, default severities) a URL alone took 112 s and the next two directories 195 s more, ~65-100 s each. A
# nuclei run stops at 1800 s, so few, shallow first (the app's base path), per host across the scan.
# ponytail: fixed cap; a per-plugin batch size or time budget if hosts with real apps under prefixes need more.
MAX_ENDPOINT_DIRS = 3


def _now():
    return datetime.now(UTC)


def _host(target: dict) -> str | None:
    try:
        return str(parse_target(target["type"], target["value"])[1])
    except (KeyError, TypeError, ValueError):
        return None


def _dirs(url: str) -> list[str]:
    """https://h/a/b/c.js -> https://h/a/, https://h/a/b/. The root is the web service itself and is left out."""
    parts = urlsplit(url)
    out, path = [], "/"
    for seg in parts.path.split("/")[1:-1]:
        if not seg:
            break
        path += seg + "/"
        out.append(urlunsplit((parts.scheme, parts.netloc, path, "", "")))
    return out


# Ports where something other than HTTP or TLS answers: httpx (S6) only spends a slot finding nothing there.
# ponytail: a fixed list of well-known ports; a service probe (nmap -sV, fingerprintx) if odd ports matter.
NOT_WEB = {21, 22, 23, 25, 53, 110, 111, 135, 139, 143, 445, 1433, 1521, 3306, 3389, 5432, 5900, 6379, 11211, 27017}


def _same_url(url: str) -> tuple:
    """What makes two URLs the same page: https://h:443/ and https://h are one."""
    parts = urlsplit(url)
    try:
        port = parts.port or {"http": 80, "https": 443}.get(parts.scheme.lower())
    except ValueError:
        port = None
    return parts.scheme.lower(), (parts.hostname or "").lower(), port, parts.path.rstrip("/"), parts.query


def _past_redirect(url: str, data: dict, known: set[tuple]) -> str | None:
    """The URL web plugins should scan for this http_service (S3), None when there is nothing new behind it.

    http answering 3xx to its own https: the https one (the same page, known or new). A 301 to a URL the scan
    already has: nothing. Every other redirect (another path, an unknown host) stays: it may be the only way in (M2).
    """
    status, location = data.get("status_code"), data.get("location")
    if not isinstance(status, int) or not 300 <= status < 400 or not isinstance(location, str) or not location:
        return url
    target = urljoin(url, location)
    here, there = _same_url(url), _same_url(target)
    if (here[0], there[0]) == ("http", "https") and here[1] == there[1] and here[3:] == there[3:]:
        parts = urlsplit(target)
        return urlunsplit(("https", parts.netloc, "" if parts.path == "/" else parts.path, parts.query, ""))
    if status == 301 and there in known:
        return None
    return url


def harvest(db: Session, run: PluginRun) -> int:
    """Turn a finished batch's valid asset events into the scan's next targets. Returns how many were new."""
    scan = db.get(Scan, run.scan_id)
    known = {
        (t, v): d
        for t, v, d in db.execute(
            select(ScanTarget.type, ScanTarget.value, ScanTarget.depth).where(ScanTarget.scan_id == scan.id)
        )
    }
    # Depth counts new hosts. The same host seen again as a port or a URL (naabu -> httpx) stays at its host's
    # depth, so the https URL of a subdomain is scanned like the subdomain itself (M2). Every step to another host
    # still costs a level, so max_depth bounds the scan as before.
    batch_depth = max((known.get((t["type"], t["value"]), 0) for t in run.targets), default=0)
    entries = db.scalars(select(ScopeTarget)).all()
    room = scan.max_targets - len(known)
    new: dict[tuple[str, str], dict] = {}
    payloads = db.scalars(
        select(PluginEvent.payload).where(
            PluginEvent.run_id == run.id, PluginEvent.type == "asset", PluginEvent.valid.is_(True)
        )
    )
    found: list[tuple[dict, int]] = []  # (target, depth) in event order
    known_urls = {_same_url(v) for t, v in known if t == "url"}
    for payload in payloads:
        data = payload.get("data") or {}
        kind = ASSET_TARGET.get(data.get("kind"))
        if kind is None:
            continue
        value = str(data.get("value", ""))
        if kind == "url":
            value = _past_redirect(value, data, known_urls)
            if value is None:
                continue
        source = payload.get("target") if isinstance(payload.get("target"), dict) else {}
        source_depth = known.get((source.get("type"), source.get("value")), batch_depth)
        for v in _dirs(value) if kind == "endpoint" else [value]:
            try:
                t = normalized_target(kind, v)
            except ValueError:
                continue
            if kind == "service" and int(t["value"].rsplit(":", 1)[1]) in NOT_WEB:
                continue
            host = _host(source)
            found.append((t, source_depth if host is not None and host == _host(t) else source_depth + 1))
    # Endpoint directories, shallow first and capped per host across the scan's batches.
    per_host = Counter(_host({"type": t, "value": v}) for t, v in known if t == "endpoint")
    others = [f for f in found if f[0]["type"] != "endpoint"]
    dirs = sorted((f for f in found if f[0]["type"] == "endpoint"), key=lambda f: (f[0]["value"].count("/"), f[1]))
    for t, depth in others + dirs:
        key = (t["type"], t["value"])
        if key in known or key in new or len(key[1]) > MAX_VALUE:
            continue
        if t["type"] == "endpoint":
            host = _host(t)
            if per_host[host] >= MAX_ENDPOINT_DIRS:
                continue
            per_host[host] += 1
        if len(new) >= room:
            scan.error = f"Stopped at {scan.max_targets} targets."
            break
        entry = find_entry(key[0], key[1], entries)
        new[key] = {
            "scan_id": scan.id,
            "type": key[0],
            "value": key[1],
            "depth": depth,
            "source_run_id": run.id,
            "in_scope": entry is not None,
            "refusal": None if entry else f"{key[1]} is not in scope.",
        }
    if new:
        # Two batches of one scan can find the same host at the same moment: the second insert just skips it.
        db.execute(insert(ScanTarget).values(list(new.values())).on_conflict_do_nothing())
    index(db, run)
    db.commit()
    return len(new)


BATCH = 500


def plan(db: Session, scan_id: uuid.UUID) -> list[str]:
    """Hand every new in-scope target to every selected plugin that takes it; return all PENDING run ids.

    Returning all PENDING runs (not only new ones) makes a retry after a lost reply harmless: the workflow
    skips the ids it already started. The scan row is locked for the whole plan, so an abandoned plan that
    outlives a cancel waits for finalize and then sees the final status instead of adding runs nobody closes.
    """
    scan = db.scalar(select(Scan).where(Scan.id == scan_id).with_for_update())
    if scan.status not in SCAN_FINAL:
        entries = db.scalars(select(ScopeTarget)).all()
        plugins = [
            (p, v)
            for p, v, i in db.execute(installed_plugins().where(Plugin.id.in_(scan.plugin_ids))).all()
            if i.enabled and v.digest
        ]
        rows = db.execute(
            select(ScanTarget, PluginVersion.plugin_id)
            .outerjoin(PluginRun, PluginRun.id == ScanTarget.source_run_id)
            .outerjoin(PluginVersion, PluginVersion.id == PluginRun.plugin_version_id)
            .where(
                ScanTarget.scan_id == scan.id,
                ScanTarget.in_scope.is_(True),
                ScanTarget.routed_at.is_(None),
                ScanTarget.depth < scan.max_depth,
            )
            .order_by(ScanTarget.created_at, ScanTarget.type, ScanTarget.value)
        ).all()
        batches: dict[uuid.UUID, list[dict]] = {}
        for target, source_plugin in rows:
            entry = find_entry(target.type, target.value, entries)
            for p, v in plugins:
                if target.type not in v.manifest["io"]["accepts"] or p.id == source_plugin:
                    continue  # never feed a plugin its own output
                if refusal(p.risk_level, target.value, entry):
                    continue
                batches.setdefault(v.id, []).append({"type": target.type, "value": target.value})
            target.routed_at = _now()
        shards = {v.id: v.manifest["limits"].get("shards", 1) for _, v in plugins}
        for version_id, targets in batches.items():
            for i in range(0, len(targets), BATCH):
                # A sharded plugin (nuclei) gets one run per slice of its checks, on the same targets, in parallel.
                for shard in range(shards[version_id]) if shards[version_id] > 1 else [None]:
                    db.add(
                        PluginRun(
                            plugin_version_id=version_id,
                            scan_id=scan.id,
                            targets=targets[i : i + BATCH],
                            status="PENDING",
                            attempt=0,
                            requested_by=scan.requested_by,
                            event_count=0,
                            shard=shard,
                        )
                    )
        db.commit()
    return [
        str(i)
        for i in db.scalars(
            select(PluginRun.id)
            .where(PluginRun.scan_id == scan_id, PluginRun.status == "PENDING")
            .order_by(PluginRun.created_at, PluginRun.id)
        )
    ]


def set_status(db: Session, scan_id: uuid.UUID, status: str) -> None:
    """One conditional UPDATE: a set_status abandoned by a cancel can never reopen a finished scan."""
    values = {"status": status}
    if status == "RUNNING":
        values["started_at"] = func.coalesce(Scan.started_at, func.now())
    db.execute(update(Scan).where(Scan.id == scan_id, Scan.status.not_in(SCAN_FINAL)).values(**values))
    db.commit()


def finalize(db: Session, scan_id: uuid.UUID, cancelled: bool) -> str:
    scan = db.scalar(select(Scan).where(Scan.id == scan_id).with_for_update())  # waits out a running plan
    db.execute(
        update(PluginRun)
        .where(PluginRun.scan_id == scan_id, PluginRun.status == "PENDING")
        .values(status="CANCELLED", error="Cancelled before it started.", finished_at=_now())
    )
    statuses = list(db.scalars(select(PluginRun.status).where(PluginRun.scan_id == scan_id)))
    if cancelled:
        status = "CANCELLED"
    elif not statuses:
        status, scan.error = "FAILED", "No selected plugin accepts this target."
    elif "SUCCEEDED" not in statuses:
        status, scan.error = "FAILED", scan.error or "No plugin run succeeded."
    elif scan.error or set(statuses) - {"SUCCEEDED"}:
        status = "PARTIAL"
    elif lost := db.scalar(
        select(func.count()).where(PluginRun.scan_id == scan_id, func.jsonb_array_length(PluginRun.warnings) > 0)
    ):
        # Every run succeeded, but some skipped checks: green would claim coverage the scan does not have.
        status, scan.error = "PARTIAL", f"Coverage incomplete: {lost} plugin runs reported checks they could not run."
    else:
        status = "COMPLETED"
    scan.status, scan.finished_at = status, _now()
    db.commit()
    return status


def mark_failed(db: Session, run_id: uuid.UUID, message: str) -> None:
    run = db.get(PluginRun, run_id)
    run.status, run.error, run.finished_at = "FAILED", message[-4000:], _now()
    db.commit()


def create_scan(
    db: Session,
    root: dict,
    plugin_ids: list[str],
    max_depth: int,
    user_id,
    plugin_config: dict | None = None,
    profile_id: uuid.UUID | None = None,
) -> Scan:
    scan = Scan(
        root_target=root,
        plugin_ids=plugin_ids,
        max_depth=max_depth,
        status="CREATED",
        requested_by=user_id,
        plugin_config=plugin_config or {},
        profile_id=profile_id,
    )
    db.add(scan)
    db.flush()
    db.add(ScanTarget(scan_id=scan.id, type=root["type"], value=root["value"], depth=0, in_scope=True))
    db.flush()
    return scan


def fail_start(db: Session, scan_id: uuid.UUID) -> None:
    db.execute(
        update(PluginRun)
        .where(PluginRun.scan_id == scan_id, PluginRun.status == "PENDING")
        .values(status="FAILED", error="Scan engine unavailable.", finished_at=_now())
    )
    scan = db.get(Scan, scan_id)
    scan.status, scan.error, scan.finished_at = "FAILED", "Scan engine unavailable.", _now()
    db.commit()
