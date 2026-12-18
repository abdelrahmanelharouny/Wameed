# Wameed — وميض

**Automated Real-Time Electroluminescence Solar Cell Diagnostics & Physics-Informed Power-Loss Estimation**

> *See the invisible. Understand the electrical impact.*

Wameed turns Electroluminescence (EL) images of photovoltaic cells/modules into traceable engineering diagnostics: image quality control → defect classification/detection/segmentation → geometric defect metrics → electrical connectivity analysis → **conditionally** calibrated power-loss estimation — with a hard rule that un-calibrated estimates are never presented as measured watts.

**Current status: Phase 0–3 + Phase 4 + Phase 4.1 are implemented on `phase4.1-hardening`.** The latest recorded local verification (2026-12-05) was 200 passed / 0 failed / 7 explicit dataset-gated skips; this is historical evidence, not a fresh run. Pre-Phase-5 repairs are being reviewed on `phase4.2-preflight-fixes`; those changes have not yet been executed through the test suite. Hosted GitHub Actions CI is **not active** because the workflow file is not yet present in the repository. Model training starts at Phase 5 after the preflight blockers are closed.

## Repository map

```
docs/
  project/          charter, scope, roles, research questions, governance, traceability map
  requirements/     SRS (FR/NFR/HW/ML/DATA/SAF) + traceability matrix
  datasets/         authoritative registry YAML, download/access procedures,
                    eligibility & readiness policy, source-relationship & leakage analysis, 10 dataset cards
  hardware/         HW & imaging requirements, verified camera comparison,
                    acquisition protocol (SOP draft), camera abstraction spec, safety assessment, G2 EE review checklist
  imaging/          Phase 4 pipeline specification (rev 1.1: image-state, coordinates,
                    intensity policy, failure policy — stage map + honesty limits)
  annotation/       canonical defect ontology v1, annotation guidelines
  architecture/     data platform architecture
  decisions/        ADR-style decision log (D-001..D-019)
configs/
  ontology/         wameed_ontology_v1.yaml (17 classes, 3 layers, observed/inferred discipline)
  label_mappings/   elpv, ucf_el_defect, pvel_ad (tentative), benchmarkelimages (pending audit)
  imaging/          pipeline configs (elpv, supsi, mock_module) + quality-gate thresholds (placeholder-v0, D-012)
src/wameed/
  data/             audit (hashing/dup/corruption), loaders (ELPV + SUPSI full), registry,
                    perceptual near-duplicate detection, group splits, visualization
  annotations/      ontology + label-mapping engine
  hardware/         CameraAdapter + MockCamera + FileImageSource (mock-first strategy)
  imaging/          Phase 4 + 4.1: Stage-0 validation + intensity/bit-depth policy (D-015),
                    quality gates (FR-004, documented interpretation limits D-019),
                    enhancement/denoise ops (source-preserving + crack-preservation metric),
                    boundary/homography rectification, coordinate reference system (D-016),
                    cell-grid detection & extraction (decomposed acceptance D-017),
                    busbar/finger detection (4-frame coordinates + detection quality),
                    HOG/LBP features (shared config contract D-014), explicit image-state
                    pipeline + failure classification (D-018) + strict-JSON processing reports
scripts/
  data_audit/       audit_elpv / audit_supsi / make_elpv_splits / download_supsi (reproducible end-to-end)
  experiments/      exp_denoise_preservation (Phase 4 gate evidence)
                    exp_structure_robustness (Phase 4.1 controlled detector envelope)
  benchmarks/       bench_imaging (P50/P95 latency + memory; no real-time claims)
tests/              automated pytest suite (including dataset-gated integration tests)
CI                  hosted GitHub Actions workflow pending; see Phase 4.1 execution report
reports/            phase0-3 execution, foundation closeout, ELPV/SUPSI audit summaries,
                    phase4 acceptance, benchmarks, denoise-preservation experiment,
                    phase4.1 acceptance + execution reports
data/               datasets live OUTSIDE git (license + size); see data/README.md
```

## Quick start

```bash
pip install -e ".[imaging,dev]"   # Pillow + PyYAML + numpy/cv2/skimage + pytest
python -m pytest                  # dataset-dependent tests auto-skip without authorized local copies
# reproduce the ELPV audit + splits (requires the official dataset, see docs/datasets/download_access.md):
pip install elpv-dataset
python scripts/data_audit/audit_elpv.py
python scripts/data_audit/make_elpv_splits.py
# Phase 4 gate evidence + benchmarks + Phase 4.1 robustness envelope:
python scripts/experiments/exp_denoise_preservation.py
python scripts/experiments/exp_structure_robustness.py
python scripts/benchmarks/bench_imaging.py
# run the imaging pipeline on one image:
python - <<'PY'
from wameed.imaging import run_file
report = run_file("data/raw/elpv/images/cell0001.png", "configs/imaging/elpv.yaml")
print(report.quality["status"], report.features["total_length"])
PY
```

## Verified foundation facts (as of 2026-12-04)

- **ELPV** audited locally: 2,624 images, 0 corrupt, 0 exact duplicates; severity distribution 0.0→1508 / 0.33→295 / 0.67→106 / 1.0→715; mono 1074 / poly 1550. **License CC BY-NC-SA 4.0 — non-commercial.** Perceptual near-duplicate detection (256-bit dHash): 4 clusters / 10 images share split groups; split manifest (seed 42): train 1836 / val 395 / test 393, 0 leakage-validation errors.
- **SUPSI** downloaded (official Mendeley zip, SHA-256 recorded) + audited: 252 images, 0 corrupt, 0 duplicates; 84 measurement sets (cell 0.1: 38, 0.2: 46) with V/I/P tables; loader integration-tested. **License CC BY 4.0** — power labels are protocol-bound (L5: two physical cells, never independent samples).
- **PVEL-AD** remains license-restricted (signed request form) despite a public Drive link; **CWRU OSF** currently lists no files; the cited **Jülich DOI is dead (404)**. All recorded in the registry; eligibility matrix in `docs/datasets/eligibility_policy.md`.
- Sony IMX462 (NIR STARVIS) and Allied Vision Goldeye G-033 InGaAs (900–1700 nm) are the verified camera candidates; no purchase before the camera evaluation test (HW-015) and EE approval (G2).
- **Phase 4 (2026-12-04):** quality gates + classical CV implemented; denoising experiment proves gaussian/median blur ERASE 1-px cracks while CLAHE/NLM/bilateral preserve them; warped-module geometry recovers the 2×3 grid exactly; metallization detector (top-hat + components + auto width split) finds busbars exactly on all synthetic modules; quality thresholds are documented placeholders pending camera calibration (D-012).
- **Phase 4.1 (2026-12-05):** hardening & verification — enhancement outputs now propagate downstream (Phase 4 defect fixed, D-014); uint16 conversion follows an explicit fixed-range policy (observed-max normalization retired, D-015); four-frame coordinate system with honest original-coordinate claims (D-016); grid acceptance decomposed so a matching count cannot override invalid cell geometry (D-017); failure classification with explicit partial-result reporting (D-018); metric interpretation limits documented, no invented thresholds (D-019); independent homography validation on synthetic ground truth; CI + ruff added. Evidence: `reports/phase4.1_acceptance_report.md`.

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
- Phase 4 + 4.1: `docs/imaging/pipeline_spec.md` (rev 1.1) + `reports/phase4_acceptance_report.md` + `reports/phase4.1_acceptance_report.md`
- Execution evidence: `reports/phase0-3_execution_report.md` + `reports/foundation_closeout_report.md`

## License

Repository code license: **TBD** (decision D-009 — team decision pending; no license file is committed to avoid implying rights). Dataset licenses are tracked per-dataset in the registry.
