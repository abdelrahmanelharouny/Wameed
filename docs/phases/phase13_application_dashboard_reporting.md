# Phase 13 — Application, Dashboard & Reporting

**Software status:** implemented; release and operational acceptance remain gated.

## Delivered

- FastAPI application with authenticated `viewer`, `operator`, and `admin` roles.
- No anonymous inspection intake. Tokens are passed to the factory or supplied through
  `WAMEED_API_TOKENS`; tokens are not stored in SQLite.
- Original image bytes are persisted before CV processing. Each inspection records an opaque
  ID, original filename, SHA-256, selected allowlisted config and timestamps.
- SQLite persistence with WAL mode, inspection states, report JSON, image/artifact metadata.
- Hash-chained audit events for receipt, processing-state transitions and artifact attachment.
- Authenticated WebSocket status feed (token sent in the first WebSocket message).
- Source image retrieval, overlay/mask/electrical-evidence attachments, inspection history,
  JSON/CSV/PDF reporting and audit-chain verification.
- Browser dashboard at `/dashboard`: upload, queue, image preview, quality/engineering
  summaries, evidence attachments, provenance and report downloads.
- API responses redact server-local filesystem paths. The dashboard uses authenticated
  fetches for protected image and artifact bytes.

## Run locally (PowerShell)

Install the optional runtime:

```powershell
pip install -e ".[imaging,application]"
$env:WAMEED_API_TOKENS = '{"viewer-token-replace-me":"viewer","operator-token-replace-me":"operator","admin-token-replace-me":"admin"}'
python scripts/serve_application.py
```

Replace every placeholder with a freshly generated secret. Do not commit tokens or place
them in screenshots or logs. The service listens on `127.0.0.1:8000`; the dashboard is at
`http://127.0.0.1:8000/dashboard`. Set `WAMEED_STORAGE_DIR` and `WAMEED_CONFIG_ROOT`
for the persistent data directory and approved config directory.

## API surface

- `GET /health` — unauthenticated liveness only.
- `GET /api/v1/configs`, `GET /api/v1/inspections`, `GET /api/v1/inspections/{id}`.
- `POST /api/v1/inspections` — operator/admin; multipart `image` and allowlisted `config_id`.
- `GET /api/v1/inspections/{id}/image`, `GET /api/v1/inspections/{id}/events`.
- `POST /api/v1/inspections/{id}/artifacts` — overlay, mask, electrical evidence or
  generic attachment. Image/evidence content types and payload formats are checked.
- `GET /api/v1/inspections/{id}/report.json|csv|pdf`.
- `GET /api/v1/audit/verify` — admin only.
- `WS /ws/inspections/{id}` — send `{"token":"..."}` immediately after connecting.

## Evidence semantics

- Overlay and mask files are checksummed attachments; an attachment is not proof a model
  generated or accepted that output.
- Electrical evidence must be valid JSON to attach, but is still **unvalidated** until the
  specimen identity, measurement protocol, instrument calibration, conditions and
  uncertainty are checked by the electrical evidence workflow.
- Visual conductor candidates do not become continuity measurements. A power-loss estimate
  must not be described as measured watts.
- Reports retain upstream imaging schema and provenance. Model/dataset/annotation identifiers
  must be supplied by the corresponding training/inference run before claims are made.

## Deployment limitations and gates

The SQLite/filesystem store is a single-node baseline, not a multi-host database. A production
deployment requires TLS termination, restricted network exposure, managed/rotated secrets,
a consistent database+file backup, restore testing, retention/privacy policy, an operational
owner, and a security review. The hash chain detects event edits/removals/reordering inside
the recorded chain; it is not a digital signature and cannot prevent a privileged operator
from rewriting the entire database. Keep an off-host immutable or signed audit copy for
stronger tamper evidence.

No SSO, multi-tenant isolation, electronic signatures, cloud hosting or validated electrical
instrument integration is claimed by this phase.
