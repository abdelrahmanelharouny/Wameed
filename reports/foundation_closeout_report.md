# Wameed — Foundation Closeout Report (Phase 0–3 wrap-up)

**Date:** 2026-12-04 · **Scope:** closure items assigned before Phase 4 — ELPV split manifest + near-duplicate detection, SUPSI download/audit/loader, eligibility policy, camera verification, full test re-run.
**Status convention:** Complete / Complete (pending external sign-off) / Awaiting external dependency / Not started.

---

## 1. What was executed (all with real data)

| Item | Artifact | Status | Evidence |
| --- | --- | --- | --- |
| Perceptual near-duplicate detection (DATA-003) | `src/wameed/data/duplicates.py` (aHash/dHash, configurable size, union-find) + `tests/test_duplicates.py` | **Complete, executed on ELPV** | `data/manifests/elpv/near_duplicates.json` |
| ELPV split manifest (DATA-004/ML-007) | `scripts/data_audit/make_elpv_splits.py` | **Complete, executed** | `data/manifests/elpv/split_manifest.json`, `split_summary.json` |
| SUPSI download (CC BY 4.0, official channel) | `scripts/data_audit/download_supsi.sh` (resumable, official Mendeley zip endpoint) | **Complete** | zip 1,374,422,303 bytes, SHA-256 `b24ce781...d95ab7427` |
| SUPSI audit | `scripts/data_audit/audit_supsi.py` | **Complete, executed** | `data/manifests/supsi_pv_el_hdr_bw/audit_report.json`, `dataset_manifest.json`, `reports/supsi_audit_summary.md` |
| SUPSI loader | `src/wameed/data/loaders/supsi.py` + unit + **real-file integration test** | **Complete + tested** | `tests/test_loaders_supsi.py` (5 unit + 1 integration) |
| Dataset eligibility & readiness policy | `docs/datasets/eligibility_policy.md` | **Complete** | license matrix + capability readiness matrix |
| G2 EE review package | `docs/hardware/g2_ee_review_checklist.md` | Complete — awaiting EE (DEP-005) | review questions + sign-off record template |
| Registry/card/access docs updated for SUPSI | `dataset_registry.yaml` v2026-12-04.2, SUPSI card, `download_access.md` | Complete | download_status → `downloaded_locally` with evidence |
| Camera abstraction re-verification | `tests/test_camera.py` re-run | Complete (8/8 pass) | test suite output below |

## 2. Real results (executed 2026-12-04, not estimates)

### 2.1 ELPV near-duplicate detection — finding + policy decision

A first pass with 8×8/64-bit dHash at distance ≤ 6 produced a **1039-image mega-cluster** (40% of the dataset) mixing every severity label — evidence that coarse hashes cluster structurally-similar cells (same busbar/finger layout), not true re-captures. A threshold sweep with 16×16/256-bit dHash was then run and is recorded in the manifest:

| Threshold (of 256 bits) | Pairs | Clusters | Images | Max cluster | Mixed-label clusters |
| --- | --- | --- | --- | --- | --- |
| ≤ 4 | 6 | 4 | 10 | 4 | 1 |
| 8 | 59 | 28 | 67 | 10 | 5 |
| 12 | 215 | 86 | 221 | 17 | 20 |
| 16 | 541 | 141 | 437 | 24 | 40 |
| 20 | 1084 | 167 | 625 | 53 | 47 |
| 28 | 3298 | 198 | 1023 | 107 | 71 |
| 40 | 10647 | 193 | 1417 | 745 | 72 |

**Governance decision:** leakage groups use **256-bit dHash, distance ≤ 4** (conservative true-duplicate criterion): 4 clusters / 10 images — `{cell0004, cell1022, cell1030, cell1043}`, `{cell0357, cell0358}`, `{cell1741, cell2283}`, `{cell1745, cell2287}`. Looser similarity groups are recorded as analysis-only and never used as split groups.

### 2.2 ELPV split manifest

- 2,624 samples → **2,618 groups** (4 near-dup clusters + 2,614 singletons); strata = (defect_probability, module_type); seed 42; ratios 70/15/15.
- **Result: train 1,836 (70.0%) / val 395 (15.1%) / test 393 (15.0%)**; `validate_split_manifest` → **0 errors** (coverage, group integrity, SHA-256 cross-split leakage all clean).
- Known limitation L6 (no module IDs) documented in the manifest itself.
- Commit policy: `split_summary.json` (aggregates + **manifest fingerprint SHA-256 `d98d2f53...63b04b0d1`**) and `near_duplicates.json` (cluster membership + policy) are committed; the full `split_manifest.json` (138 KB, per-sample ids) is generated locally and **byte-identically reproducible** via `python scripts/data_audit/make_elpv_splits.py` (deterministic seed + sorted order).

### 2.3 SUPSI download + audit + loader

- Official Mendeley "download all" zip: 1.28 GB (1,374,422,303 bytes), SHA-256 recorded; extracted to `data/raw/supsi/PV_EL_HDR_BW_Test_DB` (data/ + images/EL|BW|HDR + 5 txt docs).
- Audit: **260 files (252 PNG + 3 CSV + 5 TXT), 0 corrupt, 0 exact duplicates**; 8-bit PNGs ~2950–2990 × 2540–2600 px at 500 DPI per FILE_INFO. **Real observation for Phase 4:** PIL modes are mixed — `L` 148, `RGB` 74, `RGBA` 30 — so Stage-0 input validation must normalize channels explicitly and record what it did (never silently).
- Measurement sets: **84** (cell `0.1` → 38, cell `0.2` → 46); every set has EL+BW+HDR siblings (0 missing).
- Native label distributions (verbatim, DATA-005): degradation `severe 22, critical 17, minor 16, light 8, moderate 8, Catastrophic 5, none 2, high 2, low 2, medium 2` — note inconsistent casing in the source CSV, preserved and flagged.
- Protocol power loss (V·I, halogen lamp): 0–100%, mean 30.3%; P_alo_light 0–209.72 mW (mean 136.9); V_EL ∈ {6.8, 7.1, 7.27, 8.0, 8.7, 9.3, 9.7} V.
- Loader carries the protocol caveat on every sample (`protocol_note`) and the two-cell specimen warning (L5) in the manifest. **No watts are ever derived from images.**

## 3. Test suite (actual output)

```
57 passed, 46 warnings in 1.35s
```

46 original tests + 11 new: near-dup (5: identical→0 distance, noise≤threshold, unrelated far, cluster separation, group map), SUPSI (6: native labels/manifest, power stats, missing EL raises, duplicate set code raises, missing root, **real-file integration** — skipped automatically when the authorized local copy is absent, so CI stays green without data).

Warnings are Pillow deprecations (`mode=` parameter, removal planned 2026-10) in test fixtures only — cosmetic, non-blocking, noted for cleanup.

## 4. Honesty section (what is real, what is pending)

- **Real:** everything in §1–3 — executed locally against the authorized copies; manifests committed under `data/manifests/` (metadata only).
- **Pending external:** G2 EE review (DEP-005); PVEL-AD written license (DEP-002); DuraMat manual access check; CWRU file availability re-check; role assignments.
- **Not claimed:** no training has occurred (Phase 5+); no power values derived from images; cross-dataset generalization has no second authorized training source today (see eligibility policy §2).
- **Data never enters git:** raw copies stay under `data/raw/` (gitignored); only aggregate manifests are committed.

## 5. Handover to Phase 4

Phase 4 (Image Quality & Classical CV Baseline) proceeds on the `phase4` branch with exactly two authorized corpora: ELPV (cell-level, pre-corrected 300×300) and SUPSI (cell-level, pre-rectified ~3000×2560). Module-level rectification paths (FR-006) are exercised via synthetic full-module fixtures and `MockCamera` frames; dataset images are **never** re-rectified (master §12.3 rule).
