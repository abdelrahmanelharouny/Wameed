# Wameed — Phase 4.1 Execution Report (CV Pipeline Hardening & Independent Verification)

**Date:** 2026-12-05 · **Branch:** `phase4.1-hardening` (created from verified `phase4` head `9293ddf89d17303a07d57dc7d23f18d04184b224`) · **Executor:** AI technical lead · **Companion to:** `reports/phase4.1_acceptance_report.md`.

---

## A. Branch & commit map (chronological, all on `phase4.1-hardening`)

| # | Commit | Type | Content |
| --- | --- | --- | --- |
| base | `9293ddf` | — | verified `phase4` head (task-stated starting commit; `88153ee` was superseded by 3 handover-doc commits: 25ad5b0, 0a51eff, 9293ddf) |
| 1 | `18ae41a` | feat | image integrity — explicit intensity policy, bit-depth semantics, metric interpretation (D-015/D-019); `io.py`, `quality.py`, `tests/test_imaging_io_p41.py` |
| 2 | `fc16f78` | feat | failure classification + strict-JSON report schema (D-018); `errors.py` (new), `report.py`, `common/__init__.py` |
| 3 | `156e3cf` | feat | coordinate reference system + independent geometry validation (D-016); `coordinates.py` (new), `geometry.py`, `tests/test_imaging_coordinates.py` |
| 4 | `82f06fc` | feat | grid acceptance decomposition (D-017); `grid.py` |
| 5 | `76d2b5f` | feat | structure coordinate restoration + detection-quality tags; `structures.py`, `synthetic.py`, tests (structures_p41, geometry_p41, grid_p41) |
| 6 | `5260fc0` | feat | pipeline image-state architecture + shared feature contract (D-014); `pipeline.py`, `features.py`, `__init__.py` |
| 7 | `9487987` | feat | enhancement chain helpers + W1 behavioral tests; `enhance.py`, `tests/test_imaging_pipeline_state.py` |
| 8 | `97dd697` | test | failure-policy & serialization regression tests; `tests/test_imaging_errors.py`, `tests/test_imaging_report.py` |
| 9 | `a1802b5` | experiment | structure-robustness manifest; `data/manifests/phase4.1/structure_robustness.json` |
| 10 | `8dab67e` | chore | packaging 0.3.0 + ruff config; experiment script; `pyproject.toml`, `scripts/experiments/exp_structure_robustness.py` |
| 11 | `2c55bf7` | refactor | ruff sweep src + scripts (no logic changes) |
| 12 | `aaa629f` | refactor | ruff sweep tests (unused imports only, zero assertion changes) |
| 13 | `46dbac6` | docs | README: Phase 4.1 status, repo map, quick start, CI badge |
| 14 | `1ad1bee` | docs | spec rev 1.1; governance addendum §9; RTM Phase 4.1 appendix |
| 15 | `2a03375` | docs | decision log D-014..D-019; Phase 4 report dated amendment |
| 16 | (this commit) | reports | acceptance + execution reports |

Commits are logical units; the branch TIP is the verified state (every commit's file snapshot uses the final tested content; intermediate commits may not each be independently test-green).

## B. Verification evidence (actual outputs, this environment)

- **Test suite (final state):** `200 passed / 0 failed / 0 errors / 7 skipped` in ~4.9 s — `python -m pytest tests -rs --junitxml=...`. Skips are EXPLICIT: 3× "authorized ELPV local copy not present", 4× "authorized SUPSI local copy not present".
- **Baseline before any modification:** `127 passed / 0 failed / 7 skipped` — recorded first, then the 73 new tests added (200 total).
- **Lint:** `ruff check src tests scripts` → **All checks passed** (ruff 0.17.6, config in pyproject: select E/F/W, E501 ignored).
- **Environment:** CPython 3.12.16, Linux sandbox; numpy 2.1.3, opencv 4.13.0.90, scikit-image 0.24.0, Pillow 11.3.0, pytest 9.0.2.
- **Experiment:** `python scripts/experiments/exp_structure_robustness.py` → committed manifest (seed 7, 27 cases, 7 conditions; count-correct 23/23 outside condition E; honest degradation bound at low contrast).
- **Benchmark re-run (synthetic):** full-module P50 266.1 ms / P95 284.1 ms / mem p95 14.5 MB (Phase 4: 243 ms) — the ~+9.5% is the price of full traceability (per-op characteristics, homography records, 4-frame coordinates). Phase 4 benchmark artifacts left UNTOUCHED (restored after a local run overwrote them). Real-data benchmarks NOT re-run (datasets absent here).

## C. Delivery mechanics & blockers (honest record)

1. **PR creation: NOT attempted via a working path — record preserved.** Phase 4's four `create_pull_request` attempts failed silently (empty PR list verified again at Phase 4.1 start: `list_pull_requests → []`). The complete review-only PR body for Phase 4 is at `reports/phase4_pr_description.md`. For Phase 4.1, the maintainer can open the PR manually: **base `main` ← compare `phase4` (or `phase4.1-hardening`) — comparison URL: https://github.com/abdelrahmanelharouny/Wameed/compare/main...phase4.1-hardening** — paste/point to the acceptance + execution reports as the PR body.
2. **GitHub Actions workflow (.github/workflows/ci.yml): BLOCKED by connector scope.** The push containing the workflow file was refused by the GitHub integration with `403 Resource not accessible by integration` — modifying workflow files requires the `workflow` permission scope, which this connector's installation does not have (all other file writes succeeded). The COMPLETE, validated workflow content is preserved below — a maintainer can add it manually (GitHub UI: Add file → Create file → paste → commit to `phase4.1-hardening`), after which the CI badge in README becomes live. The workflow runs exactly the commands verified locally in §B (ruff 0.17.6; pytest -rs on Python 3.10/3.12).
3. **gh CLI: not available** in the execution sandbox (`command not found`) — no alternative push path; `git ls-remote`/`fetch` confirmed the remote branch advanced as recorded above.
4. **No history rewrites, no force pushes, no branch deletions, no merges into main** — Git rules respected throughout.

### Blocked workflow file — verbatim content for manual addition (`​.github/workflows/ci.yml`)

```yaml
# Wameed CI — Phase 4.1 (Workstream 6.3)
#
# Runs the complete DATA-FREE test suite: the research datasets (ELPV, SUPSI)
# are licensed artifacts that are never committed, so their integration tests
# auto-skip when the authorized local copies are absent. Skips are REPORTED
# explicitly (-rs) — a skip is visible, never silent.
#
# - Test failures fail the job (default pytest behavior; no weakening).
# - Linting: ruff with the error-focused rule set pinned in pyproject.toml
#   ([tool.ruff.lint] select = ["E","F","W"]) — real defects, not style churn.

name: CI

on:
  push:
    branches:
      - main
      - phase4
      - phase4.1-hardening
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  lint:
    name: lint (ruff)
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install ruff
        run: python -m pip install --upgrade pip && pip install ruff==0.17.6
      - name: Ruff check (src, tests, scripts)
        run: ruff check src tests scripts

  test:
    name: tests (py${{ matrix.python-version }}, data-free)
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.10", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - name: Upgrade pip
        run: python -m pip install --upgrade pip
      - name: Install project + imaging extras
        run: pip install -e ".[imaging,dev]"
      - name: Show environment
        run: |
          python -c "import sys, numpy, cv2, skimage, PIL; print(sys.version); print('numpy', numpy.__version__); print('cv2', cv2.__version__); print('skimage', skimage.__version__); print('pillow', PIL.__version__)"
      - name: Run full test suite (data-bearing tests auto-skip without datasets)
        run: pytest -rs --junitxml=pytest-results.xml
      - name: Summarize skips explicitly
        if: always()
        run: |
          python - <<'PY'
          import xml.etree.ElementTree as ET
          root = ET.parse("pytest-results.xml").getroot()
          suites = [root] if root.tag == "testsuite" else list(root)
          for s in suites:
              print(f"tests={s.get('tests')} failures={s.get('failures')} "
                    f"errors={s.get('errors')} skipped={s.get('skipped')}")
              for case in s.iter("testcase"):
                  sk = case.find("skipped")
                  if sk is not None:
                      print(f"  SKIPPED {case.get('classname')}.{case.get('name')}: "
                            f"{(sk.get('message') or '').strip()}")
          PY
      - name: Upload test results
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: pytest-results-py${{ matrix.python-version }}
          path: pytest-results.xml
          if-no-files-found: error
```

## D. Honesty declaration

- **Executed and verified:** everything in §B was run in this session against the exact file states committed here; the final synced state was re-verified (200/0/7 + ruff clean) AFTER aligning local files with the pushed canonical versions.
- **Not executed here:** the GitHub Actions hosted run (connector scope — §C.2); the data-bearing test suite (licensed datasets absent); real-data benchmarks.
- **Environment notes:** two transient sandbox recycles occurred mid-session (pip state reset; one re-install of ruff). No work was lost; file-mode-only diffs (644→755) in the local clone are sandbox artifacts and were never pushed as content.
- **Placeholders:** none invented — quality thresholds remain D-012 placeholders; the code license remains D-009 TBD (maintainer decision).

## E. Maintainer next steps

1. Review `phase4.1-hardening` (comparison URL in §C.1); merge on approval or leave as review-only.
2. Add `.github/workflows/ci.yml` from §C.2 (one-time, 2 minutes) to activate CI; the README badge will go live.
3. Optionally open the Phase 4 review PR using `reports/phase4_pr_description.md`.
4. Owner decisions still open: code license (D-009), branch protection for `main` (governance §9).
5. Re-run the data-bearing suite where authorized copies exist (integration tests + real-data benchmarks).
