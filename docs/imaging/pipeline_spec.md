# Wameed Imaging Pipeline — Technical Specification (Phase 4)

**Version:** 1.0 · **Date:** 2026-12-04 · **Scope:** master reference §12 stages 0–2 + Phase 5 feature prep — classical CV only, no learned components.
**Install:** `pip install -e ".[imaging,dev]"` (numpy + opencv-headless + scikit-image; decision D-011).

## 1. Stage map (master §12 alignment)

| Stage | Module | Master ref | What it does | Honest limits |
| --- | --- | --- | --- | --- |
| 0a validate | `imaging/io.py` | §12.1 | strict open, suffix/dtype/size/bit-depth rules, provenance + SHA-256, immutable original | corrupt files raise `ImageValidationError` — reported, never guessed |
| 0b quality | `imaging/quality.py` | §12.1/§8.3, FR-004 | saturation/underexposure ratios, Laplacian-var blur score, SNR proxy, border-ring ambient proxy, usable-ROI; verdict PASS/WARN/RETAKE/UNSUPPORTED_INPUT | **thresholds are documented placeholders** (D-012) until a reference capture set exists; `threshold_source` recorded per report |
| 1 enhance/denoise | `imaging/enhance.py` | §12.2 | op registry: clahe, gaussian/median/bilateral/NLM, unsharp, percentile clip, minmax; every op returns new array + record | master §12.2 rule enforced by design: source arrays never replaced |
| crack preservation | `enhance.crack_preservation` | Phase 4 gate | contrast-ratio + dark-pixel retention of a known thin-crack mask | synthetic-mask metric; real cracks need annotated data (Phase 7+) |
| 2a rectify | `imaging/geometry.py` | §12.3 1–4 | Otsu + closing → module quad; homography (RANSAC) + reprojection check; `warpPerspective` | fallback to image frame is **recorded**; NEVER applied to pre-rectified cell-level dataset images (config-enforced) |
| 2b grid | `imaging/grid.py` | §12.3 5–8 | projection valleys (edge-touching runs treated as frame, not separators) → rows/cols; cell extraction with rectified bboxes + inverse-homography mapping | degenerate inputs report `found=False` + reasons; never invents a grid |
| 2c structures | `imaging/structures.py` | §12, ontology A02/A03 | white top-hat (kernel > busbar width) + connected components + **data-driven width split** | observed candidates only — C02/C06 assertions out of scope; method story in D-013 |
| P5 prep features | `imaging/features.py` | §12.4 prep | HOG + LBP-uniform histogram + intensity histogram + gradient stats, pinned parameters | no training here; vectors for the Phase 5 classical baseline |
| pipeline | `imaging/pipeline.py` | §12 order | YAML-configured stage chain; `cell_level` / `full_module` modes; per-stage `StageRecord`s | failures degrade to warnings with recorded reasons, partial evidence stays auditable |
| reports | `imaging/report.py` | §16.4, FR-020 basis | JSON-serializable `ProcessingReport`, atomic writes, schema version | no pixels in reports — metadata/metrics only |

## 2. Pipeline modes (master §12.3 last rule, executable)

- `cell_level` (ELPV/SUPSI): `validate → quality → enhance → features`. **Rectification stages are refused at construction time** — pre-corrected dataset cells are never re-rectified.
- `full_module` (synthetic/mock/real modules): `validate → quality → rectify → grid → structures → cell_features`.

Configs: `configs/imaging/{elpv,supsi,mock_module,quality_thresholds}.yaml`.

## 3. Quality gate (FR-004)

Metrics on canonical grayscale: `saturation_ratio`, `underexposure_ratio`, `blur_score_laplacian_var`, `snr_proxy`, `ambient_border_ring_mean`, `usable_roi_ratio`. Verdict ladder: UNSUPPORTED_INPUT → RETAKE → WARN → PASS (worst wins). Every verdict lists machine-readable reasons. Thresholds live in `quality_thresholds.yaml` and are version-tagged `placeholder-v0`.

## 4. Provenance & traceability

`ProcessingReport` = schema version + image provenance (id, path, SHA-256, mode, bit depth, channel order) + quality block + per-stage records (params/duration/outputs) + warnings + cells + structures + feature summaries + config snapshot + total duration. `report.save()` writes atomically (tmp + rename) via `wameed.common.write_json`.

## 5. Known limitations (honest)

1. Quality thresholds uncalibrated (D-012) — triage only.
2. Grid detection needs visible inter-cell gaps; a module image with flush cells needs the segmentation path (master §12.3 mentions segmentation models — Phase 7+).
3. Thin-structure degradation under perspective warp is real and quantified: extracted-from-warped cells show inflated line widths; the auto width split mitigates but fragment counts remain honest noise.
4. `fast_nlm` is slow at 3 MP (see benchmarks) — optimization is Phase 12 scope.
5. Single-orientation assumption (vertical metallization); rotated inputs must be pre-rotated and the assumption is recorded.
