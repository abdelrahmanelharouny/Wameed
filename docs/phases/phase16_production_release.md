# Phase 16 — Production Release & Handover

**Software status:** release evidence validator, templates, container packaging and operational documentation implemented.  
**Release status:** **BLOCKED / NOT RELEASED** until the external evidence gates below are satisfied.

## Purpose

Phase 16 turns a reviewed, accepted Wameed build into a traceable and reproducible release candidate. The release identity includes the source commit, locked dependency set, software bill of materials (SBOM), container image digest, signature and provenance evidence, model/dataset cards, Phase 12 target-device acceptance, Phase 15 field-pilot report, security review, deployment verification and named sign-offs.

A green software test suite is not a production-release approval. A completed manifest is not proof that the referenced human approvals are technically sufficient or legally valid.

## Implemented in this phase

- Fail-closed JSON release validator in `src/wameed/release/gates.py`.
- Repository-relative evidence verification with SHA-256 checking, traversal protection and symbolic-link rejection.
- Semantic-version, full source-commit, date, SPDX license, dependency-lock, SBOM, image-digest, model/dataset-card, edge-acceptance, pilot, deployment and sign-off checks.
- CLI at `scripts/check_release_readiness.py`, machine-readable output and explicit report-only mode.
- Intentionally incomplete release manifest at `configs/release/release_gate.template.json`.
- Hash-lock input template at `requirements/production.lock.template`.
- Non-root Docker image recipe and loopback-bound Compose deployment template.
- Operations, threat-model, model-card and dataset-card templates.
- Dedicated CI tests. CI verifies that the template remains blocked and that synthetic complete evidence can pass the validator; synthetic evidence is never used as release evidence.

## Validate a candidate

From the repository root:

```bash
python scripts/check_release_readiness.py \
  --manifest configs/release/release_gate.template.json \
  --repo-root . \
  --output reports/release_readiness.json
```

The command verifies that `release.git_commit` matches the supplied expected SHA, `GITHUB_SHA`, or the local Git `HEAD`. Supply `--expected-commit` explicitly when validating a source archive without `.git` metadata. It returns exit code 0 only for `READY_FOR_RELEASE`; it returns 2 for a blocked candidate. The CI-only `--report-only` option prints and writes the result without converting a blocked status into a command failure. Do not use that option in a release-promotion pipeline.

Every evidence path must be a regular file beneath the repository root, not a symlink or a path outside the repository. The supplied SHA-256 must match the bytes currently on disk.

## Reproducible build and deployment

1. Select the project license only after an authorized legal review. Resolve the project SPDX identifier, `LICENSE` text, third-party notices and legal evidence. The repository currently retains `LicenseRef-TBD`; no license has been selected by this implementation.
2. Resolve the production dependency input set for the actual supported target. Generate `requirements/production.lock` with exact versions and one or more SHA-256 hashes for every runtime and build dependency. Review it, scan it, and commit it. The template intentionally contains no guessed pins.
3. Build from a verified, immutable Python base image digest. Supply the exact base image reference through `PYTHON_BASE_IMAGE`; a mutable tag alone is not reproducible.
4. Generate a CycloneDX or SPDX SBOM from the exact locked environment. Store the actual SBOM and include its digest in the release manifest.
5. Build the image from the exact source commit and lock. Record the resulting immutable image digest, build provenance and independent signature-verification evidence.
6. Generate and review model cards and dataset cards for every model/dataset actually shipped or used. Cards must describe intended use, evaluation evidence, licensing and limitations. Do not mark a card approved on the strength of synthetic tests.
7. Record accepted Phase 12 device profile, benchmark and numerical-parity evidence. Record the final Phase 15 report and independent sign-offs. If either predecessor gate is unavailable or blocked, the release remains blocked.
8. Complete TLS termination, external secret management, role-access review, backup/restore test, health check, incident readiness and retention approval for the actual hosting environment.
9. Run the release validator against the exact candidate and source commit. Sign and publish only the exact artifact whose hashes were checked.

The Dockerfile requires a real `requirements/production.lock`; it deliberately does not install floating dependencies. The Compose template binds the application to host loopback so a separately managed TLS reverse proxy can terminate external traffic.

## Release acceptance

A candidate is ready only when the validator reports `READY_FOR_RELEASE` and each referenced item has been reviewed by its competent owner. The validator is a completeness and integrity check; it cannot attest to the authenticity or adequacy of legal documents, safety approvals, penetration-test results, expert model review or field measurements.

## Current external blockers

- **License and distribution rights:** project license is still undecided. ELPV is CC BY-NC-SA 4.0; third-party dataset and trained-weight redistribution/use rights require their own review.
- **Phase 12:** no target edge device, production checkpoint, approved runtime profile, target budgets, sustained thermal measurement or accepted hardware benchmark has been supplied.
- **Phase 15:** no authorized field site, site safety package, calibrated independent reference instrument, blinded expert review, independent pilot measurements or signed final pilot report has been supplied. The pilot is NOT RUN.
- **Security and operations:** no approved threat-model review, vulnerability scan evidence, signed image, deployment environment, backup/restore evidence, incident owner or retention approval has been supplied.
- **Model/data governance:** actual approved production model cards and dataset cards need owner review and exact artifact hashes.

Until these blockers are resolved, Wameed must be described as an engineering prototype with implemented release controls—not as a production-certified inspection system.


## Container packaging

The repository includes a non-root Docker recipe and a loopback-bound Compose deployment template. The API supports an explicit `WAMEED_DASHBOARD_DIR` so packaged installs can serve dashboard assets from `/app/web/dashboard`. The app bind host and port are configured with `WAMEED_BIND_HOST` and `WAMEED_PORT`; the local defaults remain loopback-only.

The Dockerfile intentionally requires `requirements/production.lock` and a digest-pinned Python base image supplied as `PYTHON_BASE_IMAGE`. Neither is fabricated in the repository. Generate the complete lock only after the supported production target and dependency set are reviewed. The lock must include the build backend and every transitive runtime/build dependency with exact versions and SHA-256 hashes.

Example after that lock exists:

```bash
docker build \
  --build-arg PYTHON_BASE_IMAGE='python:3.12-slim@sha256:<verified-digest>' \
  -t wameed:<version> .
```

The Compose file binds the application to host loopback for a separately managed TLS reverse proxy, drops Linux capabilities, enables a read-only root filesystem and mounts persistent inspection data. Supply the immutable image digest and API tokens through a secret-managed deployment environment.

A Docker build or deployed service has not been run or accepted in this project session. Production packaging remains blocked until the dependency lock, base image identity and deployment evidence are provided.
