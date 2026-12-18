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

The runner executes the configured software workflows in dependency order and records each command, log, skipped evidence gate, and failure under model_artifacts/full_runs/<run-id>/. It does not download or modify source datasets.
