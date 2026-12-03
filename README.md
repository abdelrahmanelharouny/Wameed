# Wameed — وميض

**Automated Real-Time Electroluminescence Solar Cell Diagnostics & Physics-Informed Power-Loss Estimation**

> *See the invisible. Understand the electrical impact.*

Wameed turns Electroluminescence (EL) images of photovoltaic cells/modules into traceable engineering diagnostics: image quality control → defect classification/detection/segmentation → geometric defect metrics → electrical connectivity analysis → **conditionally** calibrated power-loss estimation — with a hard rule that un-calibrated estimates are never presented as measured watts.

**Current status: Phase 0–3 (Planning & Foundation) implemented and tested.** Model training starts at Phase 5 per the roadmap — deliberately not before the data foundation is verified.

## Repository map

```
docs/
  project/          charter, scope, roles, research questions, governance, traceability map
  requirements/     SRS (FR/NFR/HW/ML/DATA/SAF) + traceability matrix
  datasets/         authoritative registry YAML, download/access procedures,
                    source-relationship & leakage analysis, 10 dataset cards
  hardware/         HW & imaging requirements, verified camera comparison,
                    acquisition protocol (SOP draft), camera abstraction spec, safety assessment
  annotation/       canonical defect ontology v1, annotation guidelines
  architecture/     data platform architecture
  decisions/        ADR-style decision log
configs/
  ontology/         wameed_ontology_v1.yaml (17 classes, 3 layers, observed/inferred discipline)
  label_mappings/   elpv, ucf_el_defect, pvel_ad (tentative), benchmarkelimages (pending audit)
src/wameed/
  data/             audit (hashing/dup/corruption), loaders (ELPV full), registry, group splits, visualization
  annotations/      ontology + label-mapping engine
  hardware/         CameraAdapter + MockCamera + FileImageSource (mock-first strategy)
  imaging/          reserved for Phase 4 (quality gates/preprocessing)
scripts/data_audit/ audit_elpv.py — reproduces the ELPV audit end-to-end
tests/              46 pytest tests (all passing)
reports/            phase0-3 execution report, ELPV audit summary
data/               datasets live OUTSIDE git (license + size); see data/README.md
```

## Quick start

```bash
pip install -e ".[dev]"      # Pillow + PyYAML + pytest
python -m pytest             # 46 tests
# reproduce the ELPV audit (requires the official dataset, see docs/datasets/download_access.md):
pip install elpv-dataset
python scripts/data_audit/audit_elpv.py
```

## Verified foundation facts (as of 2026-12-04)

- **ELPV** audited locally: 2,624 images, 0 corrupt, 0 exact duplicates; severity distribution 0.0→1508 / 0.33→295 / 0.67→106 / 1.0→715; mono 1074 / poly 1550. **License CC BY-NC-SA 4.0 — non-commercial.**
- **SUPSI** is CC BY 4.0, openly downloadable (1.28 GB) with real V/I/P measurements — the calibration dataset for Phase 10.
- **PVEL-AD** remains license-restricted (signed request form) despite a public Drive link; **CWRU OSF** currently lists no files; the cited **Jülich DOI is dead (404)**. All recorded in the registry.
- Sony IMX462 (NIR STARVIS) and Allied Vision Goldeye G-033 InGaAs (900–1700 nm) are the verified camera candidates; no purchase before the camera evaluation test (HW-015) and EE approval (G2).

## Ground rules (non-negotiable, from the master reference)

1. Dark-pixel ratio is never presented as power loss; watts only with calibration metadata (FR-013/ML-010).
2. Observed vs inferred discipline: the vision layer asserts candidate/observed classes; "electrically disconnected" requires topology + measurement (Ontology Layer C).
3. No dataset enters training without verified provenance, license, schema, and dedup (G1).
4. Datasets never enter git; only aggregate manifests are committed.
5. Safety decisions belong to qualified electrical engineers; software never authorizes energization (SAF-001/002).

## Documentation entry points

- Start: `docs/project/01_project_charter.md` → `docs/project/05_governance.md` (roadmap, gates, risks)
- Requirements: `docs/requirements/SRS.md`
- Data: `docs/datasets/dataset_registry.yaml` + `docs/datasets/download_access.md`
- Hardware: `docs/hardware/safety_assessment.md` (read before any hardware work)
- Execution evidence: `reports/phase0-3_execution_report.md`

## License

Repository code license: **TBD** (decision D-009 — team decision pending; no license file is committed to avoid implying rights). Dataset licenses are tracked per-dataset in the registry.
