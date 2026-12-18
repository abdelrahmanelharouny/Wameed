# Phase 5 Acceptance Report — Classification Baseline

**Status:** implementation preflight delivered; scientific/data acceptance remains **BLOCKED** pending authorized ELPV execution.  
**Branch:** `phase5-classification-baseline`  
**Base branch:** `phase4.1-hardening`  
**Merge:** not performed

| ID | Acceptance criterion | Evidence | Verdict |
|---|---|---|---|
| P5-001 | ELPV labels interpreted as four ordered severity levels, not defect types | `classification/data.py`; fraction/alias tests; ELPV mapping remains attributes-only | PASS |
| P5-002 | Native labels preserved; non-finite/out-of-range values rejected | hardened ELPV adapter; loader tests | PASS |
| P5-003 | HOG+SVM baseline implemented | HOG + StandardScaler + balanced RBF-SVC; synthetic fit test | PASS (synthetic) |
| P5-004 | One representative CNN baseline implemented | grayscale ResNet-18 from scratch; synthetic forward/training checkpoint smoke | PASS (synthetic) |
| P5-005 | Class imbalance handled | SVC balanced class weights; weighted CNN cross-entropy | PASS (code) |
| P5-006 | Pinned train/validation/test manifest enforced | exact split SHA, label SHA, unique IDs, coverage, split sizes | PASS (synthetic preflight) |
| P5-007 | Group and exact-duplicate leakage checks enforced | existing group validator plus training-time per-image SHA-256 | PASS (synthetic preflight) |
| P5-008 | Split limitations reported accurately | no module-level claim; ELPV per-image module IDs unavailable | PASS |
| P5-009 | Validation-only model selection and calibration | validation macro-F1 + severity-MAE tie-break; temperature fit on validation | PASS (code) |
| P5-010 | Validation-only reject threshold | `UNCERTAIN` cutoff selected to target ≥80% validation coverage | PASS (code) |
| P5-011 | Classification and ordinal metrics reported | per-level metrics, confusion, balanced accuracy, macro-F1, expected-severity MAE/RMSE, QWK | PASS (code) |
| P5-012 | Calibration metrics reported | 15-bin ECE and multiclass Brier score | PASS (code) |
| P5-013 | Error analysis and domain-stratified reporting | test error JSON/CSV plus mono/poly subgroup metrics | PASS (code) |
| P5-014 | Model Cards and experiment provenance generated | dataset/split/config/checkpoint hashes, environment, seed, config, timing, license/limits | PASS (code) |
| P5-015 | Model output and raw data excluded from Git | artifacts under `model_artifacts/`; raw data/split manifest remain external | PASS |
| P5-016 | Data-independent ML smoke tests pass | synthetic suite: 30 passed / 0 failed; Python compile check | PASS (local synthetic tests) |
| P5-017 | Both models trained on authorized ELPV and real test report reviewed | no local licensed ELPV data or full split manifest in this workspace | **BLOCKED** |
| P5-018 | Scientific gate approved with real metrics and error review | requires P5-017 outputs and domain review | **BLOCKED** |

## Acceptance conclusion

The implementation and synthetic software preflight are complete. The Phase 5 governance gate is **not** closed because actual ELPV model training and held-out evaluation could not be run in this workspace. Closing this phase requires real-data execution, review of generated metrics and failure cases, and review of license and Model Card boundaries. No real-data performance or cross-module generalization is asserted.
