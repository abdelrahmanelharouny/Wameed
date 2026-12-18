# Phase 13 — Application, Dashboard & Reporting

**Status:** application and dashboard software foundation implemented; deployment hardening and user acceptance pending.

## Delivered

- FastAPI application with authenticated viewer/operator/admin roles.
- No anonymous inspection intake. Tokens are supplied through `WAMEED_API_TOKENS`
  or passed to the factory; token values are never stored in SQLite or logged.
- Original source bytes are persisted before image processing. Inspection records contain
  source SHA-256, filename, timestamps and selected allowlisted pipeline configuration.
- SQLite inspection store with WAL, persisted report JSON and attached artifact metadata.
- Hash-chained audit events for receipt, processing transitions and attached artifacts.
- WebSocket status events authenticated by a token sent in the first WebSocket message.
- Source-image retrieval, overlay/mask/electrical-evidence attachment, inspection history,
  JSON/CSV/PDF export and audit-chain verification.
- Responsive dashboard served at `/dashboard` with upload, queue, source preview, quality
  and engineering summaries, attachment list, traceability and downloads.
- Local filesystem paths are redacted from report API responses.

## Run locally

Install:

```bash
pip install -e ".[imaging,application]"
```

Set fresh random tokens per role. This example is for a local PowerShell session;
replace the placeholder values and do not commit them:

```powershell
$env:WAMEED_API_TOKENS = '{"viewer-token-replace-me":"viewer","operator-token-replace-me":"operator","admin-token-replace-me":"admin"}'
python scripts/serve_application.py
```

The service listens on `127.0.0.1:8000`. Override `WAMEED_STORAGE_DIR` and
`WAMEED_CONFIG_ROOT` for non-default persistent paths. The dashboard is at
`http://127.0.0.1:8000/dashboard`.

## API surface

- `GET /health` — unauthenticated liveness only.
- `GET /api/v1/configs`, `GET /api/v1/inspections`, `GET /api/v1/inspections/{id}`.
- `POST /api/v1/inspections` — operator/admin, multipart `image` plus allowlisted `config_id`.
- `GET /api/v1/inspections/{id}/image` and `GET /api/v1/inspections/{id}/events`.
- `POST /api/v1/inspections/{id}/artifacts` — attach `overlay`, `mask`,
  `electrical_evidence` or a general attachment. Image/evidence content types are checked.
- `GET /api/v1/inspections/{id}/report.json|csv|pdf`.
- `GET /api/v1/audit/verify` — admin only.
- `WS /ws/inspections/{id}` — send `{"token":"..." }` immediately after connecting;
  events cover receipt, processing and terminal states.

## Evidence semantics

- Source images remain unchanged in storage and are referenced by SHA-256.
- Overlay and mask attachments are checksummed files; their presence does not imply that
  a detector/segmenter generated or accepted them.
- An `electrical_evidence` attachment is explicitly **unvalidated** until specimen identity,
  protocol, instrument calibration, conditions and uncertainty are independently verified.
- Visual conductor candidates never become continuity measurements. Power-loss estimates
  remain protocol-specific and cannot be presented as measured watts.
- Reports retain upstream processing schema and image provenance. Model, dataset and
  annotation identifiers must be supplied by the corresponding inference/training workflow
  before an inspection report can claim those sources.

## Deployment limitations and next gates

The SQLite/filesystem store is a single-node baseline, not a multi-host database. Deploy
behind TLS termination, restrict network access, rotate tokens, and back up the database
and image/artifact directories together. A valid hash chain detects changes/removals/
reordering within the event chain; it is not a digital signature and cannot stop a privileged
administrator from rewriting the entire database. Production requires an external
immutable/signed audit copy, security review, privacy/retention policy, backup-restore test,
operational owner and user-accepted hosting environment. No cloud hosting, SSO, multi-tenant
isolation, electronic signatures or validated electrical instrument integration is claimed.
