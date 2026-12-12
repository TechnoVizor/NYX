import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from app import evidence as store
from app.models import Evidence, Finding, FindingEvidence, PluginRun, User
from app.security import DB, current_user

router = APIRouter(prefix="/api/v1/evidence", tags=["evidence"])
Anyone = Annotated[User, Depends(current_user)]
SHOWN = 1 << 20  # bytes of an object the viewer shows; the hash covers the whole object
LIMIT = 500


def _out(e: Evidence, run_status: str | None = None, findings: int | None = None) -> dict:
    return {
        "id": e.id,
        "scan_id": e.scan_id,
        "plugin_run_id": e.plugin_run_id,
        "plugin_id": e.plugin_id,
        "plugin_version": e.plugin_version,
        "image_digest": e.image_digest,
        "source_targets": e.source_targets,
        "content_type": e.content_type,
        "object_key": e.object_key,
        "sha256": e.sha256,
        "size": e.size,
        "redaction_status": e.redaction_status,
        "metadata": e.meta,
        "created_at": e.created_at,
        "run_status": run_status,
        "findings": findings,
    }


@router.get("")
def list_evidence(db: DB, _: Anyone, scan_id: uuid.UUID | None = None):
    # ponytail: newest 500 only; page with ?after= once a scan routinely has more runs than that.
    n = select(func.count()).where(FindingEvidence.evidence_id == Evidence.id).correlate(Evidence).scalar_subquery()
    rows = db.execute(
        select(Evidence, PluginRun.status, n)
        .join(PluginRun, PluginRun.id == Evidence.plugin_run_id)
        .where(*([Evidence.scan_id == scan_id] if scan_id else []))
        .order_by(Evidence.created_at.desc(), Evidence.id)
        .limit(LIMIT)
    ).all()
    return [_out(*r) for r in rows]


@router.get("/{evidence_id}")
def get_evidence(evidence_id: uuid.UUID, db: DB, _: Anyone):
    e = db.get(Evidence, evidence_id)
    if e is None:
        raise HTTPException(404, "No such evidence.")
    findings = db.execute(
        select(Finding.id, Finding.title, Finding.severity, FindingEvidence.event_seq)
        .join(FindingEvidence, FindingEvidence.finding_id == Finding.id)
        .where(FindingEvidence.evidence_id == e.id)
        .order_by(FindingEvidence.event_seq)
    ).all()
    content, masked, error = None, 0, None
    try:
        content, masked = store.mask_secrets(store.get(e.object_key, SHOWN).decode("utf-8", "replace"))
    except Exception:  # noqa: BLE001  the record stays useful without its bytes
        error = "The evidence store is unreachable, so the content can't be shown right now."
    return {
        **_out(e, db.scalar(select(PluginRun.status).where(PluginRun.id == e.plugin_run_id)), len(findings)),
        "content": content,
        "content_error": error,
        "masked": masked,
        "truncated": e.size > SHOWN,
        "findings_list": [{"id": i, "title": t, "severity": s, "event_seq": q} for i, t, s, q in findings],
    }
