# Phase 4.2 — Correctness & Acceptance Preflight

**Base:** `phase4.1-hardening` at `4087d979f9ee1e47863f712747bf34d6100a34ed`  
**Working branch:** `phase4.2-preflight-fixes`  
**Review date:** 2026-12-18  
**Status:** Implementation and hosted data-free CI verified; awaiting review and merge.

## Scope

This pass closes pre-Phase-5 correctness and acceptance gaps found in the Phase 4.1 implementation. It does not start model training, does not change `main`, and does not merge any branch.

## Corrections delivered

| Area | Finding | Correction |
|---|---|---|
| Dataset leakage validation | `group_assignment` is group → split, but the validator treated it as sample → group. That could hide a corrupted split. | Added independent `sample_to_group` metadata, mapping completeness checks, group/split consistency checks, duplicate-ID rejection, legacy-manifest failure behavior, and corruption regressions. ELPV split generation now persists the mapping. |
| Full-module enhancement | The default and mock full-module stage lists omitted `enhance`, so configured enhancement operations could be silently ignored. | Added the stage after quality assessment and fail-fast validation when configured operations are not scheduled. |
| Per-cell feature reporting | A subset of cell feature failures could leave a report marked complete; an all-cell failure also invalidated the generic `features` output instead of `cell_features`. | Partial per-cell success now marks the report partial and records available/failed cells. Failure contracts now support stage-specific invalidated outputs. |
| Grid dimensions | Supplying only one expected dimension did not enforce it; boolean values could pass as integer counts. | Enforced either expected axis independently and rejected boolean/non-positive grid parameters. |
| Image I/O | Palette-mode images were interpreted as palette indices, in-memory unsupported channel counts could pass initial validation, and decoded palette bit-depth metadata was inconsistent. | Palette images are decoded to RGB/RGBA, unsupported channel layouts are rejected, and provenance distinguishes decoded analysis depth from the file's encoded source depth. |
| Coordinate transforms | A caller could mark a singular transform as `valid`, bypassing matrix health checks. | Matrix validity is now checked even when the caller supplies an explicit valid status; a missing matrix cannot be reported valid. |
| Pipeline configuration | Duplicate or out-of-order stages and invalid structure crop margins could produce misleading outputs or late internal errors. | Added prerequisite ordering checks, duplicate-stage rejection, and fail-fast validation for `interior_margin_frac`. |
| Acceptance and CI | The old README/report claimed hosted CI was delivered even though the workflow file was absent. | Added `.github/workflows/ci.yml`, removed stale status claims, and documented actual hosted test evidence and explicit data-dependent skips. |

## Regression coverage

New or updated tests cover:

- corrupted group assignments, missing or incomplete sample-to-group maps, and duplicate IDs;
- full-module defaults, enhancement-stage omission, duplicate/misordered stages, and invalid crop margins;
- partial and total per-cell feature failures, including the exact output invalidated;
- single-axis grid expectations and invalid count/size types;
- palette decoding, decoded bit-depth provenance, and unsupported channel counts;
- singular transforms explicitly passed as valid and valid status supplied without a matrix;
- deterministic enhancement failure behavior independent of OpenCV-specific kernel-size semantics;
- current Pillow 16-bit image construction and correct black-level arithmetic.

## Hosted verification

**GitHub Actions run #18 — 2026-12-18**  
Commit tested: `c39986a23007c10f7e580c9ddd89f0358dc3d3fc`  
Run: https://github.com/abdelrahmanelharouny/Wameed/actions/runs/50362894287

| Check | Result |
|---|---:|
| Ruff (`src tests scripts`) | **PASS** |
| Python 3.10 | **208 passed / 0 failed / 7 skipped** |
| Python 3.12 | **208 passed / 0 failed / 7 skipped** |
| Overall workflow | **PASS** |

The seven skips in each matrix job are explicit integration tests requiring authorized local ELPV/SUPSI data. They are not silently suppressed, and they are not represented as passed real-data tests. CI artifacts were uploaded for both Python versions.

Earlier failed CI attempts were used to identify and fix three issues: an OpenCV-version-dependent enhancement test, a Pillow-version-dependent 16-bit fixture, and a black-level assertion that did not subtract the configured black level. The successful run above is the verification result for the corrected code.

## Acceptance decision

**Phase 4.2 software preflight: ACCEPTED on the evidence above.** The branch has a successful hosted lint/test matrix, and the new regression tests are included in the passing test count.

This acceptance does **not** certify the full product or close external dependencies.

## Remaining external gates before Phase 5 is treated as research-ready

1. Re-run the seven ELPV/SUPSI integration checks in an environment holding authorized local copies of the datasets.
2. Calibrate quality thresholds from a reference camera/capture set; `placeholder-v0` remains a triage configuration, not production calibration.
3. Obtain qualified electrical-engineer review of the hardware safety assessment before any energized acquisition or hardware workflow.
4. Resolve repository code licensing decision D-009 before external distribution or collaboration under an assumed license.

## Merge boundary

- Working branch: `phase4.2-preflight-fixes`.
- Base for code review: `phase4.1-hardening`.
- `main` remains untouched by this work.
- No merge has been performed.
- The branch is ready for review; any merge is a separate maintainer action.

## Explicit scope boundary

Phase 4.2 does not implement or claim trained classification/detection/segmentation models, defect-to-electrical topology, calibrated power-loss prediction, real-camera capture, edge deployment, or the product dashboard. Those remain subsequent roadmap work.
