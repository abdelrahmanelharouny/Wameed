# Dataset Card — SUPSI PV_EL_HDR_BW_Test_DB (supsi_pv_el_hdr_bw)

| Field | Value |
| --- | --- |
| Registry ID | `supsi_pv_el_hdr_bw` |
| Source | https://data.mendeley.com/datasets/pxyzzkbs4b.1 (DOI 10.17632/pxyzzkbs4b.1); paper: Polenghi et al., *Data in Brief* 68, 113109, 2026, DOI 10.1016/j.dib.2026.113109 |
| License | **CC BY 4.0** — verified 2026-12-04 |
| Access status | **Open download, 1.28 GB** — verified 2026-12-04 |
| Local status | Not downloaded — **highest priority next** (only source pairing EL images with electrical measurements) |

## Content (verified from Mendeley page, 2026-12-04)
- 252 images = **84 experimental 3-image sets**: EL (near-IR electroluminescence), BW (near-IR b/w), HDR (visible)
- CSV/TXT metadata: **voltage, current, power output measurements** + verbal damage descriptions
- **Single polycrystalline cell type**: DAUERHAFT AP130X150MM (130×150 mm, 4.5 Wp); 80 h experiments across 60 days; progressive induced damage states
- Provided "as-is"; users responsible for validation/interpretation

## Wameed role
Power-loss calibration proof-of-concept (Phase 10); visual↔electrical transfer study; ground truth for `measured output power under the dataset protocol`.

## Limitations
- Very few **physical specimens** — the 84 damage states are sequential conditions on the same cell(s) (master reference: two cells; Mendeley page: single cell type). NEVER 84 independent samples (relationship rule L5).
- Power labels are valid only under the dataset's lab protocol; not a population benchmark; no generalization claims.
