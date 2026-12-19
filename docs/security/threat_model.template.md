# Wameed Threat Model

**Status:** DRAFT — SECURITY REVIEW REQUIRED  
**System commit:** PENDING  
**Reviewer / approval evidence:** PENDING

## System boundary
Wameed accepts EL images and evidence files, runs inspection/reporting workflows, stores inspection metadata and artifacts, and exposes an authenticated API/dashboard. It is an inspection/reporting application only; it must not control, switch, energize or isolate electrical equipment.

## Assets
- Source images, specimen identifiers, customer/site metadata and derived reports.
- API tokens, role mappings and deployment secrets.
- Model weights, configurations, calibration profiles and release manifests.
- Audit database, hash chain, backups and evidence artifacts.
- Model/data provenance, license notices and field-pilot approvals.

## Trust boundaries and entry points
Document reverse proxy/TLS, dashboard and API, upload endpoints, WebSocket, local storage, SQLite, filesystem artifacts, model/runtime loading, container registry, CI, build provenance and backup systems.

## Threat analysis (STRIDE)
| Threat | Example | Required control / evidence | Residual risk |
|---|---|---|---|
| Spoofing | Stolen operator token | External secret manager, token rotation, role review | PENDING |
| Tampering | Replace image, report, model or manifest | SHA-256 provenance, audit-chain verification, immutable release digest | PENDING |
| Repudiation | Dispute who submitted or changed evidence | Authenticated actor attribution and verified audit chain | PENDING |
| Information disclosure | Expose customer images, tokens or reports | TLS, least privilege, storage controls, retention policy, redaction | PENDING |
| Denial of service | Oversized uploads or expensive image processing | Upload limits, bounded queues, timeouts, rate limits and resource limits | PENDING |
| Elevation of privilege | Viewer invokes operator/admin action | Server-side role enforcement and negative authorization tests | PENDING |

## Security verification
Record dependency vulnerability scan and exceptions, static analysis, secret scanning, container scan, authentication/authorization tests, filesystem/path tests, backup/restore test and any penetration-test scope/results. Link exact reports and SHA-256 digests.

## Deployment controls
Record supported base-image digest, non-root runtime identity, dropped Linux capabilities, read-only root filesystem, TLS termination, external secrets, firewall/network policy, logs/monitoring, incident response and data retention.

## Open findings and risk acceptance
Each finding must have severity, affected component, reproducible evidence, owner, remediation, due date and approved residual-risk disposition. A blank section is not a clean security review.
