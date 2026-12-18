# Wameed Decision Log (ADR-style)

Format: ID · date · context · options · decision · consequences · evidence · status. Superseded decisions are kept, never deleted (master §0.4).

## D-001 · 2026-12-04 · Repository hosting
**Context:** Assignment requires a GitHub repo named `Wameed`. The GitHub plugin's authorization does not include `repo creation` (403 on POST /user/repos).
**Options:** (a) block all work until user creates repo; (b) proceed fully locally, push when repo exists.
**Decision:** (b). All artifacts built and tested locally; pushes execute as soon as the owner creates the repo.
**Consequences:** zero blocking; DEP-001 remains open for the push step.
**Evidence:** plugin error `403 Resource not accessible by integration` (2026-12-04). **Status:** Active.

## D-002 · 2026-12-04 · Language of engineering docs
**Context:** Master reference is Arabic; kickoff brief is English.
**Options:** Arabic-only; English-only; bilingual.
**Decision:** English for repo docs/code (kickoff language, team scalability); Arabic master reference stays authoritative; translation of user-facing UI strings to Arabic/English is a Phase 13 task.
**Status:** Active.

## D-003 · 2026-12-04 · ELPV acquisition channel
**Context:** Master reference cites the GitHub repo; verification shows the git tree contains no images.
**Options:** manual download hunt; use official `elpv-dataset` PyPI wheel.
**Decision:** official PyPI wheel (README-sanctioned distribution). Copies `elpv_dataset/data` → `data/raw/elpv` (outside git).
**Consequences:** fully legal, reproducible local copy; audit executed for real (2,624 images).
**Evidence:** README §Usage; local audit report. **Status:** Active.

## D-004 · 2026-12-04 · Mock-first camera strategy
**Context:** No camera hardware yet (OD-01/DEP-006 open).
**Options:** wait for camera; build against adapter interface with MockCamera + FileImageSource.
**Decision:** mock-first; vendor adapters plug into `CameraAdapter` later (P11).
**Consequences:** capture-metadata discipline testable today; zero hardware dependency in CI.
**Evidence:** `tests/test_camera.py` (8 tests). **Status:** Active.

## D-005 · 2026-12-04 · PVEL-AD treated as restricted despite public Drive link
**Context:** README still mandates signed request form; a public GDrive link appeared 2026-01-30; terms unclear.
**Options:** download via public link now; hold pending written license clarity.
**Decision:** hold (DATA-002, license register). No use until license confirmed in writing.
**Consequences:** detection baseline (S07) start may shift; honesty > speed.
**Status:** Active.

## D-006 · 2026-12-04 · Minimal dependency policy (Phase 0–3)
**Context:** Full scientific stack (torch, numpy...) is heavy; Phase 0–3 needs data tooling only.
**Options:** install everything now; minimal core (`Pillow`, `PyYAML`) + optional extras (`ml`).
**Decision:** minimal core; `numpy`/training stack introduced at Phase 5 via the `ml` extra.
**Status:** Active.

## D-007 · 2026-12-04 · Registry authoritative format = YAML in docs
**Context:** Registry needs human review + machine validation.
**Decision:** `docs/datasets/dataset_registry.yaml` is the single source of truth; `wameed.data.registry` validates it; cards are human views.
**Evidence:** `tests/test_registry.py` validates the real file. **Status:** Active.

## D-008 · 2026-12-04 · Split manifest format
**Decision:** immutable JSON manifest (seed, ratios, group assignment, split sizes, stratification flag) + validator covering unknown ids, duplicates, group spanning, SHA-256 leakage. **Status:** Active.

## D-009 · 2026-12-04 · Repository license
**Context:** Code vs data licensing differ; team decision pending.
**Decision:** LICENSE = **TBD** (marked in pyproject); no license file committed to avoid implying rights; code-only license decision before first external collaboration.
**Status:** Open — tracked as issue.

## D-010 · 2026-12-04 · Phase 0–3 implementation boundary
**Decision:** implement audit/loaders/registry/splits/ontology/mapping/camera abstraction + tests; explicitly NOT implement preprocessing/quality gates (P4), models (P5+), API/dashboard (P13). Stub modules document the boundary. **Status:** Active.

## D-011 · 2026-12-04 · Phase 4 CV dependencies
**Context:** Phase 4 needs numpy/opencv/scikit-image; D-006 kept the core minimal.
**Decision:** add an `imaging` extra (`numpy`, `opencv-python-headless`, `scikit-image`); core deps stay Pillow+PyYAML. headless cv2 avoids GUI/ffmpeg baggage on servers/CI.
**Consequences:** `pip install -e ".[imaging]"` required for Phase 4 modules; CI installs the extra. **Status:** Active.

## D-012 · 2026-12-04 · Quality-gate thresholds ship as documented placeholders
**Context:** master §8.3 forbids arbitrary thresholds ("لا توضع thresholds عشوائية") — they must come from a calibration capture set of the real camera profile, which does not exist yet (no camera, DEP-006).
**Options:** (a) invent "production-looking" thresholds; (b) ship visibly-marked placeholder defaults + `threshold_source` recorded in every report, calibrated later.
**Decision:** (b). Defaults chosen only to be sane on the two authorized corpora; every report records which threshold set was used; recalibration is a tracked dependency.
**Consequences:** gate verdicts are usable for triage, NOT for production claims; honesty preserved. **Status:** Active.

## D-013 · 2026-12-04 · Metallization detection method: top-hat + components, not projection
**Context:** column-projection finger detection smears tilted lines (a 1-px finger at ~2° across a 300-px cell spreads over ~10 columns → invisible); a top-hat kernel smaller than the busbar width only responds to structure edges.
**Options:** (a) Hough deskew + projection; (b) white top-hat (kernel > busbar width) + connected components + width classification.
**Decision:** (b), with a data-driven width split (largest gap in the width distribution of tall components) because perspective warps inflate thin-line widths by scale-dependent factors; the chosen threshold is recorded in every result.
**Evidence:** synthetic tests — projection detected 0/14 tilted fingers; components detect 13–14 and busbar count exactly 3 on all 6 warped cells. **Status:** Active.

---

# Phase 4.1 decisions (2026-12-05) — CV Pipeline Hardening & Verification

## D-014 · 2026-12-05 · Explicit image-state architecture; enhancement propagates downstream
**Context (defect):** Phase 4's pipeline executed enhancement ops and recorded their outputs, but every downstream stage (rectify/grid/structures/features) kept consuming the ORIGINAL grayscale — the enhanced image was computed and then discarded. Per-cell feature extraction also ignored the configured HOG/LBP parameters (hidden library defaults).
**Decision:** an explicit `ImageState` (original [immutable] → canonical_gray [pre-enhancement] → current_gray [working]) feeds the configured stage chain; enhancement ops run in configured order, each receiving the previous output, with input/output characteristics recorded per op. Quality ALWAYS assesses `canonical_gray` so an enhancement op can never hide an acquisition-quality problem. Feature extraction uses ONE shared contract (`features.resolve_feature_params`) in both cell-level and full-module paths; the parameters actually used are recorded next to every result. Unknown ops/invalid feature params fail at pipeline CONSTRUCTION (fail fast).
**Evidence:** `tests/test_imaging_pipeline_state.py` — propagation proven behaviorally (cell intensities and feature vectors differ with/without enhancement); immutability proven bit-exact. **Status:** Active.

## D-015 · 2026-12-05 · Intensity conversion: explicit fixed-range policy; observed-max normalization retired
**Context (defect):** `to_grayscale_u8` normalized uint16 images by each image's OBSERVED maximum — an implicit, image-dependent scaling that manufactured false comparability between captures and destroyed absolute signal-level information (critical for scientific EL imagery).
**Decision:** `io.convert_to_grayscale` implements `IntensityPolicy` (fixed-range linear with configurable black/white levels defaulting to the NATIVE dtype full scale — never observed min/max). Every conversion returns a record: policy, levels, scale/offset, lossy flag, clipped/saturated pixel counts (saturation information preserved, never silently discarded), alpha-dropped note. Distinct purposes are separated: native measurement / canonical algorithmic representation / display normalization. RGB(A) conversions are explicit (luminosity weights in native scale; unsupported layouts — incl. 32-bit signed "I"-mode — are LOUD errors instead of silent `astype(uint8)` wrap-around). Bit-depth semantics decomposed: `bits_per_channel × n_channels = total_nominal_depth` (legacy `bit_depth` keeps its total-depth meaning).
**Evidence:** `tests/test_imaging_io_p41.py` — same scene at two signal levels now converts differently; uint16 value 40000 → 156 deterministically; clipping/saturation counts recorded. **Status:** Active.

## D-016 · 2026-12-05 · Coordinate reference system; original coordinates claimed only when the chain is valid
**Context (defect):** the homography record (matrix/inverse/corners) was computed then discarded; `cell_bbox_in_original` existed but was never called by the pipeline; structure components were reported in crop-local pixels with the interior-crop offsets never restored; the corner reprojection error (a fitting residual on the same 4 points used to fit) was presented as validation.
**Decision:** a four-frame system (ORIGINAL → RECTIFIED → CELL → CROP) with explicit conventions in `imaging/coordinates.py`; `CoordinateTransform` carries matrix + inverse + validity status (valid/invalid/unavailable) and REFUSES mappings when invalid. Cells carry `bbox_original_polygon_xy` (perspective polygon, never an axis-aligned box) via `cell_bbox_in_original` — now part of the actual pipeline; structure components carry restored CROP→CELL→RECTIFIED→ORIGINAL coordinates (offsets recorded, never inferred). Corner-fitting residual is labeled `error_basis: corner_fitting_residual` and reported SEPARATELY from `validate_homography_points` (independent control points) and from the numerical round-trip check (consistency, not accuracy).
**Evidence:** `tests/test_imaging_coordinates.py`, `tests/test_imaging_geometry_p41.py` — independent synthetic-ground-truth validation (6 internal landmarks); a 40 px perturbed homography FAILS independent validation while corner-fit residual alone would not have caught it. **Status:** Active.

## D-017 · 2026-12-05 · Grid acceptance decomposed: a correct count never overrides invalid geometry
**Context (defect):** `detect_cell_grid` accepted a grid whenever the expected row/column counts matched even when detected cells violated `min_cell_size_px` (`found = not reasons or count_match`).
**Decision:** acceptance is five machine-readable checks — detection / count_match / cell_geometry_valid / min_cell_size_valid / accepted — with `reason_codes` (NO_COLUMN_VALLEYS, NO_ROW_VALLEYS, CELL_BELOW_MIN_SIZE, CELL_GEOMETRY_INVALID, COUNT_MISMATCH) alongside human reasons. `found` mirrors `accepted`. `edge_touching_cells` is MEASURED from the bounds (the old 2n+2m−4 formula over-counted: 8 for a 2×3 grid whose true frame-touching count is 6). Expected dimensions stay fully configurable; uniformity (size CV) is recorded as uncertainty, not hidden.
**Evidence:** `tests/test_imaging_grid_p41.py::test_matching_count_never_overrides_min_cell_size` — a sliver-column module with matching counts is now refused. **Status:** Active.

## D-018 · 2026-12-05 · Pipeline failure classification & stage policy (partial results are explicit)
**Context (defect):** the pipeline documented "failures degrade the report (warnings) instead of aborting" while `timed_stage` re-raised EVERYTHING — one bad enhancement op aborted the whole run with no report. Reports had no status/error model; JSON serialization crashed on numpy types and emitted invalid `NaN` tokens.
**Decision:** `imaging/errors.py` defines stable codes (E001/E002 input, E101 quality gate, E201 enhancement, E301 geometry, E302 grid, E401 features, E501 serialization, E999 internal) with severity + policy: input failures TERMINATE (report `failed`); rectification failure TERMINATES every coordinate-bearing downstream stage; enhancement/grid/features failures CONTINUE with the affected outputs listed in `report.partial_results` and status `partial` (never silently misleading); quality verdicts set `needs_review` without invalidating outputs; UNEXPECTED exceptions are recorded with E999 AND re-raised with the report attached (`PipelineFailure.processing_report`). Report schema → `phase4.1.1`, ADDITIVE-only (no key removed/renamed; consumers must ignore unknown keys). Serialization is strict JSON via a recursive sanitizer (numpy→Python, NaN/inf→null WITH a recorded note); atomic writes clean their tmp file on failure.
**Evidence:** `tests/test_imaging_errors.py`, `tests/test_imaging_report.py` — each policy exercised end-to-end through the real pipeline. **Status:** Active.

## D-019 · 2026-12-05 · Quality-metric interpretation limits documented; camera profile prerequisite
**Context:** Workstream 3.4 review found the SNR proxy (Laplacian-MAD) conflates sensor noise with real EL texture (underestimates SNR on textured cells) and the border-ring proxy fires on modules whose cells reach the frame edge; exposure thresholds are u8-scale by convention; camera-specific calibration metadata is required before any production threshold.
**Decision:** interpretations and limits are documented in `quality.py` (module docstring) and every verdict records `bit_depth_basis`; NO new thresholds invented — placeholders (D-012) stand. A camera profile (black/white levels, gain, exposure) becomes MANDATORY before calibrated thresholds exist; until then all gate verdicts are triage-only.
**Status:** Active.

## D-020 · 2026-12-18 · Main is the sole integration branch
**Context:** phase-specific branches accumulated completed work and made project state difficult to read.
**Decision:** `main` is the single source of truth and CI push trigger. Completed Phase 4.1–4.3 and Phase 5.0 work was consolidated through PR #4. New project commits follow the user's main-first workflow; temporary branches are used only when isolation/review is materially useful.
**Consequences:** docs and workflows must not imply that completed implementation lives on historical phase branches. **Status:** Active.

## D-021 · 2026-12-18 · MSPS as Phase 6 binary defect-region source
**Context:** PVEL-AD has 12 native box classes but retains an institutional access request; several other EL datasets have unresolved licenses. MSPS provides a newer, accessible binary expert-mask corpus and a declared CC BY 4.0 license.
**Decision:** use MSPS (DOI 10.5281/zenodo.21549573) for an initial one-class defect-region detector by converting 8-connected mask components to boxes. Do not infer defect subtypes or claim native instance annotations. Keep PVEL-AD as a future multi-class source after written access/license clearance.
**Consequences:** Phase 6 target semantics are intentionally limited; source-group identifiers are not documented, so no group-disjoint split claim. Raw data and trained weights remain outside Git. **Status:** Active, empirical execution pending local archive.