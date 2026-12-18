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
- `full_module` (synthetic/mock/real modules): `validate → quality → enhance → rectify → grid → structures → cell_features`. Enhancement is an explicit stage; configured ops cannot be silently skipped.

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

---

# Revision 1.1 — Phase 4.1 (2026-12-05): CV Pipeline Hardening & Verification

Amends v1.0 in place; historical sections above are preserved. Every amendment below is backed by tests (see `reports/phase4.1_acceptance_report.md`).

## R1. Image-state architecture (amends Stage 1 + pipeline row) — D-014

Processing flow is now explicit and enforced:

```
Original Image (immutable) → Canonical Gray (conversion record) → Quality (ALWAYS pre-enhancement)
→ Enhancement (chained ops, characteristics recorded) → Geometry / Features / Analysis
```

- The enhanced working image now REACHES downstream stages (Phase 4 computed it and discarded it). Enhancement may be placed anywhere in the stage list (e.g. `[..., quality, enhance, rectify, grid, ...]`).
- Per-op records: exact params, duration, `changed_pixels_ratio`, input AND output characteristics (shape/dtype/min/max/mean/std) — the chain is reproducible from the report.
- Feature extraction: one shared contract (`resolve_feature_params`, `validate_feature_compatibility`, `expected_feature_length`) for cell-level and full-module paths; the params actually used are recorded per stage and per cell; feature dimensions are deterministic for a (shape, config) pair; unknown params/ops fail at pipeline construction.

## R2. Intensity & bit-depth policy (amends Stage 0a + quality) — D-015

- `convert_to_grayscale(image, policy)` replaces implicit conversion: fixed-range linear with configurable black/white levels (default = NATIVE dtype full scale). The historical uint16 observed-max normalization is RETIRED — two captures with different signal levels now convert differently (comparability is no longer manufactured).
- Conversion record (in `report.provenance.grayscale_conversion`): policy, levels, scale/offset, `lossy`, clipped-low/high pixel counts, `native_at_white_level_pixels` (native saturation preserved), alpha-dropped note.
- Bit-depth semantics: `bits_per_channel`, `n_channels`, `total_nominal_depth`, `native_dtype`, `native_range` added to provenance (legacy `bit_depth` = total nominal depth; uint16 RGB now correctly 16×3=48).
- Quality metrics read the canonical u8 conversion; `bit_depth_basis` recorded per verdict; native saturation truth stays in the conversion record (never conflated).

## R3. Coordinate reference system (new; amends Stage 2a/2b/2c) — D-016

Four frames with explicit conventions: ORIGINAL (input pixels) → RECTIFIED (rectified output) → CELL (cell-bbox-local) → CROP (interior-crop-local). `imaging/coordinates.py` provides `CoordinateTransform` (H, H⁻¹, validity status: valid/invalid/unavailable; mappings REFUSED when invalid) and `component_coordinate_record` (full 4-frame restoration from recorded offsets).

- Every extracted cell: `bbox_original_polygon_xy` (perspective polygon via `cell_bbox_in_original` — no axis-aligned approximation) + `coordinate_mapping.status` (`full_chain` / `transform_invalid` / `transform_unavailable`).
- Every structure component: `coordinates` block with CROP/CELL/RECTIFIED/ORIGINAL bboxes + status (`full_chain` / `crop_cell_rectified` / `crop_only`). ORIGINAL mappings are never claimed when the chain is incomplete.
- Rectification record (in `report.rectification`): forward + inverse matrices, source/destination corners, output size, inliers, determinant/condition number, `error_basis`, numerical round-trip check.
- HONEST ERROR SEMANTICS: `max_reprojection_error_px` is a CORNER-FITTING RESIDUAL (4 points used for fitting). Independent validation = `validate_homography_points` against ground-truth control points that did NOT participate in the fit; numerical round-trip = H/H⁻¹ consistency. Neither is claimed as "subpixel accuracy across the module".

## R4. Grid acceptance decomposition (amends Stage 2b) — D-017

`detect_cell_grid` returns `checks` {detection, count_match, cell_geometry_valid, min_cell_size_valid, accepted}, `reason_codes`, measured `edge_touching_cells`, and `uniformity` (size CV). `found` == `accepted`: a matching count NEVER overrides min-cell-size violations. Expected dimensions configurable (validated positive ints); a 1×N layout (no interior separators in one axis) is honestly reported undetectable.

## R5. Structure detection: coordinates + detection quality (amends Stage 2c) — D-013 stands, D-016/D-018 add

- Baseline method RETAINED after the controlled robustness experiment (`scripts/experiments/exp_structure_robustness.py`, manifest `data/manifests/phase4.1/structure_robustness.json`): exact busbar counts across 2–5 busbar configs, widths 5–17 px, resolutions 150–600 px (kernel re-scaled), tilt 0–10°, finger merging; fragmentation produces honest C02-evidence counts.
- Documented degradation envelope (evidence, not assumption): at low finger/background contrast (≤ ~10 levels) the auto width split can collapse (false busbar inflation); at base ≥ background (contrast negative) fingers invert and vanish. Recorded in the manifest conclusions.
- Per-component `detection_quality` ∈ {validated, candidate, ambiguous} + quality summaries; labels describe OBSERVATION quality only — no electrical state (A02/A03 vs C02/C06 discipline unchanged).

## R6. Failure management & report schema (new) — D-018

- Codes: E001/E002 (input; terminate), E101 (quality gate; continue + needs_review), E201 (enhancement; continue on canonical, invalidated), E301 (geometry; terminate coordinate-bearing stages), E302 (grid; continue, whole-image structures, cell_features invalidated), E401 (features; continue, invalidated), E501 (serialization), E999 (unexpected: record + RE-RAISE, report attached).
- `ProcessingReport` (schema `phase4.1.1`, ADDITIVE-only): `status` complete/partial/failed, `completion_state`, `needs_review`, `error_summary[]` (code/severity/stage/policy/recovery/details), `partial_results` (invalidated_outputs, degraded_notes), `rectification`, `serialization_notes`. StageRecord adds `error_code`/`error_severity`.
- Serialization: recursive sanitizer (numpy arrays/scalars → JSON; NaN/inf → null WITH note), strict JSON writes (`allow_nan=False`), atomic tmp+rename with tmp cleanup on failure.

## R7. CI (new) — WS6.3

`.github/workflows/ci.yml`: ruff (E/F/W, error-focused) + pytest on Python 3.10 & 3.12; data-free suite; dataset-gated skips reported explicitly; artifacts uploaded; no test weakening.

## R8. Known limitations (honest; supersedes none, adds)

6. Low-contrast metallization envelope (R5) — detector degradation below ~10 contrast levels is measured and recorded, not fixed by invented thresholds.
7. Coordinate ORIGINAL-frame mapping for per-cell structures depends on the rectification chain; without rectification they stop at RECTIFIED (recorded status), by design.
8. Quality metrics remain placeholder-thresholded (D-012/D-019); interpretation limits documented; camera profile is a prerequisite for calibrated thresholds.
