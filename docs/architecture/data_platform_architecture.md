# Data Platform Architecture (Phase 3)

**Status:** implemented core (registry, audit, loaders, ontology/mapping, splits, duplicates, visualization) + tests (57 passing).

## 1. Principles (master §9.1, §10)
- Modular monolith; data engineering is a first-class layer feeding all later ML phases.
- **Raw immutability:** `data/raw/` is never modified; all derivation is re-generable.
- **Provenance everywhere:** every sample carries dataset id + native path; every manifest carries hashes/seeds.
- **Native label preservation:** canonical mapping is an overlay layer, never an in-place transformation.

## 2. Data flow

```
Official sources (GitHub/PyPI/Mendeley/Kaggle/datahub)
        │  download per docs/datasets/download_access.md (license-checked)
        ▼
data/raw/<dataset_id>/                    (gitignored, immutable)
        │  wameed.data.audit  → data/manifests/<id>/audit_report.json
        │  (inventory, SHA-256, duplicates, corruption, dims, bit depth)
        ▼
DatasetAdapter (wameed.data.loaders)      → Sample[native_labels, provenance]
        │                                   + build_manifest() → data/manifests/<id>/
        ▼
LabelMapping (configs/label_mappings)     → canonical class ids (validated vs Ontology)
        │
        ▼
group_split (wameed.data.splits)          → split manifest (seed, groups, sizes)
        │  validate_split_manifest()      → leakage checks (group + SHA-256)
        ▼
training-ready samples (Phase 5+)
```

## 3. Module map (implemented)

| Module | Responsibility |
| --- | --- |
| `wameed.data.audit` | Inventory, SHA-256 streaming hashing, corruption detection (PIL strict open), exact-duplicate grouping, dimension/bit-depth histograms, JSON report + CLI |
| `wameed.data.loaders.base` | `Sample` (provenance + native labels + validation), `DatasetAdapter` ABC, `DatasetError` |
| `wameed.data.loaders.elpv` | Full ELPV adapter: strict labels.csv parsing, missing-image/non-numeric/bad-type errors, manifest with distributions + labels.csv hash + honest task note |
| `wameed.data.loaders.supsi` | Full SUPSI adapter: V/I/P measurement tables, degradation levels, damage bboxes, sibling EL/BW/HDR resolution, protocol-caveat labels, two-cell specimen warning |
| `wameed.data.duplicates` | Perceptual near-duplicate detection (aHash/dHash, configurable size; union-find clusters) feeding split governance |
| `wameed.data.registry` | Registry loader/validator for `docs/datasets/dataset_registry.yaml` (10 datasets; status enums; duplicate-ID detection) |
| `wameed.data.splits` | Group-aware deterministic splitting (seed, optional stratification), manifest, leakage validation incl. identical-content cross-split check |
| `wameed.data.visualize` | PIL-only overlays, boxes, distribution charts, contact sheets |
| `wameed.annotations.ontology` | Ontology loader/validator (17 classes, epistemic rules) |
| `wameed.annotations.mapping` | Native→canonical mapping loader/validator/applier |
| `wameed.hardware.camera` | CameraAdapter ABC + MockCamera + FileImageSource + metadata (mock-first strategy) |

## 4. Loader roadmap
- `supsi`: **implemented** (downloaded, audited, integration-tested on the real 252-image corpus).
- `ucf_el_defect`: polygon CSV — implement after download; native label strings confirmed from `annotations.csv` → promote mapping to approved.
- `benchmarkelimages`: indexed masks + class CSV; pin one dated version; augmented-in-train rule L3.
- `pvel_ad`: VOC-style boxes; blocked on license (DEP-002).
- `pvel_s`: after access; hash-overlap scan vs PVEL-AD (rule L4).
- `cwru_sdle_full_module`: blocked — no files on OSF.

## 5. Reproducibility contract
Any developer can: (1) obtain authorized data per `download_access.md`; (2) `pip install -e ".[dev]"`; (3) `python scripts/data_audit/audit_elpv.py` → identical manifests given identical source files (SHA-256 of labels.csv recorded); (4) run `python -m pytest` → all tests green. Commands, configs, and expected outputs are documented in the execution report.
