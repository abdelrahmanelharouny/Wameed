# Dataset Card — BenchmarkELimages (benchmarkelimages)

| Field | Value |
| --- | --- |
| Registry ID | `benchmarkelimages` |
| Source | https://github.com/TheMakiran/BenchmarkELimages |
| License | **Not stated in README — requires review** |
| Access status | Open GitHub repo — verified 2026-12-04 |
| Local status | Not downloaded |

## Content (verified from official README, 2026-12-04)
- `dataset_20211104`: **24 classes** (12 intrinsic wafer features + 12 extrinsic defects); roughly equal multi-/mono-crystalline
- Later versions add images/classes/corrections — **never mix dated versions**; class list + color index in `ListOfClassesAndColorCodes.csv` per version
- Structure: EL images train/val/test + indexed masks (0 = background) + RGB GIMP masks; **train folders include augmented copies** (flip/rotate/mirror)
- Unlabelled: >150,000 cell crops from 2,573 module EL images (Dropbox link); >2,000 from one supplier's 911 kWp rooftop install (CSIR, 2018)
- Sources: CSIR Energy Centre, CFV Labs, ARTsolar (private) + **CWRU SDLE and ZAE Bayern (public)** — see relationships doc L2/L3
- Citations: Pratt et al. 2021 (Renewable Energy 178), Pratt et al. 2023 (Systems and Soft Computing)

## Wameed role
Multiclass segmentation; ontology cross-check (Layer A/B classes map onto its intrinsic/extrinsic split); self-supervised pretraining pool.

## Limitations
License unknown; class mapping changes between versions; augmented-in-train leakage rule (L3) mandatory; mapping file deliberately EMPTY until native class list is read from the actual files.
