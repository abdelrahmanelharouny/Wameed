# Dataset Card — UCF-EL-Defect (ucf_el_defect)

| Field | Value |
| --- | --- |
| Registry ID | `ucf_el_defect` |
| Source | https://github.com/ucf-photovoltaics/UCF-EL-Defect |
| License | **Not stated in README — requires review before use** |
| Access status | Open GitHub repo — verified 2026-12-04 |
| Local status | Not downloaded |

## Content (verified from official README, 2026-12-04)
- Individual cell images in `Test_Images/`; polygon annotations in `annotations.csv` (combined from multiple annotation sessions)
- Training scripts + images in `training/`; official paper split in `train_images.csv` / `test_images.csv`
- Defect families: **cracks, contact defects, interconnect issues, corrosion**
- Paper: Fioresi et al., "Automated Defect Detection and Localization in Photovoltaic Cells Using Semantic Segmentation of Electroluminescence Images", IEEE J. Photovoltaics 12(1), 2022, DOI 10.1109/JPHOTOV.2021.3131059

## Wameed role
Semantic segmentation baseline; canonical mapping drafted (`configs/label_mappings/ucf_el_defect.yaml`, status: tentative).

## Limitations
License unknown; total image count not locally verified (a 2026 publication reports 11,851 of 17,064 images used — treat as *reported subset* until counted); native label strings in annotations.csv must be read before mapping promotion to `approved`.
