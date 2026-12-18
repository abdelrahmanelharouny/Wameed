# Phase 4.3 — Real-Data Validation & Threshold Calibration

**Implementation state:** tooling and regression coverage integrated into `main` by PR #4 (2026-12-18).
**Hosted CI:** PASS — run #56 and main consolidation run #63.
**Scientific acceptance:** BLOCKED pending authorized camera/reference data.

## Delivered in this branch

1. **Camera quality calibration contract**
   - Strict, versioned reference-capture manifest.
   - Human-adjudicated issue tags and expected-verdict consistency checks.
   - Relative-path containment, source SHA-256 verification, unique image IDs/content hashes.
   - Capture-group isolation between calibration and held-out validation partitions.
   - Each positive and negative label spans at least 3 acquisition groups in both partitions.
2. **Camera-profile threshold fitting**
   - Fits saturation ratio, underexposure ratio, blur retake/warning, and ambient-border warning thresholds.
   - Chooses operating points for a target sensitivity and reports sensitivity/specificity and balanced accuracy.
   - Fits on calibration groups only; evaluates on disjoint validation groups.
   - Rejected profiles are preserved for audit but cannot be loaded by the pipeline.
   - Synthetic fixtures are explicitly barred from authorizing a production camera profile.
3. **Pipeline profile integration**
   - \`load_pipeline_config()\` resolves relative profile paths and requires an explicit matching camera profile ID.
   - Rejects invalid/unaccepted profiles, mismatched IDs, and ambiguous inline threshold overrides.
   - Records the calibrated \`threshold_source\` in normal quality reports.
   - Direct dict configuration cannot bypass profile validation.
4. **Real imaging reference evaluator**
   - Cell-level metallization precision/recall/F1 using maximum-cardinality one-to-one IoU matching against adjudicated busbar/finger boxes.
   - Module boundary and rectification validation against independent internal control points.
   - Grid acceptance is reported with existing Phase 4.1 reason codes.
   - Explicit acceptance criteria and SHA-256 checks are manifest-driven.
5. **Reproducible synthetic timing harness**
   - P50/P95 quality and metallization timings across cell sizes.
   - Synthetic warped-module boundary/rectification/grid timing.
   - Output explicitly declares \`synthetic=true\` and \`real_data_acceptance=false\`.
6. **Documentation and CI**
   - Reference-manifest contract and command guide.
   - Execution/acceptance reports and CI smoke job.
   - Regression tests for manifest isolation, hash/path security, fit/holdout separation, profile loading, box matching, and synthetic-evidence rejection.

## Hosted verification — GitHub Actions run #56

| Check | Result |
|---|---:|
| Ruff | PASS |
| Python 3.10 full suite | 241 passed, 9 skipped |
| Python 3.12 full suite | 241 passed, 9 skipped |
| Phase 4.3 targeted tests | 16 passed |
| Phase 4.3 synthetic benchmark smoke | PASS |
| Phase 5 CPU ML smoke | 30 passed |
| Workflow | **SUCCESS** |

Run: https://github.com/abdelrahmanelharouny/Wameed/actions/runs/50375642492

The 9 skips per full-suite interpreter are explicit: 7 ELPV/SUPSI integration tests require authorized local copies; 2 ML modules are skipped in the minimal dependency matrix and are run by the dedicated ML job, which passes.

## Acceptance matrix

| Gate | Implementation | Evidence status |
|---|---|---|
| Reference capture manifest and image integrity | Implemented | CI PASS |
| Group-disjoint quality calibration | Implemented; both classes span ≥3 groups in both partitions | Synthetic contract tests PASS; real capture data absent |
| Camera-specific quality thresholds | Fitter implemented | **Not calibrated**; no adjudicated camera set supplied |
| Pipeline profile loading | Implemented | CI PASS |
| Real cell metallization evaluation | Evaluator implemented; requires ≥20 images across ≥3 capture groups | **Not executed**; annotated real cell set absent |
| Real module rectification validation | Evaluator implemented; requires ≥5 images across ≥3 capture groups | **Not executed**; independent real control points absent |
| Real grid acceptance validation | Implemented | **Not executed**; real module captures absent |
| Runtime benchmark | Implemented | Synthetic smoke PASS; real performance not measured |
| Final real-data imaging acceptance | Not claimable | **BLOCKED** |

## Scientific and operational limitations

- Existing defaults in \`configs/imaging/quality_thresholds.yaml\` remain \`placeholder-v0\`. No new production thresholds are committed.
- The fitter learns operating thresholds from image-quality annotations, not electrical ground truth. Blur, SNR, and border-ring values remain proxies with documented content/framing dependence.
- Ambient-border evidence is valid only when acquisition framing guarantees a dark border.
- Metallization boxes measure observed structures; they do not prove electrical connectivity, cracks, or power loss.
- Geometry acceptance requires independently annotated internal points not used to fit the boundary homography.
- ELPV and SUPSI data-gated integration checks remain separate; dataset-license obligations are unchanged.
- No real-camera image, private split, model weight, or derived private prediction is added to this branch.

## Integration status

The Phase 4.3 implementation is integrated into `main` through PR #4. CI success establishes automated software checks only; it does **not** establish scientific acceptance. The real camera/cell/module evidence must still be run and reviewed. A code merge cannot convert a missing-data gate into a pass.
