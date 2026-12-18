# Phase 4.3 — Real Camera Reference Data Contracts

**Status:** tooling contract; no real-camera capture set is bundled or implied.

Phase 4.3 separates synthetic regression fixtures, public EL datasets, and human-adjudicated camera captures. Camera-profile calibration requires captures acquired under one recorded camera/lens/exposure profile. These populations must not be silently mixed.

## 1. Quality-threshold calibration manifest

Create a private/local directory such as data/local/phase4.3/camera-a/. Do not commit raw captures or derived annotations when their license or privacy status is unclear. Store one quality_reference_manifest.json at the root and keep all image_path values relative to it.

Required top-level fields:

- schema_version: wameed.quality-reference-captures.v1
- evidence_class: real_camera_reference for actual camera captures. synthetic_test_fixture is accepted only for internal unit tests and can never produce an accepted profile.
- reference_set_id, capture_protocol_version
- camera_profile: profile_id, camera_model, sensor_bit_depth, pixel_format, exposure_us, gain_db, black_level, white_level, lens_model, working_distance_mm, and capture_mode
- samples: adjudicated image rows

Each sample contains:

| Field | Meaning |
|---|---|
| sample_id | Stable unique ID, no personal information |
| image_path | Relative path under the manifest directory |
| sha256 | Lowercase SHA-256 of the exact source file |
| capture_group_id | Capture session/sequence identity used to prevent leakage |
| split | calibration or validation; never both for one group |
| issue_tags | Zero or more of saturated, underexposed, blurred, soft_focus, ambient_contamination |
| expected_verdict | PASS, WARN, or RETAKE, consistent with the tags |
| adjudication | status: adjudicated, anonymized reviewer_id, and reviewed_at |

A group is the unit of separation. Related frames from one burst, session, setup, or repeated capture must share one group ID. The loader requires both binary classes for every fitted issue to span at least three independent capture groups in each partition. Image IDs and file hashes must be unique, local paths must remain under the manifest root, and every digest is checked before use.

Recommended annotation semantics:

- saturated: clipped/high-end signal that warrants retake.
- underexposed: signal below the agreed capture floor that warrants retake.
- blurred: severe focus/motion degradation that warrants retake.
- soft_focus: marginal focus that warrants warning but not automatic retake.
- ambient_contamination: visible ambient-light contamination; warning-only because the border-ring proxy is conditional on dark framing.

Issue tags describe acquisition quality, not EL defects. Adjudicators should use a written protocol, inspect the native image, and resolve disagreements before marking a sample adjudicated.

## 2. Run calibration

Install imaging dependencies, then run:

    pip install -e ".[imaging,dev]"
    python scripts/calibrate_quality_thresholds.py \
      data/local/phase4.3/camera-a/quality_reference_manifest.json \
      --output configs/imaging/profiles/camera-a-v1.json

The fitter learns saturation_max_ratio, underexposure_max_ratio, blur_min_score, blur_warn_score, and ambient_border_max_mean. Pixel cutoffs such as saturation_threshold and underexposure_threshold remain the documented canonical-u8 intensity definitions from the existing quality contract; source conversion remains fixed-range under D-015.

Threshold selection maximizes specificity subject to the requested calibration sensitivity (default 0.90). Calibration groups are used for fitting only. Per-issue operating points and overall verdict agreement are evaluated on held-out validation groups. Defaults require five positive and five negative calibration examples, three positive and three negative validation examples, plus group diversity. A profile is accepted only if every held-out issue sensitivity reaches its target, the blur warning threshold is above the retake threshold, and overall verdict accuracy reaches 0.80. A rejected profile is written for audit but cannot be loaded by the pipeline.

The output includes the manifest digest, camera profile ID, thresholds, fit/validation counts, sensitivity/specificity, adjudicated-vs-predicted verdicts, and limitations. It intentionally contains no image pixels or absolute local paths.

## 3. Apply an accepted profile

Reference the generated profile from the pipeline YAML, relative to that YAML file:

    params:
      quality:
        calibration_profile: profiles/camera-a-v1.json
        camera_profile_id: camera-a-v1

load_pipeline_config() requires an explicit camera_profile_id, refuses rejected or malformed profiles, verifies the exact camera ID, and rejects ambiguous inline threshold overrides. The processing report records the profile threshold_source. Do not reuse a profile across camera models, lenses, exposure/gain settings, intensity windows, or capture protocols without a new validation.

## 4. Real-image geometry and metallization manifest

Use a second manifest with schema wameed.imaging-reference-validation.v1. It contains:

- evidence_class: real_camera_reference
- reference_set_id, camera_profile_id, and annotation_protocol
- required_kinds, normally both cell and module
- explicit acceptance criteria: minimum busbar/finger F1, maximum independent geometry error in pixels, minimum module geometry pass rate, and box IoU threshold
- samples with unique IDs, group IDs, relative paths, and SHA-256 digests

A cell sample includes adjudicated annotations.busbars and annotations.fingers arrays of [x, y, width, height] boxes in the source-cell frame. The evaluator computes one-to-one IoU matches and reports precision/recall/F1. This is observation-level box evaluation only.

A module sample includes independent_control_points: true, an annotation_method, target output_size, at least four pairs of source_xy and rectified_xy points, expected grid rows/columns, and a minimum cell size. Control points must be internal landmarks independently measured from the image and must not be the four boundary points used by the homography fit. Acceptance is based on their transfer error, not the corner-fitting residual. The grid must also pass Phase 4.1 decomposed checks.

Run:

    python scripts/validate_imaging_reference.py \
      data/local/phase4.3/camera-a/imaging_validation_manifest.json \
      --output reports/local/phase4.3_imaging_validation.json

The CLI exits 0 only when every declared acceptance criterion passes; it exits 2 when measured evidence fails a criterion. Manifest/schema/hash errors stop execution. Keep reports with local paths and restricted data out of public Git when necessary.

## 5. Synthetic performance regression

Run a separate, explicitly synthetic benchmark:

    python scripts/benchmarks/bench_phase43_imaging.py \
      --repeats 7 --sizes 300 600 1200 \
      --output reports/local/phase4.3_synthetic_benchmark.json

This measures quality, metallization, rectification, and grid timings (P50/P95) across reproducible synthetic cases. It is a regression/performance signal only. It is not camera calibration, real-image validation, or real-data acceptance.

## 6. Acceptance boundary

The software path is implemented and CI-testable without private data. The Phase 4.3 scientific gate remains blocked until a real camera reference set and human-annotated real cell/module reference set are supplied, their manifest hashes are verified, and resulting reports meet project-approved criteria. No placeholder threshold is relabeled as calibrated by this tooling alone.


## 7. Minimum real-image evidence volume

The reference-validation manifest requires, for each declared kind:
- At least **20 unique real cell images** and at least **3 independent capture groups** for cell/metallization evaluation.
- At least **5 unique real module images** and at least **3 independent capture groups** for module geometry/grid evaluation.

These are minimum screening gates, not a claim that this sample size characterizes every camera, module family, or production environment. The full report must still be reviewed by the imaging/domain owner, and harder lighting, orientations, cell spacing, and defect conditions should be represented deliberately.
