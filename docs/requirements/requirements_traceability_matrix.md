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
