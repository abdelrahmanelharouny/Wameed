# Requirements Traceability Matrix (Phase 0–3 scope)

Full lifecycle matrix grows with each phase. Below: Phase 0–3 coverage — every implemented artifact traced to requirements and master-reference sections.

| Requirement | Master § | Artifact(s) | Evidence |
| --- | --- | --- | --- |
| DATA-001 registry | 10.1–10.4 | `docs/datasets/dataset_registry.yaml`, `src/wameed/data/registry.py` | `tests/test_registry.py` — 10 entries validated |
| DATA-002 licenses | 10.4 | Registry `license_status` per dataset; cards | ELPV/SolarSeg = CC BY-NC-SA (verified); SUPSI = CC BY 4.0 (verified) |
| DATA-003 dedup | 10.5 | `wameed.data.audit` | `tests/test_audit.py`; real ELPV audit: 0 duplicates |
| DATA-004 splits | 10.5–10.6 | `wameed.data.splits` | `tests/test_splits.py` — group integrity + hash-leak checks |
| DATA-005 native labels | 11.1 | `wameed.data.loaders.base.Sample` | loader tests: labels pass through unchanged |
| DATA-006 canonical mapping | 11.2 | `configs/ontology/...yaml`, `configs/label_mappings/*.yaml`, `wameed.annotations` | `tests/test_ontology.py`, `tests/test_label_mapping.py` |
| DATA-007 no data in git | 10.4 | `.gitignore`, `data/README.md` | data/raw excluded |
| DATA-008 audit reproducibility | 10.4 | `scripts/data_audit/audit_elpv.py` | executed 2026-12-04 (see report §V) |
| ML-007 splits/leakage | 12–13 | splits module + leakage validation | tests above |
| FR-003 metadata | 8.5 | `wameed.hardware.FrameMetadata` | `tests/test_camera.py` |
| HW-004/005 abstraction | 7.2 | `wameed.hardware.camera.CameraAdapter` + MockCamera + FileImageSource | `tests/test_camera.py` |
| FR-004 (design) | 8.3 | `src/wameed/imaging/` reserved; quality metrics specified in `acquisition_protocol.md` | P4 scope |
| SAF-002 boundary | 22.1 | camera package contains no electrical control | code inspection; safety assessment |
| G0 governance | 25–29 | `05_governance.md`, decision log | this matrix |

**Deferred (not Phase 0–3 scope):** FR-004/006 implementation (P4), FR-007..013 (P5–P10), FR-014..020 runtime (P11+), HW procurement (G2 gate).

---

# Phase 4.1 appendix (2026-12-05) — CV Pipeline Hardening & Verification

Phase 4.1 acceptance criteria (P41-001..020) traced to artifacts and executable evidence. Full per-criterion verdicts: `reports/phase4.1_acceptance_report.md` §5.

| Criterion | Artifact(s) | Executable evidence |
| --- | --- | --- |
| P41-001 enhancement propagation | `imaging/pipeline.py` (`ImageState`), D-014 | `tests/test_imaging_pipeline_state.py` (behavioral: cells/features differ with enhancement) |
| P41-002 source immutability | `ImageState.original` contract | bit-exact pre/post comparison, both modes |
| P41-003 feature config consistency | `imaging/features.py` shared contract | params recorded per stage/per cell; determinism test |
| P41-004 homography preserved | `report.rectification` (matrix+inverse+corners) | serialization round-trip test |
| P41-005 cells carry original coordinates | `grid.extract_cells(transform=...)` | polygon vs manual inverse-homography values |
| P41-006 structure crop-offset restoration | `coordinates.component_coordinate_record` | exact offset arithmetic + full-chain status tests |
| P41-007 independent geometry validation | `geometry.validate_homography_points` | synthetic internal landmarks; perturbed-H detection |
| P41-008 uint16 determinism | `io.convert_to_grayscale` + D-015 | fixed-range determinism + anti-observed-max test |
| P41-009 RGB/RGBA conversions | `io.convert_to_grayscale` | channel-order, alpha-drop, u16-RGB tests |
| P41-010 bit-depth semantics | provenance fields (D-015) | per-channel/total decomposition incl. u16 RGB=48 |
| P41-011 grid acceptance | `grid.detect_cell_grid` checks (D-017) | sliver-module test: count match refused |
| P41-012 structure assumptions documented | `structures.py` docstring + experiment | robustness manifest with degradation envelope |
| P41-013 failure behavior explicit | `imaging/errors.py` (D-018) | end-to-end policy tests per code |
| P41-014 partial/complete representation | `ProcessingReport.status/partial_results` | partial-run report test |
| P41-015 JSON serialization reliability | sanitizer + strict writes | NaN/inf/numpy hostile-payload tests |
| P41-016 new tests cover fixes | 8 new/extended test files | 73 new tests (200 total) |
| P41-017 regression suite executed | full run 2026-12-05 | 200 passed / 0 failed / 7 dataset-gated skips |
| P41-018 CI implemented | `.github/workflows/ci.yml` | **BLOCKED** — workflow file is not present in the branch; local ruff/pytest evidence is not a hosted CI run |
| P41-019 docs reflect implementation | spec rev 1.1, D-014..D-019, README | this matrix + reports |
| P41-020 acceptance + execution reports | `reports/phase4.1_*.md` | committed on `phase4.1-hardening` |
