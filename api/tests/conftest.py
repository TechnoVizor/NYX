import os

from sqlalchemy import create_engine, make_url, text

# Tests truncate tables, so they get their own database next to the real one: nyx -> nyx_test.
_url = make_url(os.environ.get("NYX_DATABASE_URL", "postgresql+psycopg://nyx:nyx@127.0.0.1:5432/nyx"))
if not _url.database.endswith("_test"):
    _url = _url.set(database=f"{_url.database}_test")
os.environ["NYX_DATABASE_URL"] = _url.render_as_string(hide_password=False)
with create_engine(_url.set(database="postgres"), isolation_level="AUTOCOMMIT").connect() as _c:
    if not _c.scalar(text("select 1 from pg_database where datname = :n"), {"n": _url.database}):
        _c.execute(text(f'create database "{_url.database}"'))

import importlib.util  # noqa: E402
import json  # noqa: E402

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from alembic import command  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402


def _migration(name: str):
    spec = importlib.util.spec_from_file_location(name, f"alembic/versions/{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# TRUNCATE users ... CASCADE empties scan_profiles too (created_by), so clean() re-seeds the built-ins as of head:
# 0007's rows with 0009's change (Balanced keeps info findings).
_m0007, _m0009 = _migration("0007_profiles_4b"), _migration("0009_coverage")
PROFILES = json.loads(json.dumps(_m0007.PROFILES))
PROFILES["Balanced"][2][_m0009.NUCLEI]["severity"] = _m0009.BALANCED_AFTER

TABLES = (
    "users, sessions, scope_targets, plugins, plugin_versions, plugin_installations, "
    "scans, scan_targets, plugin_runs, plugin_events, assets, findings, finding_occurrences, scan_profiles, "
    "evidence, finding_evidence, ai_runs"
)


@pytest.fixture(scope="session", autouse=True)
def migrated():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    with engine.begin() as c:
        c.execute(text(f"truncate {TABLES} cascade"))
        for name, (description, ids, cfg) in PROFILES.items():
            c.execute(
                text(
                    "insert into scan_profiles (name, description, builtin, plugin_ids, plugin_config, max_depth) "
                    "values (:n, :d, true, :ids, cast(:cfg as jsonb), 3)"
                ),
                {"n": name, "d": description, "ids": ids, "cfg": json.dumps(cfg)},
            )
    monkeypatch.setattr(settings, "allow_signup", False)
    # No DNS from tests: runs budget by name. tests/test_budget.py covers resolution, test_scans the budget itself.
    monkeypatch.setattr("app.runs.target_ips", lambda targets: [])


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def admin(client):
    r = client.post("/api/v1/auth/signup", json={"email": "admin@example.com", "password": "correct horse"})
    assert r.status_code == 201
    return r.json()


class StubRunner:
    """Stands in for nyx-runner: digests per image, and canned output lines per run."""

    def __init__(self, digests=None, lines=None, error=None):
        self.digests = digests or {}
        self.lines = lines or []
        self.error = error
        self.calls = []
        self.cancelled = []

    def digest(self, image):
        return self.digests.get(image)

    def cancel(self, run_id):
        self.cancelled.append(run_id)

    def run(self, body):
        self.calls.append(body)
        if self.error:
            raise self.error
        yield from (line(body) if callable(line) else line for line in self.lines)


@pytest.fixture
def runner(monkeypatch):
    from app.runner import get_runner

    stub = StubRunner()
    app.dependency_overrides[get_runner] = lambda: stub
    monkeypatch.setattr("app.runner.get_runner", lambda: stub)
    yield stub
    app.dependency_overrides.pop(get_runner, None)


def drive_scan(scan_id: str) -> None:
    """What ScanWorkflow does, inline and in order: plan, run every batch, repeat, finalize. No pause/cancel."""
    import uuid

    from app import runner as runner_mod
    from app import scans
    from app.db import SessionLocal
    from app.runner import RunnerError
    from app.runs import execute_run

    sid, done = uuid.UUID(scan_id), set()
    with SessionLocal() as db:
        scans.set_status(db, sid, "RUNNING")
    while True:
        with SessionLocal() as db:
            ids = [i for i in scans.plan(db, sid) if i not in done]
        if not ids:
            break
        for i in ids:
            done.add(i)
            try:
                execute_run(uuid.UUID(i), runner_mod.get_runner())
            except RunnerError as e:  # the real workflow retries 5 times first
                with SessionLocal() as db:
                    scans.mark_failed(db, uuid.UUID(i), str(e))
    with SessionLocal() as db:
        scans.finalize(db, sid, False)


class FakeTemporal:
    """Stands in for the Temporal client. drive=True runs a started scan inline (see drive_scan)."""

    def __init__(self):
        self.drive, self.down, self.handle_error = True, False, None
        self.started, self.signals, self.cancelled = [], [], []

    async def start_workflow(self, workflow, *, args, id, task_queue):
        if self.down:
            raise RuntimeError("temporal is down")
        scan_id, slots = args  # the workflow gets its in-flight limit as input: changing it stays deterministic
        assert (workflow, id, task_queue, slots) == ("ScanWorkflow", f"scan-{scan_id}", "nyx-scans", settings.slots)
        self.started.append(scan_id)
        if self.drive:
            drive_scan(scan_id)

    def get_workflow_handle(self, workflow_id):
        fake = self

        class Handle:
            async def signal(self, name):
                if fake.handle_error:
                    raise fake.handle_error
                fake.signals.append((workflow_id, name))

            async def cancel(self):
                if fake.handle_error:
                    raise fake.handle_error
                fake.cancelled.append(workflow_id)

        return Handle()


@pytest.fixture(autouse=True)
def temporal():
    from app.temporal import get_temporal

    fake = FakeTemporal()
    app.dependency_overrides[get_temporal] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_temporal, None)


class FakeMinio:
    """Stands in for the MinIO client: objects in a dict, `down` makes every call fail like an unreachable store."""

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.puts: list[str] = []
        self.down = False

    def _up(self):
        if self.down:
            raise ConnectionError("minio is down")

    def bucket_exists(self, bucket):
        self._up()
        return True

    def list_objects(self, bucket, prefix=""):
        self._up()
        from types import SimpleNamespace

        return [SimpleNamespace(object_name=k) for k in self.objects if k.startswith(prefix)]

    def put_object(self, bucket, key, data, length, content_type=None):
        self._up()
        self.objects[key] = data.read(length)
        self.puts.append(key)

    def get_object(self, bucket, key, offset=0, length=0):
        self._up()
        import io

        body = self.objects[key][offset : offset + length if length else None]
        r = io.BytesIO(body)
        r.release_conn = lambda: None
        return r


@pytest.fixture(autouse=True)
def evidence_store(monkeypatch):
    fake = FakeMinio()
    monkeypatch.setattr("app.evidence._client", lambda: fake)
    return fake
