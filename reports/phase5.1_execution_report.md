# Phase 5.1 — Real-Data Classification Validation & Acceptance

**Code location:** main  
**Implementation status:** evidence validator and acceptance workflow added  
**Scientific status:** BLOCKED until the authorized local ELPV run is executed and reviewed

## Delivered

1. Added `wameed.classification.acceptance.validate_phase5_artifacts`.
2. Added `scripts/validate_phase5_acceptance.py` to inspect both existing Phase 5 baselines.
3. The validator checks ELPV dataset identity and sample count, exact-image hashing, split-validation status, pinned split-manifest SHA-256, validation-only selection/calibration, complete output artifacts, checkpoint hashes, finite test metrics, all four severity levels, unique test predictions, and use of the same held-out population for HOG+SVM and ResNet-18.
4. It writes `phase5.1_acceptance.json` under the local model-artifact directory.
5. The machine verdict is deliberately `READY_FOR_DOMAIN_REVIEW`, never automatic scientific PASS. The domain owner must review class-wise errors, calibration and Model Cards.

## Execute

```bash
pip install -e ".[imaging,ml,dev]"
python scripts/data_audit/make_elpv_splits.py
python scripts/train_phase5_elpv.py --models both
python scripts/validate_phase5_acceptance.py
```

The training command uses the existing pinned split, HOG+balanced RBF-SVM and one-channel ResNet-18. Test data is not used for model selection or calibration.

## Evidence boundary

No authorized ELPV image folder or full local split manifest is present in the current execution workspace. Consequently, the real models have not been trained here and no held-out test metrics are reported. The validator and tests are software deliverables; they cannot replace the actual ELPV run, error review or domain-owner sign-off.

ELPV images are CC BY-NC-SA 4.0. Keep raw data, full local split manifest, trained weights and licensed-derived outputs outside the public repository. ELPV does not provide per-image module IDs; the existing split is not a cross-module split.
