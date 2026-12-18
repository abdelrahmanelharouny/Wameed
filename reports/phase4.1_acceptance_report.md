# Wameed — Phase 4.1 Acceptance Report (CV Pipeline Hardening & Independent Verification)

**Date:** 2026-12-05 · **Branch:** `phase4.1-hardening` (base: verified `phase4` head `9293ddf89d17303a07d57dc7d23f18d04184b224`) · **Executor:** AI technical lead · **Mode:** full implementation, testing, verification, documentation, Git delivery.
**Phase gate (P4, master §25):** transformations tested on KNOWN images must not distort crack geometry — re-verified unchanged in Phase 4.1 (crack-preservation experiment untouched, see §7.3).

---

## 1. Executive Summary

Phase 4.1 hardened the Phase 4 classical-CV implementation against twelve defects **confirmed by direct code inspection** (not inherited from reports) and established a failure-managed, coordinate-traceable, numerically honest pipeline for Phase 5. All six workstreams were implemented, not described: enhancement outputs now reach downstream stages; uint16 conversion follows an explicit, deterministic policy (observed-max normalization retired); a four-frame coordinate system with honest validity claims is integrated end-to-end; grid acceptance can no longer be overridden by a matching count; failure handling is classified with explicit partial results; serialization is strict-JSON reliable; CI and error-focused linting were added.

Verification: **200 tests / 0 failures / 7 dataset-gated skips** (73 new tests), ruff clean, all work under synthetic ground truth; the controlled structure-detection experiment additionally bounded the detector's real degradation envelope instead of assuming robustness. Two items remain external: the first GitHub Actions run (observable after the workflow file is added — connector scope block, execution report §C.2) and the code-license decision (maintainer-owned, D-009).

## 2. Scope & Implementation Summary

| Workstream | Priority | Delivered |
| --- | --- | --- |
| WS1 Pipeline correctness & image state | Critical | `ImageState` architecture; enhancement propagation; shared feature-config contract; fail-fast config validation |
| WS2 Coordinate traceability & geometric integrity | Critical | `coordinates.py` (4 frames); full homography record; cell polygons in original coords; structure crop-offset restoration; independent validation; edge-case hardening |
| WS3 Image integrity & bit depth | Critical | `IntensityPolicy` + conversion record; RGB/RGBA/uint16 fixes; bit-depth semantics; quality-metric interpretation review |
| WS4 Grid & structure reliability | High | 5-check acceptance decomposition; measured edge-touching; uniformity signals; detection-quality tags; controlled robustness experiment |
| WS5 Pipeline reliability & error management | High | `errors.py` (codes/severity/policy); stage policy executable; report schema `phase4.1.1` additive; strict-JSON serialization |
| WS6 Testing, CI & repo quality | High | 73 new tests; full regression green; GitHub Actions; ruff; docs/decision-log/RTM updates; license & branch-protection documented |

**Not in scope (unchanged):** no Phase 5 model work, no power-loss estimation, no real-time claims, no dashboard, no hardware authorization.

## 3. Before / After Architecture

**Before (Phase 4, as inspected):**

```
run(): gray = to_grayscale_u8(image)          # uint16 normalized by OBSERVED max (defect)
       current = gray
       for stage in stages:
           enhance -> ops computed, result DISCARDED            # WS1 defect
           rectify  -> homography computed, matrix DISCARDED    # WS2 defect
           grid     -> cells carry rectified bbox only          # cell_bbox_in_original never called
           structures -> crop-local coords, offsets lost        # WS2 defect
           cell_features -> extract_features(patch) DEFAULTS    # WS1 defect
       exceptions re-raised raw; report promised partial results it could not deliver
```

**After (Phase 4.1):**

```
run(): state = ImageState(original[immutable], canonical_gray[conversion record], current_gray)
       for stage in configured stages:
           validate  -> E001/E002 classify invalid input (terminate, report failed)
           quality   -> ALWAYS assesses canonical_gray (enhancement cannot hide capture faults);
                        RETAKE -> E101, needs_review, outputs stay valid
           enhance   -> ops chained in configured order, per-op input/output characteristics;
                        result BECOMES current_gray; failure -> E201, continue on canonical,
                        enhancement invalidated, status partial
           rectify   -> full record (H, H_inv, corners, errors, round-trip, conditioning) into
                        report.rectification; state.transform; failure -> E301 terminates
                        grid/structures/cell_features
           grid      -> 5-check acceptance + reason codes; cells carry original polygons
                        (cell_bbox_in_original, now in the pipeline); failure -> E302 continue,
                        whole-image structures, cell_features invalidated
           structures-> per-component 4-frame coordinates (CROP->CELL->RECTIFIED->ORIGINAL);
                        detection_quality tags
           features / cell_features -> shared resolved config, params recorded, deterministic
                        dimensions; failure -> E401, invalidated
       any unexpected exception -> E999 recorded + re-raised WITH report attached
       report.finalize(): status complete/partial/failed + machine-readable partial_results
```

## 4. Detailed Changes by Workstream

### WS1 — Pipeline state (P41-001/002/003)
- `pipeline.py`: new `ImageState` dataclass; `_run_enhance` chains ops through `state.current_gray` and records per-op characteristics (`enhance.array_characteristics`); `_run_features` consumes the working image; `_run_cell_features` receives the resolved shared config; construction validates ops (`enhance.validate_ops`) and feature params (`features.resolve_feature_params`) — fail fast.
- `features.py`: `DEFAULT_FEATURE_PARAMS` + `resolve_feature_params` (one merge/validate point) + `validate_feature_compatibility` (skimage axis convention honored) + `expected_feature_length` (deterministic dimension contract); `extract_features` validates before computing and pins `expected_length` in its record.
- Tests: 11 (`test_imaging_pipeline_state.py`) — behavioral propagation into features AND grid cell statistics; op-order reproducibility vs manual re-application; bit-exact source immutability; disabled-enhancement equivalence; config forwarding; determinism; E401 classification; construction-time rejection of unknown ops; quality-metric isolation from enhancement.

### WS2 — Coordinates (P41-004..007)
- New `coordinates.py`: frame constants; `CoordinateTransform` (validity: valid/invalid/unavailable; refuses mappings when invalid; JSON-safe `to_dict`; round-trip consistency); `component_coordinate_record` (CROP→CELL→RECTIFIED→ORIGINAL restoration from recorded offsets; status `full_chain`/`crop_cell_rectified`/`crop_only`; ORIGINAL mapping claimed only when valid).
- `geometry.py`: typed `GeometryError`; degenerate-quad pre-checks (finite, distinct, shoelace area); singular-H rejection; `error_basis` labeling; `validate_homography_points` (independent control points); `rectify` enriched record (H, H⁻¹, corners, size, determinant/conditioning, numerical round-trip on an interior grid, validity) + `serialize_rectification`; invalid output-size rejection.
- `grid.py`: `extract_cells(transform=...)` attaches `bbox_original_polygon_xy` via `cell_bbox_in_original` (now actually used) + `coordinate_mapping` status; cells gain `area_px` and `partial` flag.
- `structures.py`: `detect_metallization(crop_offset, cell_bbox_rectified, coordinate_transform)` restores every component through all four frames.
- `pipeline.py`: rectification record persisted in `report.rectification`; transform shared to grid/structures.
- Tests: 7 coordinates + 8 geometry (`test_imaging_coordinates.py`, `test_imaging_geometry_p41.py`) — homography round-trips; refusal on unavailable/invalid; full-chain values vs manual inverse mapping; independent validation on 6 synthetic internal landmarks (max error < 5 px, strong-perspective < 15 px); a 40 px-perturbed homography FAILS independent validation (discrimination power); degenerate/collinear/NaN quads; 8° rotation; serialization.

### WS3 — Image integrity (P41-008..010)
- `io.py`: `IntensityPolicy` (fixed-range linear; native full-scale defaults; luminosity weights; alpha policy) + `convert_to_grayscale` returning a full conversion record (levels, scale/offset, `lossy`, clipped counts, `native_at_white_level_pixels`, alpha note); `to_grayscale_u8` kept as compat wrapper; loud rejection of unsupported layouts (int32 "I"-mode — previously silent wrap; float32; 5-channel); provenance gains `native_dtype`, `bits_per_channel`, `n_channels`, `total_nominal_depth`, `native_range` (uint16 RGB total now 48, was 16).
- `quality.py`: metric-interpretation review documented (module docstring): blur score = relative focus proxy; SNR proxy conflates texture with noise for EL (underestimates on textured cells); border-ring proxy unreliable when cells reach the frame edge; exposure thresholds are u8-canonical by convention with native saturation preserved separately; camera profile mandatory before calibrated thresholds; `bit_depth_basis` recorded per verdict. NO thresholds invented; placeholders (D-012) stand.
- Tests: 14 (`test_imaging_io_p41.py`) — determinism; the anti-comparability regression (same scene at two levels converts differently); black-level correction; white-level clipping with saturation counts; native immutability; RGB channel order; RGBA alpha drop recorded; uint16 RGB image-independence; loud invalid-layout errors; policy-window validation; constant-image determinism; bit-depth decomposition; native 16-bit file round-trip; pipeline conversion-record persistence.

### WS4 — Grid & structures (P41-011/012)
- `grid.py`: acceptance decomposed into `checks` {detection, count_match, cell_geometry_valid, min_cell_size_valid, accepted}; `found` mirrors `accepted` (count match can no longer override size violations); `reason_codes` machine-readable; MEASURED `edge_touching_cells` (old formula over-counted 8 vs true 6 for 2×3); `uniformity` CV signals; expectation validation; cell sizes recorded.
- `structures.py`: documented assumptions & failure modes (orientation, width inflation, fragmentation ≠ crack, merging, low contrast, resolution); per-component `detection_quality` {validated, candidate, ambiguous} from response contrast + geometry; quality summaries; `detection_quality_note` enforcing the observed-vs-inferred discipline.
- `synthetic.py`: additive `busbar_half_width` param (default keeps historical behavior bit-identical).
- Experiment: `scripts/experiments/exp_structure_robustness.py` → manifest `data/manifests/phase4.1/structure_robustness.json` (seed 7, 27 controlled cases across 7 conditions).
- Tests: 8 grid + 7 structures (`test_imaging_grid_p41.py`, `test_imaging_structures_p41.py`).

### WS5 — Error management (P41-013..015)
- New `errors.py`: stable codes E001/E002/E101/E201/E301/E302/E401/E501/E999; severity + policy registry (terminate / terminate_dependent / continue_degraded / continue_needs_review / record_and_raise / raise); `PipelineFailure` carrying code, severity, stage, recovery note, invalidations; `wrap_unexpected`.
- `report.py`: schema `phase4.1.1` ADDITIVE-only (strategy documented: new keys appended, none removed/renamed, consumers must ignore unknown keys); `status`/`completion_state`/`needs_review`/`error_summary`/`partial_results`/`rectification`/`serialization_notes`; `record_failure`; `finalize`; `sanitize_json` (numpy→Python, NaN/inf→null WITH recorded location, tuples/sets/Path handled); strict-JSON save (`allow_nan=False`); StageRecord gains `error_code`/`error_severity`.
- `common/__init__.py`: `write_json(allow_nan=False)` option + tmp-file cleanup on failure.
- `pipeline.py`: per-stage policy enforcement (terminate vs continue; E999 record + re-raise with `processing_report` attached; run_file E002 failed-report path).
- Tests: 8 errors + 10 report (`test_imaging_errors.py`, `test_imaging_report.py`) — every code exercised through the REAL pipeline (natural cv2 failure for E201: `median_blur ksize=999`; monkeypatch only for rectify-failure and unexpected-exception policies); hostile serialization (NaN/inf/numpy/matrices); legacy-key compatibility; no `NaN`/`Infinity` tokens in saved files.

### WS6 — Testing, CI, repo quality (P41-016..020)
- 73 new tests (§6); ALL pre-existing tests preserved and passing unchanged in semantics (only ruff-safe unused-import removals; zero assertions weakened).
- `.github/workflows/ci.yml`: lint job (ruff E/F/W) + test matrix (Python 3.10/3.12), `pip install -e ".[imaging,dev]"`, full data-free suite, explicit skip summary, JUnit artifact upload, fail on real failures. YAML validated locally; the exact commands verified locally (§6). **Connector scope note:** the workflow file itself could not be pushed through this integration (403, workflow scope) — verbatim content + rationale preserved in `reports/phase4.1_execution_report.md` §C.2 for manual addition.
- `pyproject.toml`: `[tool.ruff]` config (error-focused select = E/F/W; E501 ignored — documented rationale); version 0.2.0 → 0.3.0.
- Documentation: pipeline spec rev 1.1; decision log D-014..D-019; README (status/CI badge/repo map/quick start/facts); RTM Phase 4.1 appendix; governance addendum §9 (license TBD = maintainer decision; branch protection assessed, NOT changed — admin authorization required); dated amendment appended to `reports/phase4_acceptance_report.md` (history preserved verbatim).
- Stale info corrected: repository/push status now states branches and CI; test counts 127 → 200 everywhere.

## 5. Acceptance Matrix (P41-001..P41-020)

| ID | Criterion | Verdict | Evidence (executable unless noted) |
| --- | --- | --- | --- |
| P41-001 | Enhancement outputs propagate downstream | **PASS** | `test_enhancement_propagates_into_features/_grid_and_cells` — cell intensities & feature vectors differ with/without enhancement |
| P41-002 | Original input images remain unchanged | **PASS** | bit-exact pre/post comparison, both modes, with enhancement enabled |
| P41-003 | Feature configuration consistently applied | **PASS** | shared contract tests; per-stage & per-cell `params_used`; determinism |
| P41-004 | Homography & inverse mapping preserved | **PASS** | `report.rectification` (matrix, inverse, corners); `test_rectification_record_is_complete_and_serializable` |
| P41-005 | Extracted cells have traceable original coordinates | **PASS** | polygon values vs manual inverse-homography; status recorded |
| P41-006 | Structure coordinates account for crop offsets | **PASS** | exact offset arithmetic through 4 frames; statuses crop_only→full_chain |
| P41-007 | Independent synthetic geometry validation exists | **PASS** | `validate_homography_points` on internal landmarks; perturbed-H detection test |
| P41-008 | uint16 intensity handling deterministic & documented | **PASS** | fixed-range determinism; anti-observed-max regression; policy documented (D-015) |
| P41-009 | RGB/RGBA conversions correct & tested | **PASS** | channel order, alpha drop, u16 RGB; invalid layouts loud |
| P41-010 | Bit-depth semantics consistent | **PASS** | per-channel/total decomposition incl. u16 RGB = 48 |
| P41-011 | Grid acceptance rejects invalid cell geometry | **PASS** | `test_matching_count_never_overrides_min_cell_size` (sliver module, counts match → refused) |
| P41-012 | Structure assumptions/limitations documented | **PASS** | `structures.py` docstring + robustness manifest + spec R5 (code + committed evidence) |
| P41-013 | Pipeline failure behavior explicit & tested | **PASS** | E201/E301/E302/E401/E999/E002/E001 end-to-end tests |
| P41-014 | Reports represent partial/complete processing | **PASS** | status model + `partial_results` tests; completion_state text |
| P41-015 | JSON report serialization reliable | **PASS** | hostile-payload tests; strict `allow_nan=False`; atomic tmp cleanup |
| P41-016 | New tests cover all critical fixes | **PASS** | 73 new tests mapped 1:1 in RTM appendix |
| P41-017 | Full available regression suite executed | **PASS** | 200/0/7 (2026-12-05, this environment; §6) |
| P41-018 | GitHub Actions CI implemented & verified | **BLOCKED / NOT DELIVERED** | workflow YAML was authored and its commands were checked locally, but `.github/workflows/ci.yml` is absent from the branch; no hosted GitHub Actions run exists |
| P41-019 | Technical documentation reflects implementation | **PASS** | spec rev 1.1; D-014..D-019; README; RTM; amendment (not rewrites) |
| P41-020 | Phase 4.1 acceptance & handover reports complete | **PASS** | this report + `reports/phase4.1_execution_report.md` |

**BLOCKED:** P41-018 is not delivered: the workflow file is absent and no hosted run is available. All other listed software acceptance criteria retain their recorded local evidence.

## 6. Test Execution Results

**Command:** `python -m pytest tests -rs --junitxml=pytest-results.xml` · **Working tree:** the final synced state of `phase4.1-hardening` · **Date:** 2026-12-05.

| Metric | Value |
| --- | --- |
| Total | **200** |
| Passed | **200** |
| Failed / Errors | **0 / 0** |
| Skipped | **7** (all explicit, message-recorded: authorized ELPV local copy not present ×3, authorized SUPSI local copy not present ×4) |
| Wall time | ~4.9 s |
| Environment | CPython 3.12.16, Linux; numpy 2.1.3, opencv 4.13.0.90, scikit-image 0.24.0, Pillow 11.3.0, pytest 9.0.2, ruff 0.17.6 (clean) |
| Lint | `ruff check src tests scripts` → **All checks passed** |

New-test distribution: pipeline_state 11 · io_p41 14 · report 10 · errors 8 · geometry_p41 8 · grid_p41 8 · coordinates 7 · structures_p41 7 (= 73; 127 pre-existing preserved).

**Baseline (pre-4.1, same environment):** 127 passed / 0 failed / 7 skipped — recorded before any modification.

**Dataset-bearing environment:** NOT available in this sandbox (data/ dirs absent by license policy). The data-bearing suite (127 → 200 tests incl. real ELPV/SUPSI integration) must be re-run by the maintainer where authorized copies exist; nothing in Phase 4.1 weakens those tests, and their skip reasons are machine-checkable. This is an execution-environment fact, not a PASS claim.

## 7. Numerical & Synthetic Validation Evidence

1. **Enhancement propagation (behavioral):** `clahe` enabled → per-cell `mean_intensity` vectors differ and feature vectors differ (`vector_mean` mismatch asserted); disabled → identical to canonical path.
2. **Independent geometry validation:** 6 internal cell-center landmarks, warped by a known H then rectified: independent transfer error **< 5 px** (strength 0.10) and **< 15 px** (strength 0.22 strong perspective); a 40 px-perturbed H fails validation (> 5 px) — while its corner-fitting residual on the 4 fit corners would look "perfect". Corner-fit residual and independent error are separate fields by contract.
3. **Numerical round-trip:** H/H⁻¹ over a deterministic interior grid: max error **< 1e-6 px** on every rectification tested (incl. 8° rotation).
4. **uint16 determinism:** value 40000 → `rint(40000·255/65535)` = 156 across calls; same scene at half signal level → max 117 vs 255 (anti-comparability regression); black-level 1500 → sub-black pixels clipped to 0 with counts recorded; white-level 60000 → saturated pixels at 255 with `native_at_white_level_pixels` = 128 recorded.
5. **Grid acceptance:** sliver-band module → `checks.min_cell_size_valid=False`; with expectations SET TO THE DETECTED COUNTS (count_match=True) acceptance is STILL refused; reason code `CELL_BELOW_MIN_SIZE`; measured edge-touching = 6 (formula said 8).
6. **Failure policies (end-to-end):** median_blur ksize=999 → E201, run continues on canonical, `partial_results.invalidated_outputs=["enhance"]`; rectify-failure (monkeypatched GeometryError) → E301 terminates grid/structures/cell_features, earlier evidence preserved; flat module → E302 + whole-image structures; feature misconfig → E401 invalidated; unexpected RuntimeError → E999 recorded AND re-raised with report attached.
7. **Crack-preservation gate (Phase 4, re-verified):** untouched experiment + manifest confirm the P4 gate evidence stands (PRESERVING 1.00 / ERASING ≤ 0.14 ranking unchanged — the enhance ops themselves were not modified).
8. **Structure robustness (controlled, seed 7):** count-correct 23/23 across conditions A/B/C/D/F/G; condition E (low contrast) honestly bounded: base=190 → 16 false busbars (width-split collapse), base=205 → 2/3, base=215 → 1/3 (fingers invert below background). Baseline retained; envelope documented (D-013 stands; spec R5).

## 8. Performance Changes

Synthetic full-module benchmark (2×3, n=20, same script): Phase 4 **P50 243 ms / mem p95 14.5 MB** → Phase 4.1 **P50 266.1 ms / P95 284.1 ms / mem p95 14.5 MB**. Delta ≈ **+9.5% P50** — the cost of per-op characteristics recording, full homography records, and 4-frame coordinate restoration per detected component (honest traceability is not free; it is bounded and reported). Real-data (ELPV/SUPSI) benchmarks were NOT re-run in this environment (datasets absent); the historical Phase 4 benchmark artifacts were left UNTOUCHED (a local benchmark run overwrote them mid-session; they were restored before any commit).

## 9. Known Limitations (honest)

1. All structure-detection robustness evidence is synthetic ground truth — it bounds behavior on cell-like images, it does NOT validate real EL captures (Phase 7+ data required).
2. The 7 dataset-gated integration tests require the maintainer's authorized local copies; CI and this environment run data-free by design (skips explicit).
3. Low-contrast metallization degradation (§7.8) is measured, not fixed — fixing it would require inventing thresholds (forbidden).
4. Quality thresholds remain placeholder-v0 (D-012); interpretations documented (D-019); calibrated thresholds require the camera reference capture set (DEP-006).
5. 1×N single-row layouts are honestly reported undetectable by the projection method (no interior separators in one axis); segmentation path remains Phase 7+.
6. Original-frame structure coordinates depend on the rectification chain; without it they stop at RECTIFIED with recorded status — by design, not silently.
7. ELPV/SUPSI images are pre-corrected cell-level captures; rectification accuracy claims (§7.2/7.3) are validated on synthetic warped modules ONLY — no claim is made about real-module accuracy.

## 10. External Dependencies

| Dependency | Status | Impact |
| --- | --- | --- |
| First GitHub Actions hosted run | Pending workflow-file addition (connector workflow-scope block, 403) | CI badge/verification observable after manual addition (execution report §C.2); no code impact |
| Maintainer's authorized ELPV/SUPSI copies | Absent here (by license policy) | Data-bearing suite re-run required for §6 data rows |
| Maintainer code-license decision (D-009) | Open | Blocks external collaboration legally; nothing invented here |
| Camera profile / reference capture set | Open (DEP-006) | Blocks calibrated quality thresholds (D-012/D-019) |
| GitHub branch protection (admin action) | Not authorized to change | Documented recommendation in governance §9 |

## 11. Security & Licensing Notes

- No credentials, tokens, keys, or dataset files committed; `data/raw/` stays ignored; new manifest is aggregate-only (`structure_robustness.json` contains no images).
- Workflow has `permissions: contents: read` (least privilege); pinned ruff version for reproducibility.
- License remains **TBD** (D-009) — deliberately unresolved by the implementer; governance §9 documents the remaining maintainer decision and branch-protection recommendation.
- Safety boundary unchanged: software never authorizes energization; no hardware workflow touched (safety assessment read and respected).

## 12. Final Acceptance Decision

**ACCEPT WITH ONE INFRASTRUCTURE EXCEPTION.** The Phase 4.1 code hardening has the documented local regression evidence (200/0/7 as of 2026-12-05), but P41-018 is not complete until the workflow is committed and a hosted run passes. Dataset-bearing integration tests also require a run in an environment with authorized ELPV/SUPSI copies. Phase 5 work may proceed on a separate branch, but do not describe the complete acceptance package as closed until these items are evidenced.

---

## Amendment — 2026-12-18 (Phase 4.2 child branch)

The original Phase 4.1 report above records the state of `phase4.1-hardening` on 2026-12-05, when the hosted workflow file had not been delivered. That historical status is preserved.

The infrastructure exception P41-018 has since been resolved on the descendant branch `phase4.2-preflight-fixes`:

- `.github/workflows/ci.yml` is committed and active.
- GitHub Actions run #18 passed Ruff and the test matrix on Python 3.10 and 3.12.
- Each Python job reported **208 passed / 0 failed / 7 skipped**; the seven skips require authorized ELPV/SUPSI local data copies.
- Run evidence: https://github.com/abdelrahmanelharouny/Wameed/actions/runs/50362894287

This amendment does not rewrite the original Phase 4.1 branch or imply that Phase 4.2 has been merged. See `reports/phase4.2_acceptance_report.md` for the follow-up acceptance matrix.

