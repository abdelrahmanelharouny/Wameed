# Wameed Canonical Defect Ontology — v1.0.0

**Status:** v1.0.0 implemented in `configs/ontology/wameed_ontology_v1.yaml` + `src/wameed/annotations/ontology.py`; validated by tests (17 classes, epistemic discipline enforced).
Provenance: master reference §11.2 (Layers A/B/C), refined with class IDs and observed/inferred tagging.

## Structure

### Layer A — Cell Structure (observed; ROI/geometry basis)
| ID | Class | Annotation types | Notes |
| --- | --- | --- | --- |
| A01 | cell_boundary | polygon, mask | Defines ROI; frame/background excluded from metrics |
| A02 | busbar | mask, polygon | Never counted as defect pixels |
| A03 | finger | mask, polygon | Thin structure — annotation quality critical |
| A04 | interconnect_solder_region | mask, region_flag | Cell-to-cell attachment region |
| A05 | active_silicon_area | mask, polygon | Denominator for `inactive_area_ratio` |

### Layer B — Physical Defects (observed)
| ID | Class | Notes |
| --- | --- | --- |
| B01 | crack | Thin-structure; geometry recorded separately from presence |
| B02 | star_crack | Radiating pattern |
| B03 | fragment_corner_damage | Missing/detached wafer pieces |
| B04 | corrosion | Distinguish from optical artifacts |
| B05 | scratch_abrasion | Distinct from crack network |
| B06 | printing_contact_anomaly | Umbrella for printing-process anomalies (thick lines, misprints, dislocations) pending finer taxonomy |

### Layer C — Electrical Appearance / Inferred Impact
| ID | Class | Epistemic status | Notes |
| --- | --- | --- | --- |
| C01 | dark_inactive_candidate | **observed (candidate only)** | Criterion-based low-emission region; never auto-promoted |
| C02 | finger_interruption | observed | Visible discontinuity of finger path |
| C03 | interconnect_interruption | observed | Visible discontinuity of interconnect |
| C04 | black_core | observed | Must be separated from exposure/optical artifacts |
| C05 | short_circuit_appearance_candidate | observed (candidate only) | Confirmation needs electrical evidence |
| C06 | electrically_disconnected_component | **inferred** | Requires topology analysis and/or measurement — never asserted from pixels alone |

## Epistemic discipline (enforced in code)
- `Ontology.validate()` rejects: duplicate IDs, inferred classes outside Layer C, missing definitions, invalid annotation types.
- `LabelMapping.validate()` rejects: unknown canonical IDs, attribute entries carrying class IDs, label entries without rationale; `apply()` refuses to resolve excluded/pending entries.
- Wording rule: models output `*_candidate` / observed classes; "electrically isolated/disconnected" claims require connectivity + measurement support (`Observed_Class` vs `Inferred_Electrical_State`, master §11.3).

## Versioning
Any change to classes/definitions bumps the ontology version; mappings pin their compatible ontology version and are validated at load (`ontology_version` mismatch = error). Native dataset labels are NEVER edited — mapping is an overlay.
