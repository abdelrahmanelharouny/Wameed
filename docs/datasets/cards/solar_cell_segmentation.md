# Dataset Card — Solar-Cell-Segmentation-Dataset (solar_cell_segmentation)

| Field | Value |
| --- | --- |
| Registry ID | `solar_cell_segmentation` |
| Source | https://github.com/Devsingh640/Solar-Cell-Segmentation-Dataset |
| License | **CC BY-NC-SA 4.0** (verified from README, 2026-12-04); commercial use → contact owner |
| Access status | Open GitHub repo — verified 2026-12-04 |
| Local status | Not downloaded |

## Content (verified from official README, 2026-12-04)
- Segmentation **masks published for elpv-dataset cell images** (README presents "Overview image of elpv-dataset" and "respective ground truth for elpv dataset")
- Cites the ELPV publications (Buerhop-Lutz 2018; Deitsch 2018/2019)

## Wameed role
Derived segmentation experiments on ELPV images — **never an independent test set** for models trained on ELPV data (relationship rule L1).

## Limitations
Same underlying images as ELPV → any train/test combination with ELPV must be governed by a single shared split; mask quality must be validated against native images before use; non-commercial license.
