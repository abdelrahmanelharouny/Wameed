# Dataset Card — SUPSI PV_EL_HDR_BW_Test_DB (supsi_pv_el_hdr_bw)

| Field | Value |
| --- | --- |
| Registry ID | `supsi_pv_el_hdr_bw` |
| Source | https://data.mendeley.com/datasets/pxyzzkbs4b.1 (DOI 10.17632/pxyzzkbs4b.1); paper: Polenghi et al., *Data in Brief* 68, 113109, 2026, DOI 10.1016/j.dib.2026.113109 |
| License | **CC BY 4.0** — verified 2026-12-04 |
| Access status | **Open download, 1.28 GB** — verified 2026-12-04 |
| Local status | **Downloaded + audited 2026-12-04** — `data/raw/supsi/PV_EL_HDR_BW_Test_DB`; archive SHA-256 `b24ce781...d95ab7427` (1,374,422,303 bytes) |

## Content (verified from Mendeley page 2026-12-04 + local audit)
- 252 images = **84 experimental 3-image sets**: EL (near-IR electroluminescence), BW (near-IR b/w), HDR (visible); naming `<CellID>_<DamageID>_<EL|BN|HDR>_rt_cr.png`, `_rt_cr` = rectified/cropped for EL↔BW pixel correspondence
- CSV/TXT metadata: **voltage, current, power output measurements** + verbal damage descriptions + incremental-damage bounding boxes
- **Two polycrystalline cells** (`0.1`, `0.2`): local audit counts 0.1 → 38 sets, 0.2 → 46 sets; every set has EL+BW+HDR on disk
- Degradation levels present: none/light/minor/moderate/severe/critical/Catastrophic (+ soiling low/medium/high); protocol power loss 0–100% (mean 30.3%); V_EL ∈ {6.8, 7.1, 7.27, 8.0, 8.7, 9.3, 9.7} V
- Integrity: 0 corrupt, 0 exact duplicates (wameed.data.audit); loader `wameed.data.loaders.supsi` integration-tested on the real files

## Wameed role
Power-loss calibration proof-of-concept (Phase 10); visual↔electrical transfer study; ground truth for `measured output power under the dataset protocol`.

## Limitations
- Very few **physical specimens** — the 84 damage states are sequential conditions on two cells. NEVER 84 independent samples (relationship rule L5).
- Power labels are valid only under the dataset's lab protocol; not a population benchmark; no generalization claims.
- `Degradation_level` strings are inconsistently cased in the source CSV; preserved verbatim (DATA-005), normalize at analysis time only.
