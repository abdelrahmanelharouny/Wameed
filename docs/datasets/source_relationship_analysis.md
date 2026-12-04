# Source Relationship & Leakage Analysis

**Date:** 2026-12-04 · **Purpose:** prevent train/test leakage from hidden dataset relationships (master §10.5; kickoff §5.5).

## 1. Relationship map (verified where noted)

```
ELPV (ZAE Bayern, 2,624 cells, 44 modules)  [VERIFIED: official README + PyPI wheel]
 ├── Solar-Cell-Segmentation-Dataset  [VERIFIED: README states masks for elpv images]
 └── BenchmarkELimages (public sources include ZAE Bayern)  [VERIFIED: README]
CWRU SDLE OSF 4qrtv  [VERIFIED: public CC BY 4.0, files currently unavailable]
 └── BenchmarkELimages (public source)  [VERIFIED: README]
PVEL-AD (Hebei UT + Beihang)  [VERIFIED README: 12 classes, request form]
 └── PVEL-S (Kaggle)  [PARTIALLY VERIFIED: Kaggle description; hash-level link to PVEL-AD NOT yet verified]
SUPSI PV_EL_HDR_BW  [VERIFIED: Mendeley, standalone; 84 progressive damage states, single cell type]
```

## 2. Concrete leakage risks & governance

| # | Risk | Rule (enforced by) |
| --- | --- | --- |
| L1 | **Solar-Cell-Seg masks + ELPV images are the same cells.** Using ELPV as an independent test set after training on Solar-Cell-Seg masks is leakage. | Both map to registry family `elpv`; a single combined experiment must use ONE split shared by both, or derive masks only for training folds. |
| L2 | **BenchmarkELimages contains images sourced from ZAE (ELPV family) and CWRU.** Cross-dataset evaluation against ELPV can double-count cells. | Before any cross-source evaluation: hash-overlap scan between local copies (`wameed.data.audit` + `find_exact_duplicates` across roots). |
| L3 | **BenchmarkELimages train folders contain augmented copies** (flip/rotate/mirror, verified from README). | Augmented copies never enter validation/test; treat augmented files as the same group as their originals. |
| L4 | **PVEL-S may be derived from PVEL-AD** (12-class defect taxonomy overlap suggests relation). | After access: SHA-256 overlap scan between PVEL-S images and PVEL-AD images; if related → single family for splitting. |
| L5 | **SUPSI sequential damage states** (84 states on ~2 cells). | Treat as ONE physical group per specimen for any split; never as 84 independent samples; use for calibration transfer, not population benchmarks. |
| L6 | **ELPV has no module IDs.** 44-module origin is documented but not per-image; module-level group split is impossible. | Stratify splits by (defect_probability, module_type) with fixed seed; document the limitation in every experiment record. |
| L7 | **Future Wameed field captures** reuse none of the public datasets' identities. | Field pilot data is always `External Test / Field Pilot` partition. |

## 3. Split policy defaults (implemented in `wameed.data.splits`)
- Default: group-aware split with `group_key` = physical source identity where available; else stratified deterministic split with recorded seed + manifest.
- Every split writes an immutable JSON manifest (seed, ratios, group assignment, sizes) and is validated for: unknown/duplicate sample ids, group spanning, and **identical-content (SHA-256) leakage across splits**.
- Official source splits (UCF train/test lists, Benchmark train/val/test folders) are preserved and used for like-for-like comparison; an additional stricter group split is generated alongside.
