# Phase 14 — System Integration & Validation

**Status:** reusable validation software implemented; empirical validation is pending approved datasets, frozen model artifacts, and target-system access.

## Validation layers

### Prediction integrity and held-out split discipline

The prediction manifest schema is `wameed.predictions.v1`. Classification evaluation requires:
- model ID and checkpoint SHA-256;
- dataset ID, dataset-manifest SHA-256 and split-manifest SHA-256;
- a declared label set;
- globally unique sample IDs and specimen IDs;
- specimen groups that do not cross train/validation/test/OOD splits;
- per-test-sample true and predicted labels.

Only rows labelled `test` contribute to final classification scores. Training, validation and OOD rows are excluded. The CLI is:

```bash
python scripts/evaluate_phase14.py --predictions predictions.json --output reports/test-evaluation.json
```

### False-positive / false-negative accounting

- Classification: confusion matrix, per-class TP/FP/FN/TN, precision/recall/F1, one-vs-rest FPR/FNR and macro-F1 over supported classes.
- Classification confidence: multiclass Brier score and top-label expected calibration error (ECE).
- Detection: greedy one-to-one IoU matching at a declared operating point, per-image aggregation, FP per image and miss rate. This is not COCO AP/mAP; the existing detector evaluation must retain class-wise AP/recall.
- Segmentation: pixel TP/FP/FN/TN, precision/recall, Dice, IoU, FPR and FNR. Critical thin-structure recall should be separately stratified by the domain-specific evaluation workflow.

Undefined rate denominators are reported as null, not silently converted into zero. Test metrics must always be accompanied by specimen IDs, checkpoint hash, dataset manifest hash, split hash, annotation version and threshold provenance.

### OOD testing

OOD thresholds are calibrated only on the in-distribution validation split for a pre-registered false-alarm target. A frozen threshold is then evaluated on separate known-test and OOD-test score lists. Test/OOD samples must never tune the threshold. Report known false-positive rate, OOD recall, OOD miss rate and class/condition breakdowns.

### Fault injection

The fault injector creates deterministic copies (never mutating source images) under versioned severity/seed controls:
- brightness drop;
- Gaussian noise;
- horizontal occlusion;
- central occlusion;
- saturation clipping.

Use these as controlled robustness perturbations. They do not substitute for camera disconnection, corrupt-file, timeout, storage-full, worker-crash and network-loss tests; those require system-level integration runs against the deployed runtime. Faulted images must be labelled as synthetic and never mixed into held-out clean test metrics.

## Current evidence and blockers

- Automated tests use synthetic arrays and synthetic prediction examples only.
- No actual ELPV/MSPS/SUPSI held-out prediction manifest has been evaluated in this session.
- No actual false-positive/false-negative rates, external-site generalization, module acceptance or OOD performance are claimed.
- Full end-to-end acceptance requires dataset identities/labels/split hashes, frozen model hashes, reviewed calibration/geometry/electrical evidence, and actual camera/runtime configuration.
