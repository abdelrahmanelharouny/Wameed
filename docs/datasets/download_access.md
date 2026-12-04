# Dataset Download & Access Procedures

**Date:** 2026-12-04 · **Rule:** download only what is legally accessible; record status in the registry; never redistribute; never bypass restrictions.

| Dataset | Official channel | Procedure | Status |
| --- | --- | --- | --- |
| **ELPV** | GitHub repo + official `elpv-dataset` **PyPI wheel** (repo git tree contains no images) | `pip install elpv-dataset` → copy `elpv_dataset/data/` (labels.csv + images/) to `data/raw/elpv/`; or `from elpv_dataset.utils import load_dataset` | **DONE 2026-12-04** (92 MB, 2,624 images) — license CC BY-NC-SA 4.0: research use only; commercial use requires owner contact |
| **UCF-EL-Defect** | GitHub `ucf-photovoltaics/UCF-EL-Defect` | `git clone https://github.com/ucf-photovoltaics/UCF-EL-Defect` into `data/raw/ucf_el_defect/`; inspect annotations.csv | Not downloaded — **license review required first** (none stated in README) |
| **BenchmarkELimages** | GitHub `TheMakiran/BenchmarkELimages`; unlabelled set via Dropbox link in README | Clone repo for labelled datasets (`dataset_20211104` first); unlabelled via the linked Dropbox | Not downloaded — license review required; pin ONE dated version |
| **PVEL-AD** | Signed request form (institutional email) to subinyi@vip.qq.com; public GDrive link posted 2026-01-30 | Fill "Industrial Datasets Request Form" (hand-signed); request access as project, not personal account | **Blocked pending license clarity** — GDrive link exists publicly but terms remain unclear; do not use until written confirmation |
| **PVEL-S (Kaggle bundle)** | Kaggle dataset page (account required) | Download after license clarification (Kaggle lists "Unknown") + Kaggle account | Not downloaded |
| **SUPSI PV_EL_HDR_BW** | Mendeley Data `10.17632/pxyzzkbs4b.1` — CC BY 4.0, open, 1.28 GB | Official Mendeley "download all" zip (`https://data.mendeley.com/public-api/zip/pxyzzkbs4b/download/1`, resumable script: `scripts/data_audit/download_supsi.sh`) → unzip to `data/raw/supsi/`; audit via `python scripts/data_audit/audit_supsi.py` | **DONE 2026-12-04** — zip SHA-256 `b24ce781...d95ab7427` (1,374,422,303 bytes); 252 images 0 corrupt 0 duplicates; 84 sets (0.1: 38, 0.2: 46); loader + integration test implemented |
| **DuraMat crack benchmark** | datahub.duramat.org (DOI 10.21948/1871275) | Manual browser download (automated fetch rejected by bot protection) | Pending manual check |
| **CWRU SDLE (OSF 4qrtv)** | OSF project page | **Re-check availability** — page is public (CC BY 4.0) but currently shows no files | Blocked (2026-12-04) |
| **Solar-Cell-Seg** | GitHub `Devsingh640/Solar-Cell-Segmentation-Dataset` | Clone; CC BY-NC-SA 4.0; **derived from ELPV** | Not downloaded — only with split governance (see relationships doc) |
| **Jülich/ZAE** | DOI 10.26165/JUELICH-DATA/GCBNMA | **Dead link (404, verified 2026-12-04)** — do not rely; ELPV provenance is fully covered by the official ZAE channel | Closed |

## Integrity procedure after each download
1. `python -m wameed.data.audit <root> -o data/manifests/<id>/audit_report.json`
2. Record counts/duplicates/corruption in the dataset card; update registry `download_status`.
3. Store the dataset's own split/annotation files unmodified under `data/raw/`.
4. Never commit images/masks; commit only aggregate manifests (see `data/README.md`).
