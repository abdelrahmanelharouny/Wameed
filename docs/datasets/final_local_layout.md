# Final Local Dataset Layout — Wameed

This is the one source of truth for placing the selected datasets. The application and training scripts read these paths; do not rename source files or modify native masks/labels.

    data/
      raw/
        elpv/
          labels.csv
          images/
            cell0001.png
            ...
        msps/
          train/
            images/
            masks/
          test/
            images/
            masks/
        supsi/
          PV_EL_HDR_BW_Test_DB/
            data/
              ELPV_DATA_SMALL.CSV
            images/
              EL/
              BW/
              HDR/
      local/
        phase4.3/
          camera-a/
            quality_reference_manifest.json
            imaging_reference_manifest.json
            images/
      annotations/
        topology/
          manifest.json
          samples/
            <sample-id>_fingers.png
            <sample-id>_busbars.png
            <sample-id>_reviewed_interruption.png
        electrical/
          measurement_pairs.json

## Selected sources and consumers

| Source | Used for | Not used for |
|---|---|---|
| ELPV | Phase 5 ordinal cell-severity baseline | Physical defect-type recognition, watts prediction |
| MSPS | Phase 6 one-class detection and Phase 7 binary region segmentation | Fine-grained defect classes, electrical measurements |
| SUPSI | Protocol-bound measured electrical proof-of-concept / measurement metadata | Independent specimen-level generalization; it has only two physical cells |
| Camera reference captures | Phase 4.3 camera-profile calibration and real image validation | Replacing ELPV/MSPS model train/test splits |
| Reviewed topology annotations | Phase 9 topology candidate checks | Automatic C06 electrical disconnection diagnosis |

PVEL-AD is not part of the first consolidated run. It remains blocked until written access and licence terms are clear. UCF-EL-Defect and BenchmarkELimages also remain excluded until their licence/schema audits are complete.

## Place ELPV

Install the official non-commercial research package and copy its data folder as specified by the official source:

    pip install elpv-dataset
    # Copy elpv_dataset/data/* into data/raw/elpv/

The Wameed ELPV adapter expects data/raw/elpv/labels.csv and image paths referenced by that file. ELPV images are CC BY-NC-SA 4.0; do not use them commercially without additional permission.

## Place MSPS

Download the release linked from DOI 10.5281/zenodo.21549573 and extract into the four folders shown above. Preserve filename stems between each image and mask. The full training pipeline checks the 1,000/500 split, dimensions, pairing and exact image hashes before training.

## Place SUPSI

Download the official archive from Mendeley DOI 10.17632/pxyzzkbs4b.1 and extract the dataset so its root is data/raw/supsi/PV_EL_HDR_BW_Test_DB/. The adapter expects data/ELPV_DATA_SMALL.CSV and images/EL, images/BW, images/HDR. The dataset's 84 sets represent repeated states from two physical cells; this is a narrow protocol-specific proof-of-concept, not a population benchmark.

## Optional camera and annotation evidence

The camera-reference manifests must follow docs/imaging/phase4.3_reference_capture_manifest.md. Topology annotations must be independently reviewed, contain separate finger and busbar masks, and use only separately reviewed interruption masks. Electrical comparison records must include complete specimen/condition/protocol/calibration/timestamp provenance.

## Preflight

Run this after placing the datasets:

    python scripts/preflight_datasets.py

This command does not download, move, rewrite, or commit datasets. It checks required ELPV/MSPS/SUPSI adapters and reports optional evidence separately. The one-shot run is available through scripts/run_wameed_all.py after all required local datasets pass preflight.

## One-shot run

    python scripts/preflight_datasets.py
    python scripts/run_wameed_all.py --preflight-only
    python scripts/run_wameed_all.py --device auto

The runner executes the configured software workflows in dependency order. It atomically journals each step before and after execution, streams stdout/stderr to per-step logs, enforces a configurable timeout, and records command, timing, return code, skipped evidence gate and failure under model_artifacts/full_runs/<run-id>/. ELPV/SUPSI audit reports and ELPV split manifests are run-scoped; Phase 5 consumes the manifests from that same run. It does not download or modify source datasets. The runner does not automatically resume a failed run; it preserves the partial journal and requires a fresh run directory unless a phase-specific recovery procedure independently validates existing checkpoints and inputs.


## Additional local evidence for Phases 6, 8, 9 and 10

These inputs stay outside Git under data/ and remain optional during the first dataset placement. If supplied, preflight validates the declared schemas before the runner consumes them.

    data/
      annotations/
        detection/
          train/
            images/
            instances.json
          test/
            images/
            instances.json
        topology/
          manifest.json
          samples/
            <sample-id>_fingers.png
            <sample-id>_busbars.png
            <sample-id>_reviewed_interruption.png
        electrical/
          measurement_pairs.json
          phase10_feature_review.json
          crack_masks/
            <sample-id>_cracks.png
          power_loss_calibration.json  # legacy direct-feature input only
      local/
        phase8/
          calibration_control_points.json
          cell_grid.json

### Phase 6 reviewed multi-class boxes

The COCO train and test manifests are separate. Every image entry must include a stable specimen_group identifying the physical cell/module, not a crop name. A physical specimen must not occur in both train/validation and held-out test. The required categories are:

| COCO category | Annotation meaning |
|---|---|
| micro_crack | Visible linear fissure within the cell area; annotate the instance/branch consistently with the annotation guide. |
| finger_interruption | A visibly interrupted or missing finger-metallization segment. |
| busbar_defect | Visible break, interruption or physical defect in a busbar region. |
| dark_inactive_region | A dark region judged by a reviewer to be a visual defect candidate; this is not electrical proof of an inactive region. |

COCO bbox values use [x, y, width, height] in pixels. Keep category IDs stable in both manifests. Use human review and record image provenance. Do not convert an MSPS binary defect-region mask into subtype labels automatically. The training command requires the declared categories and at least three distinct specimen groups in the training pool; the held-out test manifest must contain every class and have no specimen overlap.

Run:

    python scripts/train_phase6_multiclass_coco.py --train-images data/annotations/detection/train/images --train-annotations data/annotations/detection/train/instances.json --test-images data/annotations/detection/test/images --test-annotations data/annotations/detection/test/instances.json

The report includes per-class AP50/AP50:95 and recall for small, medium and large ground-truth boxes using pixel-area bands (<32², 32²–96², >=96²). The size-binned recall is supplementary; elongated cracks need class-wise AP review because box area alone may not characterize their difficulty.

### Phase 8 physical calibration

calibration_control_points.json must contain independently measured points on a planar reference target in the same imaging plane as the masks. Include at least four non-collinear fit points and four independent check points:

    {
      "pixel_points": [[100,100], [900,100], [900,700], [100,700]],
      "physical_points_mm": [[0,0], [200,0], [200,150], [0,150]],
      "check_pixel_points": [[300,250], [700,250], [700,550], [300,550]],
      "check_physical_points_mm": [[50,37.5], [150,37.5], [150,112.5], [50,112.5]],
      "image_shape_hw": [800, 1000],
      "source_image_sha256": "<sha256-of-the-calibration-reference-image>",
      "reference_description": "traceable planar fiducial target with 200 x 150 mm measured dimensions",
      "coordinate_frame": "module_plane_mm",
      "max_rms_error_mm": 0.5,
      "max_check_error_mm": 0.75,
      "target_uncertainty_mm": 0.1
    }

The numbers are a format example only; replace them with measurements from the real target. Never derive physical size from the image itself. The calibration artifact records fit/check residuals, source image digest, homography and a record-integrity digest.

Optional cell_grid.json maps module-plane coordinates into row/column cell IDs:

    {
      "origin_x_mm": 0.0,
      "origin_y_mm": 0.0,
      "columns": 6,
      "rows": 10,
      "cell_width_mm": 156.75,
      "cell_height_mm": 156.75,
      "gap_x_mm": 2.0,
      "gap_y_mm": 2.0,
      "module_id": "module-001"
    }

Run calibration and mask measurement:

    python scripts/calibrate_phase8.py data/local/phase8/calibration_control_points.json
    python scripts/measure_phase8_masks.py --experiment-dir <selected-phase7-run> --calibration model_artifacts/phase8/calibration.json --cell-grid data/local/phase8/cell_grid.json --output model_artifacts/phase8/geometry.json

The calibrated area/perimeter/skeleton length and cell assignment are visual geometry. No Phase 8 output is called electrically inactive area or power loss without separate evidence.

### Phase 10 feature review and evidence assembly

The preferred Phase 10 path assembles its training input from the calibrated Phase 8 report, the reviewed Phase 9 graph report and the electrical measurement pairs. Every measurement-pair object must carry a top-level sample_id matching the Phase 8 geometry result, Phase 9 topology result and one feature-review row. Repeated electrical pairs may reference the same visual sample, but their reference and observed readings must remain distinct and share specimen, condition, protocol and instrument-calibration provenance.

phase10_feature_review.json uses schema wameed.phase10-feature-review.v1:

    {
      "schema_version": "wameed.phase10-feature-review.v1",
      "calibration_id": "cal-<id-from-phase8>",
      "samples": [{
        "sample_id": "cell-001",
        "specimen_id": "physical-cell-001",
        "cell_id": "R01C01",
        "review_status": "REVIEWED",
        "reviewer_id": "reviewer-01",
        "geometry_review_status": "REVIEWED",
        "geometry_reviewer_id": "geometry-reviewer-01",
        "crack_mask_path": "crack_masks/cell-001_cracks.png",
        "crack_mask_sha256": "<sha256-of-reviewed-crack-only-mask>",
        "expected_finger_count": 120,
        "interrupted_finger_count": 2,
        "disconnected_finger_count": 1,
        "busbar_discontinuity_count": 0
      }]
    }

The Phase 8 defect mask must be explicitly reviewed through geometry_review_status and geometry_reviewer_id; the report carries its source-file SHA-256 and the assembler verifies that hash again. The crack mask must contain reviewed crack annotations only; it is not the generic Phase 7 defect mask. The assembler verifies its SHA-256, measures its skeleton length using the same accepted planar calibration, and normalizes that length by the physical target-cell diagonal. Phase 8's calibrated visual defect area is divided by measured cell width × height. The interrupted/disconnected counts and expected-finger denominator, plus the busbar discontinuity count, are explicit reviewer inputs. Phase 9 graph counts and unconnected busbar-pair observations are attached as audit evidence, but they are not treated as electrical continuity proof or silently substituted for reviewed counts.

The assembler rejects missing sample IDs, specimen mismatches, cross-cell masks, calibration mismatches, unsupported topology electrical assertions, stale crack-mask hashes and insufficient/invalid electrical records. The preferred workflow is:

    python scripts/build_phase10_power_features.py --geometry-report model_artifacts/full_runs/<run-id>/phase8_calibrated_geometry.json --topology-report model_artifacts/full_runs/<run-id>/phase9_10_evidence/phase9_topology_report.json --feature-review data/annotations/electrical/phase10_feature_review.json --measurement-pairs data/annotations/electrical/measurement_pairs.json --calibration model_artifacts/full_runs/<run-id>/phase8_calibration.json --output model_artifacts/phase10/power_loss_input.json
    python scripts/calibrate_phase10_power_model.py model_artifacts/phase10/power_loss_input.json

The one-shot runner performs this assembly automatically when phase10_feature_review.json is present. The older power_loss_calibration.json remains supported as a legacy direct-feature input; it bypasses the Phase 8/9 join and should only be used when its feature provenance has been independently verified.

### Legacy direct-feature Phase 10 input

power_loss_calibration.json remains supported as a legacy input that already contains manually prepared features. It bypasses the automatic Phase 8/9 evidence join above. The preferred route is phase10_feature_review.json plus sample-linked measurement_pairs.json.

The legacy power_loss_calibration.json uses schema wameed.power-loss-calibration-input.v1 and contains a samples array. Every row represents a reference/damaged pair from the same physical specimen and same condition. Required fields:

- specimen_id, measurement_id
- reference_power_w, observed_power_w
- reference_uncertainty_w, observed_uncertainty_w
- reference_protocol_id, observed_protocol_id
- reference_instrument_calibration_id, observed_instrument_calibration_id
- features: defect_area_fraction, crack_length_mm_per_cell_diagonal, interrupted_finger_fraction, disconnected_finger_fraction, busbar_discontinuity_count

All rows in one calibration set must use one protocol, one measurement condition and one instrument calibration. Feature values must come from the same specimen/condition's reviewed Phase 8/9 evidence; a generic MSPS binary defect mask must not be re-labelled as a crack or an electrical interruption. Prediction calls must repeat the exact protocol and instrument-calibration IDs, and must use a condition ID that appeared in the calibrated paired samples. The workflow requires at least eight independent physical specimens, a full-rank visual-feature design and at least two held-out specimens. Splitting is by specimen_id, not by image or repeated state. Eight is a minimum software gate, not a claim of statistical sufficiency for every study.

Run:

    python scripts/preflight_datasets.py --require-power-loss-calibration
    python scripts/calibrate_phase10_power_model.py data/annotations/electrical/power_loss_calibration.json

SUPSI remains a descriptive two-cell proof-of-concept. Its repeated measurement sets do not satisfy the independent-specimen requirement and must not train a generalizable model.

### Phase 11 real GenICam camera

Install the optional camera adapter and configure the vendor CTI producer file and camera serial:

    pip install -e ".[genicam,imaging]"
    $env:WAMEED_GENICAM_CTI = "C:\path\to\vendor.cti"
    $env:WAMEED_GENICAM_SERIAL = "CAMERA-SERIAL"
    python scripts/run_genicam_capture.py --captures 10 --config configs/imaging/elpv.yaml

The generic adapter accepts unpacked Mono8 and Mono16 only. Packed/Bayer formats and padded rows are rejected deliberately instead of being reinterpreted. The hardware-in-the-loop test is:

    pytest -q tests/test_phase11_genicam_hil.py

The test skips unless both GenICam environment variables point to a real device on that host. A successful run validates the specific camera/CTI/configuration path only. Sustained throughput, trigger timing, exposure repeatability, thermal behavior and production reliability need a device-specific acceptance campaign.
