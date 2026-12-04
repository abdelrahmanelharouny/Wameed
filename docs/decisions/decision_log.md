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
