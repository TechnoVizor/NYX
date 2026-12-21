"""Evidence: a plugin run's raw output, kept in MinIO under its sha256 (brief §23), and secret masking for showing it.

Only the API and the worker talk to MinIO. Plugins write to stdout; the runner streams it here; this stores it.
The stored object is the raw output. Secrets are masked when it is shown (brief §24), never on the way in.
"""

import logging
import re
import uuid
from functools import cache
from typing import IO

import urllib3
from minio import Minio
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import settings
from app.findings import mask
from app.models import Evidence, PluginRun, PluginVersion

log = logging.getLogger(__name__)
CONTENT_TYPE = "application/x-ndjson"

# --- masking -------------------------------------------------------------------------------------------------------

_KEY = r"[A-Za-z0-9_.-]*(?:pass(?:word|wd)?|pwd|secret|token|api[_-]?key|private[_-]?key|access[_-]?key|[_-]key)"
_PATTERNS = [
    # A PEM private key, whole.
    (
        re.compile(r"-----BEGIN ([A-Z ]*)PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
        lambda m, mk: f"-----BEGIN {m[1]}PRIVATE KEY----- •••• -----END {m[1]}PRIVATE KEY-----",
    ),
    # NAME=value, NAME: value, "name": "value" where the name says it is a secret (.env files, JSON, headers).
    (
        re.compile(rf"(?i)(?<![A-Za-z0-9_.-])({_KEY}[A-Za-z0-9_.-]*)([\"']?\s*[=:]\s*[\"']?)([^\s\"'&,;\\<>]+)"),
        lambda m, mk: f"{m[1]}{m[2]}{mk(m[3])}",
    ),
    (re.compile(r"(?i)\b(bearer\s+)([A-Za-z0-9._~+/=-]+)"), lambda m, mk: f"{m[1]}{mk(m[2])}"),
    # Token shapes that are secrets wherever they appear.
    (
        re.compile(
            r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b|\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bxox[abpr]-[A-Za-z0-9-]{10,}"
            r"|\bsk-[A-Za-z0-9_-]{20,}"
        ),
        None,
    ),
]


def _full(_value) -> str:
    return "••••"


def mask_secrets(text: str, full: bool = False) -> tuple[str, int]:
    """The text with every secret it recognises masked, and how many it masked. full: no characters of the secret
    are kept (for text that leaves the machine); otherwise the first four stay, as the UI shows them."""
    mk = _full if full else mask
    total = 0
    for pattern, repl in _PATTERNS:
        text, n = pattern.subn(lambda m, repl=repl: repl(m, mk) if repl else mk(m[0]), text)
        total += n
    return text, total


# --- storage -------------------------------------------------------------------------------------------------------


@cache
def _client() -> Minio:
    # Short timeouts and few retries: a scan must not hang on a missing store, it records the gap instead.
    http = urllib3.PoolManager(timeout=urllib3.Timeout(connect=3, read=60), retries=urllib3.Retry(total=2))
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
        http_client=http,
    )


def _ready(c: Minio) -> str:
    if not c.bucket_exists(settings.minio_bucket):
        c.make_bucket(settings.minio_bucket)
    return settings.minio_bucket


def put(key: str, data: IO[bytes], size: int) -> None:
    """Store an object once: the key is its hash, so an existing key already holds these bytes."""
    c = _client()
    bucket = _ready(c)
    if any(o.object_name == key for o in c.list_objects(bucket, prefix=key)):
        return
    c.put_object(bucket, key, data, size, content_type=CONTENT_TYPE)


def get(key: str, limit: int) -> bytes:
    """The object's first `limit` bytes."""
    r = _client().get_object(settings.minio_bucket, key, offset=0, length=limit)
    try:
        return r.read()
    finally:
        r.close()
        r.release_conn()


def object_key(sha: str) -> str:
    return f"sha256/{sha[:2]}/{sha}"


def keep(db: Session, run: PluginRun, version: PluginVersion, blob: IO[bytes], sha: str, size: int, lines: int) -> None:
    """Store a finished run's output and record it. A store that is down costs the evidence, never the run:
    its findings then show as unverified inferences."""
    if not size:
        return
    key = object_key(sha)
    try:
        blob.seek(0)
        put(key, blob, size)
    except Exception as e:  # noqa: BLE001
        log.warning("Evidence for run %s not stored: %s", run.id, e)
        return
    blob.seek(0)
    secrets = any(mask_secrets(line.decode("utf-8", "replace"))[1] for line in blob)
    db.execute(delete(Evidence).where(Evidence.plugin_run_id == run.id))
    db.add(
        Evidence(
            id=uuid.uuid4(),
            scan_id=run.scan_id,
            plugin_run_id=run.id,
            plugin_id=version.plugin_id,
            plugin_version=version.version,
            image_digest=version.digest,
            source_targets=run.targets,
            content_type=CONTENT_TYPE,
            object_key=key,
            sha256=sha,
            size=size,
            redaction_status="secrets_masked" if secrets else "none",
            meta={"lines": lines, "run_status": run.status, "exit_code": run.exit_code, "attempt": run.attempt},
        )
    )
    db.commit()
