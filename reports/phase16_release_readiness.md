# Phase 16 — Release Readiness Status

**Current decision: BLOCKED — no production release has been created.**

## Software delivered
- Fail-closed release manifest validator with SHA-256 file verification, path confinement, symbolic-link rejection and evidence checks.
- Semantic version/source commit/date identity checks.
- SPDX/license and third-party notice evidence requirements.
- Exact, hash-pinned dependency lock validation.
- CycloneDX/SPDX SBOM structure checks.
- Immutable container digest, signature and build provenance evidence requirements.
- Independently reviewed model cards and dataset cards.
- Required Phase 12 target-device and Phase 15 field-pilot acceptance references.
- Deployment, backup/restore, operations and named sign-off gates.
- CLI, blocked manifest template, CI regression tests, Dockerfile and Compose deployment template.

## External evidence still absent
1. Project license and legal review decision.
2. Reviewed production lock file and dependency scan.
3. Security review, threat-model approval and security test evidence.
4. SBOM generated from the exact production environment.
5. Built, signed container image and provenance.
6. Approved model cards/dataset cards for actual shipped assets.
7. Phase 12 target-device performance/parity acceptance.
8. Phase 15 authorized and independently evaluated field pilot.
9. Approved hosting environment, TLS/secrets/access controls, tested restore, incident response and retention.
10. Technical/security/operations sign-offs.

## Interpretation
CI success demonstrates software-contract tests. The synthetic release fixture demonstrates that the validator can accept a fully populated and internally consistent package. Neither result is real release evidence. The checked-in template must remain BLOCKED until the listed external inputs are supplied and reviewed.
