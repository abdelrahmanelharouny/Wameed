# Phase 4 PR description — preserved for manual creation

> **File purpose (not part of the PR body):** automated PR creation was attempted 4 times during the assisted session and did not persist on the remote (connector write blocked; `gh` CLI unavailable locally). This file preserves the full PR body verbatim so a maintainer can open the pull request manually and paste everything below the first `---` marker into the GitHub description field.

Base: `main` · Head: `phase4` · Suggested reviewer: @abdelrahmanelharouny

---

# Phase 4 — Image Quality & Classical CV Pipeline (stages 0–7) — REVIEW-ONLY

> **REVIEW-ONLY — DO NOT MERGE (governance rule G2).**
> This pull request exists for review feedback only. Reviewers: please leave inline comments; all resulting changes land as append commits on the `phase4` branch. Merging this PR is explicitly out of scope.

## Summary

Implements stages 0–7 of `docs/imaging/pipeline_spec.md` (Image Quality & Classical CV baseline). Model training is intentionally NOT part of this phase (starts at Phase 5).

## Commit map (9 logical commits)

| Commit | Scope |
| --- | --- |
| `f6eae4a` | Stage 0 scaffolding, quality gates, report fixtures, configs |
| `92520ee` | Stages 1–2 classical CV (complete) |
| `98b933b` | Tests (1/2) |
| `34c2efc` | Tests (2/2) |
| `051434e` | Export, denoise-preservation experiment, benchmarks |
| `00ff2e7` | Documentation & packaging |
| `20c8f8f` | README + decisions D-011..D-013 |
| `4748449` | fix: `load_image` import |
| `88153ee` | `data/README.md` data policy |

## Evidence

- Tests: **120 passed / 7 skipped** on the data-free environment (57 foundation + 70 Phase 4 tests; the 7 skips are the real-data integration tests, which auto-skip when authorized dataset copies are absent — by design, CI-safe). **127 passed** on the data-bearing environment.
- Crack-preservation experiment (24 synthetic cells with known 1-px cracks, seed 7): all **PRESERVING** ops (`normalize_minmax`, `unsharp_mask`, `clahe_strong`, `clahe`, `fast_nlm`, `bilateral`) retain cracks at ratio **1.00**; **ERASING** ops (`clip_percentiles`, `gaussian_blur` family, `median_blur` family) drop contrast to **0.01–0.42**, with median filters destroying 1-px cracks outright. The default pipeline config therefore ships with **no enhancement ops enabled**.
- Geometry (synthetic ground truth): boundary quad found with `fallback=False`, rectification reprojection error **< 1 px**, grid recovered **exactly 2×3**, busbar detection **3/3** via data-driven width split, cell bboxes mapped back to original coordinates via inverse homography.
- Benchmarks (stored-file processing only — no real-time/capture claims): ELPV 300×300 P50 **24.8 ms** / P95 **26.9 ms** (n=60); SUPSI ~3 MP P50 **1996 ms** / P95 **2183 ms** (n=8); synthetic 2×3 module full path P50 **243 ms** / P95 **264 ms** (n=20); peak memory p95 **14.5 MB**.
- Tree consistency: full blob-SHA comparison of local tree vs remote `phase4` — **121 files, 0 missing / 0 mismatched / 0 extra**.

## Honesty notes

1. Quality-gate thresholds are documented `placeholder-v0` values (decision D-012); recalibration awaits a reference capture set (blocked on camera, DEP-006). `threshold_source` is recorded in every processing report so audits can see it.
2. ELPV/SUPSI images are cell-level and already corrected; the pipeline **never re-rectifies** them (enforced at pipeline construction and asserted by integration tests). Geometric correction is validated only on synthetically warped module images.
3. `data/manifests/elpv/split_manifest.json` is intentionally NOT committed: the ELPV split is deterministically regenerable (seed 42, SHA-256 pinned in `split_summary.json`, 0 validation errors). See `data/README.md`.
4. Datasets are never committed. ELPV: CC BY-NC-SA 4.0. SUPSI: CC BY 4.0 with the L5 protocol constraint on power labels (calibration-transfer corpus only — never a population benchmark).
5. This PR produces **no power-loss numbers**; power estimation is gated by FR-013 / ML-010 and starts after the Phase 5 model work.

## How to review

- Walk the diff using the commit map above (each commit is a coherent unit).
- Run the pytest suite on the data-free environment → expect **120 passed, 7 skipped**; with authorized local dataset copies → expect **127 passed**.
- Full acceptance matrix (deliverables 18/18, evidence sections A–G): `reports/phase4_acceptance_report.md`.
