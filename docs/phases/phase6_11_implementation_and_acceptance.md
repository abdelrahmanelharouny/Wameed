# Phase 6–11 implementation and acceptance guide

Scope: engineering pipelines and data contracts required before Phase 12.
Dataset policy: source datasets and reviewed evidence stay outside Git under data/. Code paths and schema gates are tested synthetically first; local data is placed once, followed by one consolidated run.

## Phase 6 — multi-class defect detection

The existing MSPS Faster R-CNN remains a one-class defect_region detector because MSPS supplies binary defect-region masks. A separate COCO path supports four human-reviewed classes: micro_crack, finger_interruption, busbar_defect and dark_inactive_region.

Never convert a binary MSPS connected component into a subtype label. This custom training/evaluation path accepts reviewed instance boxes only (iscrowd=0); crowd annotations are rejected because COCO crowd-ignore matching is not implemented. Every COCO image entry includes specimen_group identifying the physical cell/module. Train/validation are split by entire specimen groups; the splitter requires every class to occur in at least two distinct training-pool specimens so both train and validation contain it. Held-out test groups must be disjoint and every required class must be represented there.

The Faster R-CNN model uses smaller anchors and elongated aspect ratios to increase candidate coverage for narrow and elongated defects. Evaluation includes class-wise AP50/AP50:95, precision/recall/F1 at the declared operating threshold, and recall by ground-truth box area (<32², 32²–96², >=96² pixels). Box-area recall is supplementary; crack-specific AP must also be reviewed.

Install and train:

    pip install -e ".[imaging,detection,dev]"
    python scripts/preflight_datasets.py --require-detection-annotations
    python scripts/train_phase6_multiclass_coco.py --train-images data/annotations/detection/train/images --train-annotations data/annotations/detection/train/instances.json --test-images data/annotations/detection/test/images --test-annotations data/annotations/detection/test/instances.json

Artifacts: split manifest, best validation checkpoint, experiment record, model card, validation/test metrics and held-out predictions under model_artifacts/phase6/multiclass/.

## Phase 7 — U-Net vs SegFormer

SegFormerTiny is a project-specific MiT-style encoder with overlapping patch embeddings, spatially reduced attention, Mix-FFN and multi-scale MLP decoding. It is trained from random initialization; it is not a pretrained official MiT-B0 checkpoint.

The comparison executes U-Net and SegFormer with the same MSPS source split, image size, seed, batch size and epoch budget. It verifies that run-manifest hashes match. Checkpoints and operating thresholds are selected from validation only; test is not used for model selection. The comparison records parameter count, training time, validation/test metrics and deltas.

    pip install -e ".[imaging,segmentation,dev]"
    python scripts/compare_phase7_models.py --device auto

MSPS does not provide specimen/acquisition group identifiers in the selected local contract. The comparison is therefore a benchmark on that source split, not a claim of unseen-specimen or external-camera generalization.

## Phase 8 — planar calibration and module coordinates

The calibration maps image pixel-edge coordinates into a measured planar metric frame through a homography. At least four non-collinear fit fiducials and four independent check fiducials are required. The system records fit/check residuals, image dimensions, SHA-256 of the reference capture, reference description, homography and a tamper-evident record digest. A calibration is rejected when independent check points exceed the declared tolerance.

Physical geometry includes planar defect area, exposed-edge perimeter, approximate skeleton length, component centroids/bounds, and optional cell-grid assignment (RxxCxx). Calibration must use the same camera, image resolution and plane as the masks; lens distortion must be corrected or documented. A visual dark/defect mask is not automatically an electrically inactive region.

    python scripts/calibrate_phase8.py data/local/phase8/calibration_control_points.json
    python scripts/measure_phase8_masks.py --experiment-dir <selected-phase7-run> --calibration model_artifacts/phase8/calibration.json --cell-grid data/local/phase8/cell_grid.json --output model_artifacts/phase8/geometry.json

See docs/datasets/final_local_layout.md for the JSON fields.

## Phase 9 — explicit conductor graph

The graph engine creates nodes for segmented finger components and busbar regions. Edges represent observed mask contact under 4- or 8-neighbour connectivity. It calculates visible connected components and shortest visible paths between busbar regions, reports disconnected pairs and isolated finger segments, and can separately exclude a reviewer-approved interruption mask.

Graph results deliberately remain electrical_state=NOT_MEASURED, review_status=REVIEW_REQUIRED and c06_asserted=false. A path in a segmented image is not proof of low-resistance conduction; a missing path is not proof of an electrical open circuit. Independent continuity or I–V evidence is required for electrical conclusions.

Topology manifest schema is wameed.topology-annotations.v1. Each sample must be REVIEWED, carry a reviewer ID, separately hash finger/busbar masks, and hash any reviewed interruption mask. Use the Phase 9/10 evidence CLI:

    python scripts/run_phase9_10_evidence.py --topology-manifest data/annotations/topology/manifest.json --output-dir model_artifacts/phase9

## Phase 8/9 → Phase 10 — traceable feature assembly

Phase 10 consumes a versioned feature manifest assembled from the accepted Phase 8 calibration and geometry report, the reviewed Phase 9 topology report, a crack-only reviewed mask and paired electrical measurements. The join key is a stable sample_id; specimen_id is checked independently against the electrical readings. Repeated electrical pairs may refer to one visual sample but cannot reuse measurement identifiers.

Only calibrated visual defect area and the crack-only mask skeleton length are computed automatically. The defect area is divided by the measured target-cell area; crack length is divided by the physical cell diagonal. Finger interruption/disconnection counts and busbar discontinuity count remain reviewer-supplied, with expected finger count as their explicit denominator. The Phase 9 graph is included as audit evidence and remains NOT_MEASURED / c06_asserted=false. It is not converted to electrical continuity.

The assembled input records SHA-256 hashes of the geometry report, topology report, reviewed feature manifest, electrical measurement manifest and calibration artifact. The assembler blocks sample/specimen/cell/calibration mismatches, missing source evidence, stale crack-mask hashes and insufficient specimen/protocol coverage. The existing direct Phase 10 input remains a legacy escape hatch, not the preferred integrated route.

Run the builder after Phase 8 and Phase 9 evidence outputs exist:

    python scripts/build_phase10_power_features.py --geometry-report <phase8_calibrated_geometry.json> --topology-report <phase9_topology_report.json> --feature-review data/annotations/electrical/phase10_feature_review.json --measurement-pairs data/annotations/electrical/measurement_pairs.json --calibration <phase8_calibration.json> --output <phase10_power_loss_input.json>

## Phase 10 — protocol-specific defect-to-power calibration

The supervised target is paired relative power loss from reference and observed measurements for the same physical specimen and declared protocol. The model is a non-negative linear empirical calibration (not a PV equivalent-circuit or diode-physics model) of five visual features: defect area fraction, crack length normalized by cell diagonal, interrupted-finger fraction, disconnected-finger fraction and busbar discontinuity count. Measurement uncertainty is propagated to within-specimen weights, which are normalized so repeated measurements do not give one physical specimen more total influence than another.

The software enforces at least eight independent physical specimens; no specimen overlap between calibration and held-out test; one measurement protocol, matched reference/observed condition ID and instrument calibration per pair and per calibration set; non-negative valid feature values; and full-rank feature variation. The model is fit with non-negative least squares and zero intercept. Full-rank variation is required across specimen-level feature means, not merely across repeated readings from a single cell. Test metrics are reported once on held-out specimens and are not used to select the model. Prediction requires an exact protocol ID, instrument-calibration ID and the single calibrated measurement condition ID; mismatches are rejected. Predictions outside training feature ranges are explicitly flagged.

This is protocol-specific calibration, not a universal physics model or externally validated Pmax predictor. Eight specimens is a minimum software gate, not a statistical sufficiency claim. SUPSI contains repeated measurement sets from two physical cells, so it remains descriptive proof-of-concept only.

    python scripts/preflight_datasets.py --require-power-loss-calibration
    pip install -e ".[power]"
    python scripts/calibrate_phase10_power_model.py data/annotations/electrical/power_loss_calibration.json

The existing measurement_pairs.json runner remains a measured V x I comparison path; it is not the predictive defect-to-power model.

## Phase 11 — real camera and resilient runtime

The camera abstraction includes an optional generic GenICam/Harvester adapter. It selects a device by serial number, reads single-component unpacked Mono8/Mono16 frames, records exposure/gain metadata where available, and rejects unsupported packed/Bayer/padded data formats instead of silently reinterpreting them. It depends on the vendor CTI producer; no specific camera SDK is bundled.

The bounded capture runtime persists source images and metadata before queue admission, records JSONL events and per-capture status, supports block/reject backpressure, and retains source files when queue admission is rejected. Submission reservations make shutdown wait for active captures before worker termination. Capture reconnect and processing retries use bounded exponential backoff with explicit retryable exception classes.

    pip install -e ".[genicam,imaging]"
    $env:WAMEED_GENICAM_CTI = "C:\path\to\vendor.cti"
    $env:WAMEED_GENICAM_SERIAL = "CAMERA-SERIAL"
    python scripts/run_genicam_capture.py --captures 10
    pytest -q tests/test_phase11_genicam_hil.py

The HIL test skips when the camera environment variables are absent. A real HIL pass, sustained-throughput/stress testing, trigger timing, exposure repeatability, disconnect/reconnect under load and production acceptance require the actual camera and its CTI producer.

## Consolidated, dataset-last execution

The one-shot runner preflights ELPV, MSPS and SUPSI first. It then runs ELPV/SUPSI audit, Phase 5, the MSPS Phase 6 baseline, optional reviewed multi-class Phase 6, Phase 7 comparison, Phase 8 pixel geometry plus optional calibrated geometry, optional Phase 9/10 evidence, optional Phase 10 supervised calibration and Phase 11 file-mode processing. GenICam HIL remains a hardware-host action.

    python scripts/preflight_datasets.py
    python scripts/run_wameed_all.py --preflight-only
    python scripts/run_wameed_all.py --device auto

Each step records command, log and result in the full-run directory. Unconfigured optional evidence is skipped; supplied but invalid evidence blocks preflight. No dataset is downloaded or moved by the software.

## Acceptance status and Phase 12 boundary

The software interfaces, training/calibration/evidence workflows and synthetic contracts are implemented in this branch. Empirical gates remain until external inputs exist:

1. Phase 6: reviewed subtype COCO annotations and actual train/validation/test run.
2. Phase 7: actual U-Net/SegFormer training and comparison on the local MSPS archive.
3. Phase 8: physical target measurements and independent checks from the actual imaging setup.
4. Phase 9: reviewed finger/busbar/interruption masks and independent electrical confirmation for electrical state claims.
5. Phase 10: paired measured-power observations from enough independent specimens under one protocol/instrument calibration; external-site validation is required before generalization claims.
6. Phase 11: actual GenICam device/CTI HIL and sustained throughput/stress acceptance.

Phase 12 optimization is intentionally not included here.
