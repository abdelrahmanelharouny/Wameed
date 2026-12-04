# Dataset Card — PVEL-AD (pvel_ad)

| Field | Value |
| --- | --- |
| Registry ID | `pvel_ad` |
| Source | https://github.com/binyisu/PVEL-AD |
| License | **Restricted: signed request form** (institutional email; no Gmail/QQ). Joint release: Hebei University of Technology + Beihang University |
| Access status | Request-required; public Google Drive link added 2026-01-30 but **terms unclear — treat as restricted** |
| Local status | Not downloaded |

## Content (verified from official README, 2026-12-04)
- 36,543 NIR EL images; 40,358 ground-truth **bounding boxes**; 12 defect categories; anomaly-free class included
- Per-class trainval/test table (boxes): finger 2958/22638, crack 1260/2797, black_core 1028/3877, thick_line 981/1585, horizontal_dislocation 798/1582, short_circuit 492/1215, vertical_dislocation 137/271, star_crack 135/83, printing_error 32/48, **corner 9/12, fragment 7/5, scratch 5/3** — extreme long tail
- Test-set evaluation historically via Kaggle competition `pvelad`; test annotations now also public per README news
- Paper: Su, Zhou, Chen, "PVEL-AD: A Large-Scale Open-World Dataset for Photovoltaic Cell Anomaly Detection," IEEE TII, DOI 10.1109/TII.2022.3162846

## Wameed role
Object detection baseline; class-level localization; long-tail methodology study. Native 12 classes mapped (tentative) in `configs/label_mappings/pvel_ad.yaml`.

## Limitations
Boxes ≠ masks (never defect areas); rare classes (≤10 trainval boxes) cannot support general claims; license must be confirmed in writing before any use despite public link.
