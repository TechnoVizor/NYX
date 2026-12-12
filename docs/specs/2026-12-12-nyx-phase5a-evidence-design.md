# NYX Phase 5a: evidence

Issues #34, #35, #36. Brief §23 (evidence model), §24 (secret handling), §63 (acceptance: every finding has an
evidence reference or is marked an unverified inference; raw evidence has a hash).

## What is evidence

One evidence object per finished plugin run: the plugin's stdout, line for line as the API stored it. Line N of the
object is event `seq` N, so a finding points at the exact line that reported it. The runner's own trailer line is not
part of it. A run with no output has no evidence.

## Storage

- MinIO, compose service `minio`, network `default` only. The API and the worker reach it; the runner (network
  `runner`) and plugin containers (network `nyx-plugins`) do not. Plugins never get credentials or an endpoint; they
  only write to stdout.
- Content-addressed: key `sha256/<first two hex>/<sha256>`, bucket `nyx-evidence`. An existing key is not uploaded
  again.
- The worker hashes while it reads the stream (`app/runs.py`), spooling to a temp file (memory up to 8 MB).
- The object is raw. Secrets are masked when shown, never on the way in (brief §24: keep raw evidence, show masked).
- A store that is down costs the evidence, never the run: the run keeps its status, its findings show as
  unverified inferences.
- Image: MinIO no longer publishes images on Docker Hub or Quay; compose uses Chainguard's build, pinned by digest.

## Data

`evidence` (one row per run, unique `plugin_run_id`): `scan_id`, `plugin_run_id`, `plugin_id`, `plugin_version`,
`image_digest`, `source_targets`, `content_type` (`application/x-ndjson`), `object_key`, `sha256`, `size`,
`redaction_status` (`none` | `secrets_masked`: whether the viewer masks anything), `metadata` (lines, run status, exit
code, attempt), `created_at`. A retried run replaces its evidence.

`finding_evidence (finding_id, evidence_id, event_seq)`: written by `findings.index` for every finding a run reported,
when that run has evidence. A finding seen in later scans gains their evidence too.

`unverified_inference` is derived, not stored: true when a finding has no `finding_evidence` row. Findings from before
this phase have none.

## API

- `GET /api/v1/evidence?scan_id=` — newest 500, with run status and how many findings each backs.
- `GET /api/v1/evidence/{id}` — the record, the first 1 MB of content with secrets masked, how many were masked,
  `truncated`, and the findings it backs with their line. Store down: `content: null` and `content_error`.
- Findings: list rows gain `unverified_inference`; detail gains `evidence[]` (id, sha256, plugin, version, line).

## Masking (`app/evidence.mask_secrets`)

Masked to the existing `mask()` form (first 4 characters, then `••••`):
- `NAME=value`, `NAME: value`, `"name": "value"` where the name contains pass/password/pwd/secret/token/api key/
  private key/access key or ends in `_key`/`-key` (catches `.env` lines inside Nuclei's extracted results);
- `Bearer <token>`;
- AWS access key ids, GitHub tokens, Slack tokens anywhere;
- PEM private key blocks, whole.

Test: `lab/testbed/html/env.txt` masks APP_KEY, DB_PASSWORD and MAIL_PASSWORD and keeps the other lines.

## UI

- `/app/scans/[id]/evidence` (new scan tab): one row per run with plugin, targets, hash, size, findings.
- `/app/evidence/[id]`: hash, source plugin and version, image digest, targets, time, findings it backs, raw content
  with line numbers; `?line=N` highlights and scrolls to a finding's event.
- Finding page: an Evidence section linking each evidence at its line, or "Unverified inference".
