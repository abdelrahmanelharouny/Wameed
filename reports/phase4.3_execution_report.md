# Phase 4.3 Execution Report

## Scope

Implemented reusable, fail-closed tools for camera-specific quality calibration, real-image computer-vision validation, and reproducible synthetic performance measurement. The implementation avoids inventing camera thresholds or claiming access to missing reference images.

## Changes

- Added \`wameed.imaging.calibration\` for versioned manifest validation, source integrity, capture-group separation, threshold fitting on calibration data only, held-out validation, and accepted-profile loading.
- Added camera-profile integration to file-based \`load_pipeline_config()\`; an explicit matching profile ID is mandatory, inline overrides are rejected, and raw dict construction cannot bypass profile validation.
- Added \`wameed.imaging.reference_validation\` for adjudicated busbar/finger box metrics using maximum-cardinality one-to-one IoU matching and real-module geometry checks against independent internal control points.
- Added CLIs:
  - \`scripts/calibrate_quality_thresholds.py\`
  - \`scripts/validate_imaging_reference.py\`
  - \`scripts/benchmarks/bench_phase43_imaging.py\`
- Added CI smoke coverage, regression tests, and the reference-capture/annotation manifest guide.
- Added explicit evidence-volume gates: at least 20 real cell images and 5 real module images, each kind across at least 3 independent capture groups. Each binary quality class must span at least 3 groups in both calibration and validation partitions.

## Hosted verification

GitHub Actions run **#56** completed successfully on commit \`d19dbf4b4a3959dcb6ed533e16b500fbf6c5ccc3\`:

- Ruff: **All checks passed**.
- Python 3.10 full suite: **241 passed, 9 skipped, 0 failures/errors**.
- Python 3.12 full suite: **241 passed, 9 skipped, 0 failures/errors**.
- Phase 4.3 targeted tests: **16 passed**.
- Phase 4.3 synthetic benchmark CLI smoke: **passed** (two deterministic synthetic cases; output marks \`synthetic_only=true\` and \`real_data_acceptance=false\`).
- Phase 5 CPU ML smoke: **30 passed**.

Run: https://github.com/abdelrahmanelharouny/Wameed/actions/runs/50375642492

The 9 skips in each full suite comprise 7 ELPV/SUPSI integration checks requiring authorized local dataset copies and 2 Phase 5 ML modules excluded from the minimal dependency matrix. The ML modules are exercised by the dedicated CPU job above. The 7 data-backed integration checks remain blocked because the authorized local copies were not available to the hosted runner.

## Evidence boundary

No authorized real camera reference capture set or human-annotated real module/cell validation set was present in the execution environment. Therefore:
- no camera-specific production threshold profile was generated;
- no real-cell busbar/finger F1 was measured;
- no real-module independent homography error or geometry pass rate was measured;
- no real-camera throughput claim is made.

Synthetic fixtures exercise code paths only. They cannot produce an accepted production camera profile, and the runtime profile loader rejects synthetic evidence.

## Remaining external evidence

1. Acquire a camera reference set under a frozen capture protocol and record camera/lens/exposure/gain/intensity metadata.
2. Adjudicate image-quality issue tags and assign entire capture groups to calibration or held-out validation.
3. Acquire at least 20 annotated real cell images across at least 3 capture groups, with busbar/finger boxes.
4. Acquire at least 5 real module images across at least 3 capture groups, with independent interior control points and grid annotations.
5. Run both real-data CLIs, review operating points and failure cases, and obtain domain-owner acceptance before declaring Phase 4.3 scientifically complete.
