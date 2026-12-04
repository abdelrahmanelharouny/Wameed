# Dataset Card — ELPV (elpv)

| Field | Value |
| --- | --- |
| Registry ID | `elpv` |
| Source | https://github.com/zae-bayern/elpv-dataset |
| Distribution | Official `elpv-dataset` PyPI wheel (images are NOT in the git tree) |
| License | **Images: CC BY-NC-SA 4.0** (non-commercial; commercial use → contact owners). Code: Apache-2.0 |
| Access status | Open (public repo + PyPI) — verified 2026-12-04 |
| Local status | **Downloaded** to `data/raw/elpv` via official wheel (92 MB) and audited |

## Content (verified from official README + local audit, 2026-12-04)
- 2,624 cell images, 300×300 px, 8-bit grayscale, from 44 modules (mono + poly)
- Normalized for size/perspective; lens distortion removed before extraction
- Labels (`labels.csv`): `defect_probability` ∈ {0.0, 0.33, 0.67, 1.0} + `module_type` ∈ {mono, poly}
- **Local audit:** 2,624 images, 0 corrupt, 0 exact duplicates; distribution: 0.0→1508, 0.33→295, 0.67→106, 1.0→715; mono 1074 / poly 1550

## Wameed role
Classification baseline (incl. HOG+SVM), cell-level severity as ordinal/regression target, domain baseline. **Not** a defect-type source: the label is a severity proxy, not a class (mapping = attributes only).

## Limitations
No defect-type classes; no per-image module identity (module-level group splits impossible — see relationships doc L6); non-commercial license constrains any productization.
