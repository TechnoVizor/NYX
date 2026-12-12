import hashlib
import io
import uuid
from pathlib import Path

import pytest
import yaml
from sqlalchemy import select

from app.db import SessionLocal
from app.evidence import mask_secrets
from app.models import Evidence, FindingEvidence
from app.runs import execute_run
from tests.test_findings_index import all_, batch, finding
from tests.test_scans import add_scope, asset, make_plugins, trailer

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def world(tmp_path, runner, client, admin):
    make_plugins(tmp_path, runner, {"t.nuc": ("safe_active", ["url"])})
    add_scope(client, "example.com", active=True)
    return runner


# --- masking -----------------------------------------------------------------------------------------------------


def test_env_file_secrets_are_masked_and_the_rest_is_kept():
    env = (ROOT / "lab/testbed/html/env.txt").read_text()
    out, n = mask_secrets(env)
    for secret in ("NYX_LAB_FAKE_APP_KEY", "NYX_LAB_FAKE_PASSWORD", "NYX_LAB_FAKE_MAIL"):
        assert secret not in out
    assert n == 3
    assert "APP_ENV=production" in out and "DB_HOST=db.nyx-lab.test" in out and "DB_USERNAME=nyx_lab" in out
    assert "DB_PASSWORD=NYX_••••" in out


def test_secrets_inside_json_lines_are_masked():
    line = (
        '{"type": "finding", "data": {"title": "Exposed .env", "extracted": ["DB_PASSWORD=NYX_LAB_FAKE_PASSWORD"], '
        '"author": "nyx", "token": "abcdef0123456789", "curl": "curl -H \'Authorization: Bearer eyJhbGciOi.x.y\'"}}'
    )
    out, n = mask_secrets(line)
    assert "NYX_LAB_FAKE_PASSWORD" not in out and "abcdef0123456789" not in out and "eyJhbGciOi.x.y" not in out
    assert '"author": "nyx"' in out and '"title": "Exposed .env"' in out
    assert n == 3


def test_known_token_shapes_are_masked_anywhere():
    pem = "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----"
    text = "aws AKIAIOSFODNN7EXAMPLE and ghp_" + "a" * 36 + "\n" + pem
    out, n = mask_secrets(text)
    assert "AKIAIOSFODNN7EXAMPLE" not in out and "a" * 36 not in out and "MIIE" not in out
    assert n == 3


def test_plain_text_is_untouched():
    text = '{"type": "asset", "data": {"kind": "subdomain", "value": "keyboard.example.com"}}'
    assert mask_secrets(text) == (text, 0)


# --- storage -----------------------------------------------------------------------------------------------------


def ev_of(run_id):
    with SessionLocal() as db:
        return db.scalar(select(Evidence).where(Evidence.plugin_run_id == run_id))


def test_raw_output_is_stored_content_addressed_by_sha256(world, evidence_store):
    scan, run = batch(world, [asset("http_service", "http://a.example.com"), finding()])
    ev = ev_of(run)
    raw = evidence_store.objects[ev.object_key]
    assert ev.sha256 == hashlib.sha256(raw).hexdigest()
    assert ev.object_key == f"sha256/{ev.sha256[:2]}/{ev.sha256}"
    assert ev.size == len(raw) and len(raw.decode().splitlines()) == 2  # plugin output only, no runner trailer
    assert '"type": "finding"' in raw.decode().splitlines()[1]  # line N is event seq N
    assert (ev.scan_id, ev.plugin_id, ev.plugin_version) == (scan, "t.nuc", "0.1.0")
    assert ev.image_digest == "sha256:t.nuc"
    assert ev.source_targets == [{"type": "url", "value": "http://a.example.com"}]
    assert ev.content_type == "application/x-ndjson"


def test_same_output_is_stored_once(world, evidence_store):
    _, r1 = batch(world, [asset("http_service", "http://a.example.com")])
    _, r2 = batch(world, [asset("http_service", "http://a.example.com")])
    # Lines carry the run id, so make the bytes equal by hand: the second put of the same key is skipped.
    e1, e2 = ev_of(r1), ev_of(r2)
    assert e1.id != e2.id and len(evidence_store.puts) == 2
    evidence_store.objects.clear()
    evidence_store.puts.clear()
    from app import evidence

    evidence.put("sha256/x", io.BytesIO(b"same\n"), 5)
    evidence.put("sha256/x", io.BytesIO(b"same\n"), 5)
    assert evidence_store.puts == ["sha256/x"]


def test_run_without_output_has_no_evidence(world, evidence_store):
    _, run = batch(world, [])
    assert ev_of(run) is None


def test_retry_replaces_the_previous_attempts_evidence(world, evidence_store):
    scan, run = batch(world, [asset("http_service", "http://a.example.com")])
    with SessionLocal() as db:
        from app.models import PluginRun

        r = db.get(PluginRun, run)
        r.status = "PENDING"
        db.commit()
    world.lines = [finding(), trailer(0)]
    execute_run(run, world)
    with SessionLocal() as db:
        assert len(db.scalars(select(Evidence).where(Evidence.plugin_run_id == run)).all()) == 1
    assert '"finding"' in evidence_store.objects[ev_of(run).object_key].decode()


def test_store_down_keeps_the_run_and_leaves_no_evidence(world, evidence_store):
    evidence_store.down = True
    _, run = batch(world, [finding()])
    assert ev_of(run) is None
    from app.models import PluginRun

    with SessionLocal() as db:
        assert db.get(PluginRun, run).status == "SUCCEEDED"


# --- findings reference evidence (#35) ----------------------------------------------------------------------------


def test_finding_links_its_evidence_and_event(world, client, evidence_store):
    _, run = batch(world, [asset("http_service", "http://a.example.com"), finding()])
    [link] = all_(FindingEvidence)
    assert (link.evidence_id, link.event_seq) == (ev_of(run).id, 2)
    [row] = client.get("/api/v1/findings").json()["items"]
    assert row["unverified_inference"] is False
    d = client.get(f"/api/v1/findings/{row['id']}").json()
    assert [(e["id"], e["event_seq"]) for e in d["evidence"]] == [(str(link.evidence_id), 2)]


def test_finding_without_evidence_is_unverified_inference(world, client, evidence_store):
    evidence_store.down = True
    batch(world, [finding()])
    [row] = client.get("/api/v1/findings").json()["items"]
    assert row["unverified_inference"] is True
    assert client.get(f"/api/v1/findings/{row['id']}").json()["evidence"] == []


def test_finding_seen_again_gains_the_new_evidence(world, client, evidence_store):
    scan, _ = batch(world, [finding()])
    batch(world, [finding()])
    assert len(all_(FindingEvidence)) == 2


# --- API -----------------------------------------------------------------------------------------------------------


def test_scan_evidence_list_and_masked_detail(world, client, evidence_store):
    scan, run = batch(world, [finding(extracted=["DB_PASSWORD=NYX_LAB_FAKE_PASSWORD"])])
    items = client.get(f"/api/v1/evidence?scan_id={scan}").json()
    assert [(i["plugin_run_id"], i["plugin_id"], i["findings"]) for i in items] == [(str(run), "t.nuc", 1)]
    assert items[0]["redaction_status"] == "secrets_masked"
    d = client.get(f"/api/v1/evidence/{items[0]['id']}").json()
    assert "NYX_LAB_FAKE_PASSWORD" not in d["content"] and "DB_PASSWORD=NYX_••••" in d["content"]
    assert d["sha256"] == items[0]["sha256"] and d["truncated"] is False and d["masked"] == 1
    assert [f["title"] for f in d["findings_list"]] == ["Exposed .git"]
    assert client.get(f"/api/v1/evidence?scan_id={uuid.uuid4()}").json() == []


def test_evidence_detail_when_store_is_down(world, client, evidence_store):
    scan, _ = batch(world, [finding()])
    [item] = client.get(f"/api/v1/evidence?scan_id={scan}").json()
    evidence_store.down = True
    d = client.get(f"/api/v1/evidence/{item['id']}").json()
    assert d["content"] is None and d["content_error"]


def test_evidence_needs_login_and_404s(world, client, evidence_store):
    assert client.get(f"/api/v1/evidence/{uuid.uuid4()}").status_code == 404
    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/evidence").status_code == 401


# --- isolation (#34: plugins have no direct MinIO access) ----------------------------------------------------------


def test_minio_is_only_on_the_default_network():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    services = compose["services"]
    assert services["minio"].get("networks", ["default"]) == ["default"]
    assert "ports" not in services["minio"]
    assert "default" not in services["runner"]["networks"]  # plugins only ever share a network with the runner
    for name in ("api", "worker"):
        assert "NYX_MINIO_ENDPOINT" in services[name]["environment"]
    assert "NYX_MINIO_ENDPOINT" not in str(services["runner"])
