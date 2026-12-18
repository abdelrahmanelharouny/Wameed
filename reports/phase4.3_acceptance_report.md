# Phase 4.3 — Real-Data Validation & Threshold Calibration

**Implementation state:** tooling and regression coverage implemented on phase4.3-real-data-validation.
**Scientific acceptance:** BLOCKED pending authorized camera/reference data.

## Delivered in this branch

1. **Camera quality calibration contract**
   - Strict, versioned reference-capture manifest.
   - Human-adjudicated issue tags and expected-verdict consistency checks.
   - Relative-path containment, source SHA-256 verification, unique image IDs/content hashes.
   - Capture-group isolation between calibration and held-out validation partitions.
   - Each positive and negative label spans multiple acquisition groups in both partitions.
2. **Camera-profile threshold fitting**
   - Fits saturation ratio, underexposure ratio, blur retake/warning, and ambient-border warning thresholds.
   - Chooses operating points for a target sensitivity, reports sensitivity/specificity and balanced accuracy.
   - Fits on calibration groups only; evaluates on disjoint validation groups.
   - Rejected profiles are preserved for audit but cannot be loaded by the pipeline.
   - Synthetic fixtures are explicitly barred from authorizing a production camera profile.
3. **Pipeline profile integration**
   - load_pipeline_config() resolves relative profile paths.
   - Rejects invalid/unaccepted profiles and profile-ID mismatches.
   - Records calibrated threshold_source in normal quality reports through the existing provenance field.
4. **Real imaging reference evaluator**
   - Cell-level metallization precision/recall/F1 using one-to-one IoU matching against adjudicated busbar/finger boxes.
   - Module boundary and rectification validation against independent internal control points.
   - Grid acceptance is reported with existing Phase 4.1 reason codes.
   - Explicit acceptance criteria and SHA-256 checks are manifest-driven.
5. **Reproducible synthetic timing harness**
   - P50/P95 quality and metallization timings across cell sizes.
   - Synthetic warped-module boundary/rectification/grid timing.
   - Output declares synthetic=true and real_data_acceptance=false.
6. **Documentation and tests**
   - Reference-manifest contract and command guide.
   - Tests for manifest isolation, digest/path security, calibration/holdout separation, profile loading, box matching, and rejection of synthetic evidence.

## Acceptance matrix

| Gate | Implementation | Evidence status |
|---|---|---|
| Reference capture manifest and image integrity | Implemented | CI tests |
| Group-disjoint quality calibration | Implemented; each binary class spans ≥3 groups in both partitions | Synthetic unit fixtures; real capture data absent |
| Camera-specific quality thresholds | Tool implemented | **Not calibrated**; no adjudicated camera set supplied |
| Pipeline profile loading | Implemented | CI tests |
| Real cell metallization evaluation | Evaluator implemented; requires ≥20 images across ≥3 capture groups | **Not executed**; annotated real cell set absent |
| Real module rectification validation | Evaluator implemented; requires ≥5 images across ≥3 capture groups | **Not executed**; independent real control points absent |
| Real grid acceptance validation | Evaluator implemented | **Not executed**; real module captures absent |
| Runtime benchmark | Implemented | Synthetic only; real performance not measured |
| Final real-data imaging acceptance | Not claimable | **BLOCKED** |

## Scientific and operational limitations

- Existing default values in configs/imaging/quality_thresholds.yaml remain placeholder-v0. No new production thresholds are committed.
- The fitter learns operating thresholds from issue annotations, not electrical ground truth. Blur, SNR, and border-ring values remain proxies with documented content/framing dependence.
- The ambient-border metric is valid only when acquisition framing guarantees a dark border.
- Metallization boxes measure observed structures; they do not prove electrical connectivity, cracks, or power loss.
- Geometry acceptance requires independently annotated internal points not used to fit the boundary homography.
- ELPV and SUPSI data-gated integration checks remain separate; dataset-license obligations are unchanged.
- No real-camera image, private split, model weight, or derived private prediction is added to this branch.

## Merge recommendation

Keep this work in a Draft PR until hosted CI passes and code review is complete. Even after merge, Phase 4.3 scientific acceptance must remain BLOCKED until the actual local reference sets have been run and reviewed. A code merge cannot convert a missing-data gate into a pass.
