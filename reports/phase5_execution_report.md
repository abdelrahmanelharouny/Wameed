# Phase 5 Execution Report — Defect Classification Baseline

**Branch:** `phase5-classification-baseline`  
**Base:** `phase4.1-hardening` (contains merged Phase 4.2)  
**Implementation version:** `phase5.0.0`  
**Merge status:** not merged; review-only change set

## Delivered implementation

1. Added strict ELPV ordinal-target normalization for `0`, `1/3`, `2/3`, `1`, accepting documented `0.33` / `0.67` encodings within tolerance without rounding native labels.
2. Hardened ELPV adapter against non-finite and out-of-range values and corrected audited `unexpected_probability_values` interpretation.
3. Added training-time split preflight: exact local split-manifest SHA-256 match, tracked label-file SHA verification, sample-ID uniqueness and full coverage, group validation, per-image SHA-256 exact-leakage check, four-level presence in every split, and explicit non-module-level split disclosure.
4. Added HOG + balanced RBF-SVM and one from-scratch one-channel ResNet-18 baseline.
5. Added class balancing, deterministic seed controls, validation-only model selection, validation-only temperature scaling, validation-derived `UNCERTAIN` threshold, ordinal expected-severity metrics, calibration metrics, per-class confusion reporting, mono/poly subgroup evaluation, error analysis, and inference timing.
6. Added experiment records and locally generated Model Cards. Model outputs remain under ignored `model_artifacts/`; no weights or licensed data are committed.
7. Added synthetic coverage for labels, split preflight, HOG/SVM, calibration metrics, ResNet forward/training checkpoint smoke, and loader validation.
8. Added CPU ML smoke job to GitHub Actions and updated model protocol, SRS traceability, governance, dataset documentation, and README.

## Local verification available in the assisted environment

- **30 passed, 0 failed** across ordinal label normalization, split hash/preflight, calibration metrics, HOG+SVM training, and a one-epoch ResNet-18 CPU smoke run.
- Python compile check completed successfully for new source, script, and test files.
- These checks demonstrate executable code paths only. They do not train or evaluate on ELPV.

## Real-data execution limitation

The repository excludes `data/raw/elpv/` and the full `data/manifests/elpv/split_manifest.json`; only aggregate split summary and dataset metadata are committed. Neither licensed image files nor full pinned split manifest are present in this execution workspace. Therefore:
- real HOG+SVM and ResNet-18 weights were **not** trained here;
- no ELPV validation/test scores, calibration figures, or real-image error examples are claimed;
- Phase 5 scientific acceptance is **BLOCKED**, pending execution in an authorized local-data environment and review of outputs.

## Known limitations

- ELPV does not expose image-to-module identity. Implemented split is near-duplicate-group-disjoint, not a cross-module split.
- ELPV labels are severity proxies, not physical defect-type ground truth.
- CC BY-NC-SA 4.0 constrains images to non-commercial use; model/weight redistribution needs a separate rights review.
- No camera-domain generalization, OOD detection, electrical isolation, current/voltage, or power-loss inference is established by Phase 5.

## Handover

```bash
pip install -e ".[imaging,ml,dev]"
python scripts/data_audit/make_elpv_splits.py
python scripts/train_phase5_elpv.py --models both
```

Review `model_artifacts/phase5/elpv/experiment_record.json`, both per-model `evaluation.json` and `MODEL_CARD.md`, `comparison.json`, and `error_analysis.json` before closing the scientific gate.
