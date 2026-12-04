# Dataset Card — PVEL-S Kaggle bundle (pvel_s)

| Field | Value |
| --- | --- |
| Registry ID | `pvel_s` |
| Source | https://www.kaggle.com/datasets/yaozhang01182010/dataset-of-solar-cells-defect-segmentation |
| License | **"Unknown" on Kaggle — review required** |
| Access status | Open with Kaggle account — verified 2026-12-04 |
| Local status | Not downloaded |

## Content (verified from Kaggle page, 2026-12-04)
Bundle of **three** segmentation sets (3,140 files total):
1. **SolarCells**: 190 mono-crystalline EL defect images (448×448) — 133 train / 57 test
2. **SolarCells-S**: 36 images expanded to 125 train / 55 test **via augmentation** (rotate 180°, mirror, darken, brighten) — leakage rule L3 applies
3. **PVEL-S**: 1,200 poly-crystalline defect images — 840 / 360, with refined labels; defects span 12 categories (cracks, broken grids, black cores, thick lines, ...)

## Wameed role
Fine-detail segmentation experiments (provisional only).

## Limitations
License unknown; three datasets bundled in one package (must be loaded as separate families); relationship to PVEL-AD **not yet hash-verified** (relationships doc L4); master reference notes reported 1024×1024 variants — resolution must be checked from actual files, not descriptions.
