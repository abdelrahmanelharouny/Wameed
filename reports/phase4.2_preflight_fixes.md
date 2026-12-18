# Phase 4.2 — Pre-Phase-5 Correctness & Acceptance Preflight

**Base:** `phase4.1-hardening` at `4087d979f9ee1e47863f712747bf34d6100a34ed`  
**Working branch:** `phase4.2-preflight-fixes`  
**Review date:** 2026-12-18  
**Status:** Patch committed for review; execution of the test suite is still pending.

## Scope

This pass addresses correctness and acceptance gaps found by reviewing the Phase 4.1 implementation, tests, configuration, and reports. It does not start Phase 5 model training and does not merge changes into `main`.

## Changes made

| Area | Finding | Change |
|---|---|---|
| Dataset leakage validation | `group_assignment` is group → split, but the validator interpreted it as sample → group. Group leakage could therefore escape independent validation. | Add an explicit `sample_to_group` map, validate its coverage, compare actual group placement with declared assignment, reject duplicate sample IDs, and add corruption regressions. Persist the map in generated ELPV manifests. |
| Full-module image enhancement | The shipped full-module stage list omitted `enhance`; configured operations could be ignored silently. | Add enhancement to the full-module default and mock config; fail fast if enhancement ops are configured but the stage is omitted. |
| Partial per-cell features | A subset of cells could fail feature extraction while the report remained `complete`. | Downgrade the report to `partial` and record expected, available, and failed cell IDs. |
| Grid expectations | Supplying only `expected_rows` or only `expected_cols` did not enforce that expectation. | Evaluate either axis independently and report count mismatch consistently. |
| Image input | Palette-mode (`P`) images were treated as grayscale palette indices rather than decoded colors; in-memory arrays with unsupported channel counts could receive misleading provenance. | Decode palette images to RGB/RGBA before analysis and reject unsupported channel counts at array validation. |
| Acceptance records | README and Phase 4.1 acceptance material described CI as implemented despite the workflow file and hosted run being absent. | Remove the nonfunctional CI badge, mark hosted CI as blocked, and distinguish historical local test evidence from a fresh run. |

## Regression coverage added

- A deliberately corrupted group assignment must be detected.
- Old or incomplete group-identity metadata must not be certified as leakage-safe.
- Full-module enhancement defaults and omission of a configured enhancement stage are checked.
- Partial cell-feature failure must produce a partial report with explicit per-cell availability.
- A single supplied grid dimension must be enforced.
- Palette decoding and unsupported in-memory channel counts are checked.

## Verification status

The Phase 4.1 execution report records **200 passed, 0 failed, 7 dataset-gated skips** on 2026-12-05. That is historical evidence for the base branch, not a result for this patch.

The new tests and changes in this branch have **not yet been executed**. An attempted repository clone in the review environment could not resolve `github.com`, so no fresh pytest or Ruff result is claimed here. Hosted GitHub Actions also remains unavailable: `.github/workflows/ci.yml` is not present and the prior execution report records that workflow-file writes were denied by the connector's workflow permission scope.

Run locally from this branch:

```bash
python -m pip install -e ".[imaging,dev]"
python -m pytest -rs
ruff check src tests scripts
```

Run the dataset-bearing tests where the authorized ELPV and SUPSI copies are available. Keep the seven prior data-gated skips visible; do not replace them with synthetic-only claims.

## Remaining acceptance blockers before Phase 5 is treated as ready

1. Execute the full suite and Ruff on this branch; fix any regressions before review or merge.
2. Add `.github/workflows/ci.yml` with the preserved workflow from the Phase 4.1 execution report and obtain a successful hosted run.
3. Re-run ELPV/SUPSI integration checks where the licensed datasets are available.
4. Keep quality thresholds explicitly provisional until calibrated against a reference camera/capture set.
5. Obtain the required electrical-engineer review for the safety assessment and resolve the code-license decision (D-009) before external distribution.

## Boundary of this phase

This is a correctness/acceptance preflight, not an ML milestone. No trained classifier, object detector, segmentation model, electrical connectivity graph, calibrated power-loss estimator, production camera pipeline, edge deployment, or dashboard is claimed as implemented.
