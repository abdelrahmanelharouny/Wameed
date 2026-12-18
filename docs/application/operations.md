# Wameed Application — Local Operations

## Storage model

The application uses one SQLite database and two file trees in the configured storage
directory: `images/` for original source captures and `artifacts/` for attached overlays,
masks and supporting evidence. Back up the database and both directories as one consistent
unit. Keep the storage directory outside the source checkout and apply least-privilege
filesystem permissions.

## API authentication

Tokens map to roles: `viewer`, `operator`, `admin`. Viewers may inspect reports and
download evidence; operators may submit images and attach artifacts; admins additionally
verify the audit chain. Tokens must be at least 16 characters and are compared in constant
time. The app does not create accounts or persist token values.

Set `WAMEED_API_TOKENS` to a JSON object of token-to-role values. Do not put real tokens
in Git, issue comments, screenshots or application logs. Rotate a token by updating the
secret source and restarting the service.

## Start

Install:

```powershell
pip install -e ".[imaging,application]"
$env:WAMEED_API_TOKENS = '{"viewer-token-replace-me":"viewer","operator-token-replace-me":"operator","admin-token-replace-me":"admin"}'
python scripts/serve_application.py
```

The service listens on localhost at port 8000. Set `WAMEED_STORAGE_DIR` and
`WAMEED_CONFIG_ROOT` to explicit persistent paths when deploying. Run behind a TLS-
terminating reverse proxy; do not expose the development server directly to the internet.

## Recovery and audit

Before restoring, stop writers and take a consistent backup of the SQLite database and
file tree. Restore all three together, then call `GET /api/v1/audit/verify` as an admin.
A valid hash chain detects event changes/removals/reordering; it is not a digital signature
and does not prevent a privileged database administrator from rewriting the entire chain.
Retain an off-host signed backup or trusted immutable log for stronger tamper evidence.
