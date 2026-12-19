# Wameed Operations Runbook

**Status:** Deployment template — environment-specific approval required.

## Operating boundary
Wameed is an EL-image inspection and reporting service. It is not an electrical control system. Site operators retain all authority over equipment, isolation, energization and stop-work decisions.

## Required configuration
- Set `WAMEED_API_TOKENS` through an approved external secret manager. Use at least 16-character random tokens mapped to the minimum roles (viewer, operator, admin). Never commit tokens or place them in a container image.
- Set `WAMEED_STORAGE_DIR` to a persistent, access-controlled volume.
- Set `WAMEED_CONFIG_ROOT` to the reviewed imaging configuration directory.
- Terminate TLS at a reviewed reverse proxy; do not expose the container's plain HTTP listener directly to an untrusted network.
- Set backup schedule, retention period, restore owner and incident contact before accepting real inspections.

## Deployment
Build only after producing and reviewing `requirements/production.lock` and selecting a verified immutable Python base-image digest. The Dockerfile runs as a non-root user. The Compose template binds to loopback and mounts persistent storage.

## Health and audit checks
- Liveness: `GET /health` must return HTTP 200.
- Authorization: unauthenticated requests must fail; viewer, operator and admin permissions must match the approved access matrix.
- Audit: periodically run the administrator-only audit verification endpoint and preserve the result with the release record.
- Storage: verify available disk space, permissions, SQLite integrity and backup completion.
- Inference: monitor processing failures, backpressure, OOD/review rate and P50/P95/P99 separately. Do not interpret preview FPS as end-to-end inspection throughput.

## Backup and restoration
Back up the SQLite database and the associated images/artifacts as a consistent set. A restore test must verify record-to-file references, SHA-256 values, audit-chain integrity and application startup. A backup that has not been restored successfully is not accepted evidence.

## Incident response
1. Preserve logs, audit events, release identity and evidence hashes.
2. Restrict access or stop accepting new inspections when integrity, confidentiality or service availability is in doubt.
3. Rotate affected API tokens and deployment credentials through the secret manager.
4. Do not delete or overwrite the affected evidence; preserve a forensic copy under approved access controls.
5. Record impact, owner, timeline, containment, recovery and customer/site notifications.
6. Resume only after the operational owner approves the corrective action and records evidence.

## Maintenance
Track supported Python/base-image versions, dependency advisories, model/data card review dates, camera firmware/configuration, calibration expiry, backup-restore cadence and incident exercises. Change one versioned component at a time and rerun the relevant regression/acceptance gates.
