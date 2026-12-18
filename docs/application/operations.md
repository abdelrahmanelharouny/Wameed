# Wameed Application — Local Operations

## Start the local application

In PowerShell:

```powershell
pip install -e ".[imaging,application]"
$env:WAMEED_API_TOKENS = '{"viewer-token-replace-me":"viewer","operator-token-replace-me":"operator","admin-token-replace-me":"admin"}'
python scripts/serve_application.py
```

Use new random secrets; the shown values are placeholders only. Do not commit credentials.
The app listens on localhost port 8000. Use the browser dashboard at
`http://127.0.0.1:8000/dashboard`. Set `WAMEED_STORAGE_DIR` and `WAMEED_CONFIG_ROOT`
to explicit persistent storage and approved config paths when deploying.

## Roles

- `viewer`: view inspections, download source and report artifacts.
- `operator`: viewer permissions plus image intake and evidence attachment.
- `admin`: operator permissions plus audit-chain verification.

Tokens are mapped to roles through `WAMEED_API_TOKENS` or the app factory. The application
does not persist token values. Rotate them through the secret source and restart the service.

## Storage and backup

The configured storage root contains `wameed.sqlite3`, `images/` (original captures),
and `artifacts/` (overlays, masks and evidence). Stop application writers before taking
a consistent backup of the database and the complete file tree. Restore all parts together.
Use restrictive filesystem permissions and keep the storage root outside the source checkout.

## Audit

Call `GET /api/v1/audit/verify` as an admin after restore or during an audit. A valid hash
chain detects event changes/removals/reordering. It is not a digital signature and does not
prevent a privileged database administrator from rewriting the entire chain. Retain an
off-host signed backup or trusted immutable event copy for stronger tamper evidence.

## Production boundary

Run behind a TLS-terminating reverse proxy with a network allowlist and managed secrets.
Do not expose the local development server directly to the public internet. Before field
use, establish data retention and deletion policy, access review, incident handling,
backup/restore acceptance, security assessment and a named operational owner.
