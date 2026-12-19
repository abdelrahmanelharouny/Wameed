# Wameed — وميض

[![CI](https://github.com/abdelrahmanelharouny/Wameed/actions/workflows/ci.yml/badge.svg)](https://github.com/abdelrahmanelharouny/Wameed/actions/workflows/ci.yml)

**Automated Real-Time Electroluminescence Solar Cell Diagnostics & Physics-Informed Power-Loss Estimation**

> *See the invisible. Understand the electrical impact.*

Wameed turns Electroluminescence (EL) images of photovoltaic cells/modules into traceable engineering diagnostics: image quality control → defect classification/detection/segmentation → geometric defect metrics → electrical connectivity analysis → **conditionally** calibrated power-loss estimation — with a hard rule that un-calibrated estimates are never presented as measured watts.

**Current status (2026-12-18):** `main` remains the stable baseline. Phase 6–11 engineering completion work is maintained separately until its CI and review gates pass. This work adds reviewed multi-class COCO detection, U-Net/SegFormer comparison, traceable planar calibration, an explicit conductor graph, specimen-disjoint power-loss calibration, and a GenICam capture path. No real-data model metrics or camera HIL results are claimed until local annotations, calibration targets and hardware are supplied and tested.

## Repository map

```
docs/
  project/          charter, scope, roles, research questions, governance, traceability map
  requirements/     SRS (FR/NFR/HW/ML/DATA/SAF) + traceability matrix
  datasets/         authoritative registry YAML, download/access procedures,
                    eligibility & readiness policy, source-relationship & leakage analysis, 11 dataset cards
  hardware/         HW & imaging requirements, verified camera comparison,
                    acquisition protocol (SOP draft), camera abstraction spec, safety assessment, G2 EE review checklist
  imaging/          Phase 4 pipeline specification (rev 1.1: image-state, coordinates,
                    intensity policy, failure policy — stage map + honesty limits)
  annotation/       canonical defect ontology v1, annotation guidelines
  architecture/     data platform architecture
  decisions/        ADR-style decision log (D-001..D-019)
configs/
  ontology/         wameed_ontology_v1.yaml (17 classes, 3 layers, observed/inferred discipline)
  label_mappings/   elpv, ucf_el_defect, pvel_ad (tentative), benchmarkelimages (pending audit)
  imaging/          pipeline configs (elpv, supsi, mock_module) + quality-gate thresholds (placeholder-v0, D-012)
src/wameed/
  data/             audit (hashing/dup/corruption), loaders (ELPV + SUPSI full), registry,
                    perceptual near-duplicate detection, group splits, visualization
  annotations/      ontology + label-mapping engine
  classification/   Phase 5: ELPV ordinal data preflight, HOG+SVM, grayscale ResNet-18,
                    validation-only calibration, uncertainty, error analysis, Model Cards
  detection/        Phase 6: MSPS one-class baseline + reviewed COCO multi-class detector,
                    specimen-group split, per-class AP and small-object recall
  segmentation/     Phase 7: U-Net + project-specific SegFormerTiny, same-split comparison
  geometry/         Phase 8: calibrated planar mm geometry, check-point gate and cell-grid mapping
  electrical/       Phase 9 image-topology graph + Phase 10 paired measured-power calibration
  hardware/         CameraAdapter + MockCamera + FileImageSource + optional GenICam/Harvester adapter
  imaging/          Phase 4 + 4.1: Stage-0 validation + intensity/bit-depth policy (D-015),
                    quality gates (FR-004, documented interpretation limits D-019),
                    enhancement/denoise ops (source-preserving + crack-preservation metric),
                    boundary/homography rectification, coordinate reference system (D-016),
                    cell-grid detection & extraction (decomposed acceptance D-017),
                    busbar/finger detection (4-frame coordinates + detection quality),
                    HOG/LBP features (shared config contract D-014), explicit image-state
                    pipeline + failure classification (D-018) + strict-JSON processing reports
scripts/
  data_audit/       audit_elpv / audit_supsi / make_elpv_splits / download_supsi (reproducible end-to-end)
  experiments/      exp_denoise_preservation (Phase 4 gate evidence)
                    exp_structure_robustness (Phase 4.1 controlled detector envelope)
  benchmarks/       bench_imaging (P50/P95 latency + memory; no real-time claims)
tests/              automated pytest suite (including dataset-gated integration tests)
CI                  GitHub Actions: core matrix (Python 3.10/3.12) + Phase 5 CPU ML smoke,
                    Phase 4.3 imaging tooling smoke + Phase 6 CPU detection smoke + Phase 7 CPU segmentation smoke
reports/            phase0-3 execution, foundation closeout, ELPV/SUPSI audit summaries,
                    phase4 acceptance, benchmarks, denoise-preservation experiment,
                    phase4.1 acceptance + execution reports
data/               datasets live OUTSIDE git (license + size); see data/README.md
```

## Quick start

```bash
pip install -e ".[imaging,dev]"   # Pillow + PyYAML + numpy/cv2/skimage + pytest
python -m pytest                  # dataset-dependent tests auto-skip without authorized local copies
# reproduce the ELPV audit + splits (requires the official dataset, see docs/datasets/download_access.md):
pip install elpv-dataset
python scripts/data_audit/audit_elpv.py
python scripts/data_audit/make_elpv_splits.py
# Phase 4 gate evidence + benchmarks + Phase 4.1 robustness envelope:
python scripts/experiments/exp_denoise_preservation.py
python scripts/experiments/exp_structure_robustness.py
python scripts/benchmarks/bench_imaging.py

# Phase 5.1: real-data classification training and evidence validation
pip install -e ".[imaging,ml,dev]"
python scripts/data_audit/make_elpv_splits.py
python scripts/train_phase5_elpv.py --models both
python scripts/validate_phase5_acceptance.py

# Phase 6: binary MSPS defect-region detector (requires the separately downloaded archive)
pip install -e ".[imaging,detection,dev]"
python scripts/train_phase6_msps.py --device auto
# run the imaging pipeline on one image:
python - <<'PY'
from wameed.imaging import run_file
report = run_file("data/raw/elpv/images/cell0001.png", "configs/imaging/elpv.yaml")
print(report.quality["status"], report.features["total_length"])
PY
```

## Verified foundation facts (as of 2026-12-04)

- **ELPV** audited locally: 2,624 images, 0 corrupt, 0 exact duplicates; severity distribution 0.0→1508 / 0.33→295 / 0.67→106 / 1.0→715; mono 1074 / poly 1550. **License CC BY-NC-SA 4.0 — non-commercial.** Perceptual near-duplicate detection (256-bit dHash): 4 clusters / 10 images share split groups; split manifest (seed 42): train 1836 / val 395 / test 393, 0 leakage-validation errors.
- **SUPSI** downloaded (official Mendeley zip, SHA-256 recorded) + audited: 252 images, 0 corrupt, 0 duplicates; 84 measurement sets (cell 0.1: 38, 0.2: 46) with V/I/P tables; loader integration-tested. **License CC BY 4.0** — power labels are protocol-bound (L5: two physical cells, never independent samples).
- **PVEL-AD** remains access/license-gated despite a public Drive link; its README still requires a hand-signed institutional request form. **MSPS** is the selected Phase 6 source for one-class detection: 1,500 EL crops with binary expert masks and CC BY 4.0 declared by its companion repository; its archive has not yet been downloaded/audited in Wameed. **CWRU OSF** remains unavailable. All decisions are recorded in the dataset registry and eligibility policy.
- Sony IMX462 (NIR STARVIS) and Allied Vision Goldeye G-033 InGaAs (900–1700 nm) are the verified camera candidates; no purchase before the camera evaluation test (HW-015) and EE approval (G2).
- **Phase 4 (2026-12-04):** quality gates + classical CV implemented; denoising experiment proves gaussian/median blur ERASE 1-px cracks while CLAHE/NLM/bilateral preserve them; warped-module geometry recovers the 2×3 grid exactly; metallization detector (top-hat + components + auto width split) finds busbars exactly on all synthetic modules; quality thresholds are documented placeholders pending camera calibration (D-012).
- **Phase 4.1 (2026-12-05):** hardening & verification — enhancement outputs propagate downstream (D-014); uint16 conversion uses an explicit fixed-range policy (D-015); four-frame coordinate tracking (D-016); decomposed grid acceptance (D-017); explicit failure and partial-result reporting (D-018); metric interpretation limits (D-019); independent homography validation on synthetic ground truth. Evidence: `reports/phase4.1_acceptance_report.md`.
- **Phase 4.2 (2026-12-18):** pre-Phase-5 correctness fixes — group-leakage validation, full-module enhancement execution, per-cell partial-result honesty, grid and image-input validation, coordinate-transform validation, and stage-order/config guards. Hosted CI run #18 passed Ruff and 208 tests on Python 3.10 and 3.12 (7 licensed-data integration skips per version). Evidence: `reports/phase4.2_acceptance_report.md`.

## Ground rules (non-negotiable, from the master reference)

1. Dark-pixel ratio is never presented as power loss; watts only with calibration metadata (FR-013/ML-010).
2. Observed vs inferred discipline: the vision layer asserts candidate/observed classes; "electrically disconnected" requires topology + measurement (Ontology Layer C).
3. No dataset enters training without verified provenance, license, schema, and dedup (G1).
4. Datasets never enter git; only aggregate manifests are committed.
5. Safety decisions belong to qualified electrical engineers; software never authorizes energization (SAF-001/002).

## Documentation entry points

- Start: `docs/project/01_project_charter.md` → `docs/project/05_governance.md` (roadmap, gates, risks)
- Requirements: `docs/requirements/SRS.md`
- Data: `docs/datasets/dataset_registry.yaml` + `docs/datasets/download_access.md`
- Hardware: `docs/hardware/safety_assessment.md` (read before any hardware work)
- Phase 4 + 4.1 + 4.2: `docs/imaging/pipeline_spec.md` (rev 1.1) + phase acceptance and execution reports under `reports/`
- Phase 5: `docs/models/phase5_classification_baseline.md` + `reports/phase5_acceptance_report.md` and `reports/phase5_execution_report.md`
- Execution evidence: `reports/phase0-3_execution_report.md` + `reports/foundation_closeout_report.md`

## License

Repository code license: **TBD** (decision D-009 — team decision pending; no license file is committed to avoid implying rights). Dataset licenses are tracked per-dataset in the registry.


## Phase 5.1 — ELPV real-data classification acceptance

The HOG+balanced RBF-SVM and from-scratch grayscale ResNet-18 implementations are integrated into `main`. Phase 5.1 adds an evidence-package validator that checks the exact ELPV split, image hashes, both checkpoints, same held-out test population, all four severity levels, finite metrics, prediction rows, and validation-only selection/calibration. Run `python scripts/validate_phase5_acceptance.py` after the real ELPV training command. A clean validator report is only READY FOR DOMAIN REVIEW; it does not automatically approve the model or close the scientific gate.

ELPV remains severity-proxy classification, not physical defect-type recognition. It lacks per-image module IDs, so the split is near-duplicate-group-disjoint rather than cross-module. The actual local ELPV images and full split manifest are not committed. No real-data accuracy is claimed until both models are trained and reviewed.

## Phase 6 — MSPS binary defect-region detection

Phase 6 adds a one-class Faster R-CNN ResNet-50 FPN baseline using MSPS. MSPS supplies expert binary segmentation masks, not native instance boxes or 12 fine-grained classes. Wameed converts 8-connected mask components into derived boxes and predicts one class, `defect_region`. The official 1,000/500 train/test partition is retained; validation is carved from the training pool only. The dataset description does not supply source-module grouping identifiers, so no group-disjoint claim is made.

Download and extract the MSPS Zenodo archive locally, pair image/mask files by stem, and run `python scripts/train_phase6_msps.py`. Raw data and model outputs remain outside Git. No real AP score is claimed until the archive is audited, training is run and held-out predictions are reviewed. See `docs/models/phase6_msps_detection_baseline.md` and `reports/phase6_execution_report.md`.


## Phase 7 — Binary defect-region segmentation

Phase 7 adds a grayscale U-Net baseline using MSPS expert binary masks. The exact task is one-class pixel-level defect-region segmentation; it is not multi-class defect typing. The adapter uses the same MSPS image/mask layout as Phase 6. Training preserves the official 1,000/500 split, creates validation from official training only, selects checkpoint and operating threshold without touching test, and writes metrics, predictions, hashes and a Model Card outside Git.

    pip install -e ".[imaging,segmentation,dev]"
    python scripts/train_phase7_msps.py --device auto

Implementation and synthetic tests are code-readiness evidence, not empirical acceptance. Real-data claims remain pending the local MSPS archive and domain review. See docs/models/phase7_msps_segmentation_baseline.md.


## Phase 8 — Defect geometry metrics

The Phase 8 geometry module measures area, image-area fraction, perimeter, skeleton length, connected components, bounding boxes and centroids from a binary defect mask. Physical units require a supplied anisotropic pixel-to-mm calibration record (both axes, calibration ID and source); otherwise outputs remain pixels only. Defect-mask area is not called electrically inactive area or power loss.

    python scripts/analyze_mask_geometry.py path/to/defect_mask.png

See docs/models/phase8_geometry_metrics.md.


## Phase 9 — Metallization topology observations

The topology module consumes observed finger (A03) and busbar (A02) masks, with an optional independently reviewed interruption annotation. It reports pixel-connected components and busbar-touch candidates. It always marks the electrical state NOT_MEASURED and requires review; visual connectivity never asserts C06.

## Phase 10 — Measured electrical power comparison

Measured operating-point output power is computed as V × I with propagated uncertainty. Comparisons require identical specimen, condition, protocol and instrument-calibration IDs. Pmax is only used when maximum power was explicitly measured. Visual-to-power inference remains disabled until an independently validated and domain-approved calibration profile exists.


## Phase 11 — Durable capture runtime

CaptureRuntime persists source images and metadata before queue admission, uses a bounded processing queue, records backpressure explicitly, and drains pending diagnostic work on shutdown. File-batch mode is available through scripts/run_capture_runtime.py. Real hardware trigger and sensor-side buffering still require HIL validation.


## Dataset-last installation policy

The selected local dataset paths are defined in configs/datasets/local_layout.yaml and documented in docs/datasets/final_local_layout.md. ELPV is used for Phase 5, MSPS is shared by Phase 6 detection and Phase 7 segmentation, and SUPSI is limited to protocol-specific electrical proof-of-concept. Run scripts/preflight_datasets.py after placing local data; it never downloads or modifies datasets. The one-shot runner atomically journals every step, streams child logs, enforces a configurable timeout, isolates ELPV/SUPSI audit and split outputs per run, and records compact code/input provenance. Failed runs are preserved; automatic resume is disabled because partial checkpoints are not assumed safe.


## Consolidated dataset-last execution

The required local dataset locations are fixed in configs/datasets/local_layout.yaml and documented in docs/datasets/final_local_layout.md. Place ELPV, MSPS and SUPSI locally, then run:

    python scripts/preflight_datasets.py
    python scripts/run_wameed_all.py --preflight-only
    python scripts/run_wameed_all.py --device auto --step-timeout-seconds 43200

The full-run command validates all required local datasets before training. It then runs ELPV audit/splits and Phase 5 classification + acceptance, MSPS Phase 6 detection and Phase 7 segmentation, Phase 8 geometry summaries, and Phase 11 file-based imaging runtime. Phase 4.3 camera-reference processing and Phase 9/10 evidence analysis run when their separate optional manifests are present. Logs and a run manifest are stored under model_artifacts/full_runs/<run-id>/. No dataset files or trained weights are committed.


## Phase 6–11 engineering workflows

The implementation and data contracts are documented in docs/phases/phase6_11_implementation_and_acceptance.md. These additions are intentionally data-last: software paths and schema gates can be tested synthetically before local datasets and reviewed evidence are placed.

    # Reviewed subtype annotations are separate from MSPS binary masks.
    pip install -e ".[imaging,detection,dev]"
    python scripts/preflight_datasets.py --require-detection-annotations
    python scripts/train_phase6_multiclass_coco.py --help

    # Same-split U-Net versus the project's SegFormer-style model.
    pip install -e ".[imaging,segmentation,dev]"
    python scripts/compare_phase7_models.py --device auto

    # Traceable physical calibration and Phase 8 mask measurements.
    python scripts/calibrate_phase8.py data/local/phase8/calibration_control_points.json
    python scripts/measure_phase8_masks.py --help

    # Phase 9 graph evidence and Phase 10 measured-power model.
    python scripts/run_phase9_10_evidence.py --help
    python scripts/calibrate_phase10_power_model.py data/annotations/electrical/power_loss_calibration.json

    # Live camera: configure the vendor CTI file and camera serial.
    pip install -e ".[genicam,imaging]"
    python scripts/run_genicam_capture.py --captures 10

The full-run runner calls the MSPS baselines, Phase 7 comparison and configured evidence steps. Fine-grained Phase 6 labels, Phase 8 fiducials, Phase 9 reviewed metallization masks and Phase 10 paired electrical measurements are optional local inputs. Invalid supplied evidence blocks preflight rather than silently being treated as usable. GenICam HIL is a hardware-host action, separate from synthetic CI.


## Phases 12–16 — Optimization, Application, Validation and Release

These phases establish the software and evidence controls required to move Wameed from engineering workflows toward a controlled inspection product. A merged implementation or green synthetic CI suite is **not** equivalent to hardware acceptance, scientific validation, a completed field pilot or production certification.

### Phase 12 — Inference optimization and edge deployment

The inference package provides checksummed model manifests, PyTorch-to-ONNX export, ONNX Runtime and PyTorch adapters, static QDQ INT8 calibration, a TensorRT build wrapper, warm-up-aware P50/P95/P99 profiling and output-parity/device-budget checks.

Target-device acceptance is still **BLOCKED**. Supply the exact edge device, accepted checkpoint, representative calibration/validation data, execution provider, camera/input profile and pre-registered latency, memory, throughput and thermal budgets before collecting a target benchmark. Do not treat a synthetic benchmark or workstation timing as edge acceptance.

See [Phase 12 acceptance notes](docs/phases/phase12_inference_optimization_edge_deployment.md) and [the Phase 16 release gate](docs/phases/phase16_production_release.md).

### Phase 13 — Application, dashboard and reporting

The authenticated FastAPI application and dashboard provide inspection intake, persistent records, evidence artifacts, audit events, JSON/CSV/PDF reporting and role-based viewer/operator/admin access.

Install and run locally:

    pip install -e ".[imaging,application]"
    # Configure WAMEED_API_TOKENS through a secure local environment.
    python scripts/serve_application.py

The API defaults to loopback binding. `WAMEED_BIND_HOST` and `WAMEED_PORT` are configurable for a reviewed container/reverse-proxy deployment. Never expose the plain HTTP application directly to an untrusted network.

### Phase 14 — System integration and validation

The validation package covers specimen-disjoint metric aggregation, false-positive/false-negative reporting, OOD calibration and deterministic fault injection. The current automated checks use synthetic contracts and software failure simulations. Real-data end-to-end acceptance still requires a frozen representative specimen set, independently reviewed labels/references, target hardware and expert review.

### Phase 15 — Field pilot

The readiness validator and evidence templates require site authorization, safety approvals, an inspection-only scope, accepted Phase 12 device evidence, specimen/protocol hashes, an independently calibrated reference instrument, blinded expert review, pre-registered acceptance limits and named sign-offs.

Run the readiness check:

    python scripts/validate_phase15_pilot.py \
      --manifest configs/pilot/field_pilot_gate.template.json \
      --output reports/phase15-pilot-readiness.json

The supplied manifest intentionally returns `BLOCKED`. Phase 15 software readiness is implemented; the actual field pilot remains **NOT RUN** until a competent site authority authorizes it and the required independent evidence exists. Wameed must not energize or control electrical equipment.

### Phase 16 — Production release and handover

The release gate checks exact candidate identity, SPDX license/legal review, file hashes and safe paths, hash-pinned dependency locks, SBOM structure, immutable container digest/signature/provenance, approved model and dataset cards, Phase 12 and Phase 15 evidence, deployment/operations controls and technical/security/operations sign-offs.

    python scripts/check_release_readiness.py \
      --manifest configs/release/release_gate.template.json \
      --repo-root . \
      --output reports/release_readiness.json

The checked-in template is intentionally **BLOCKED**. Before a production build, create and review `requirements/production.lock` from the complete production and build dependency set, with exact versions and SHA-256 hashes. The Dockerfile requires an immutable, verified Python base-image digest:

    docker build \
      --build-arg PYTHON_BASE_IMAGE='python:3.12-slim@sha256:<verified-digest>' \
      -t wameed:<version> .

The deployment template is in `deploy/compose.production.yaml`. Keep API tokens in an external secret manager, terminate TLS at a reviewed reverse proxy, and publish only an immutable signed image that matches the validated release manifest.

**Current release boundary:** Phase 16 tooling is implemented, but Wameed is not production-released. The project license is undecided (`LicenseRef-TBD` remains in package metadata), there is no accepted target-device report or completed field pilot, and real security/deployment/model/data approvals must still be supplied. See [the release checklist](docs/release/release_checklist.md), [operations runbook](docs/release/operations_runbook.md) and [release readiness report](reports/phase16_release_readiness.md).
