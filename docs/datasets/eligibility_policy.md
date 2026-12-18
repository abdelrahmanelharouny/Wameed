# Dataset Eligibility & Readiness Policy

**Date:** 2026-12-04 · **Owner:** data governance (this file is normative for every phase that touches data)
**Rule:** a dataset may serve a Wameed purpose only when license, provenance and schema conditions are met (G1). This file is the operational answer to "can I use X for Y?" — the registry records the underlying evidence.

## 1. License eligibility per dataset (what may be done, today)

| Dataset | License (verified) | Research training use | External/publication use | Commercial use | Blocking condition |
| --- | --- | --- | --- | --- | --- |
| ELPV | CC BY-NC-SA 4.0 (images) | **YES** | YES with attribution + ShareAlike for adaptations | **NO** (owner contact required) | — |
| SUPSI PV_EL_HDR_BW | CC BY 4.0 | **YES** | YES with attribution | YES with attribution | — |
| UCF-EL-Defect | Unknown (not stated) | NO | NO | NO | Written license clarification |
| BenchmarkELimages | Unknown | NO | NO | NO | Written license clarification |
| PVEL-AD | Restricted (request form) | NO | NO | NO | Signed request form + written terms |
| PVEL-S (Kaggle) | Unknown ("Unknown" on Kaggle) | NO | NO | NO | Written license clarification |
| DuraMat crack benchmark | Unverified (bot-blocked) | NO | NO | NO | Manual access + license check |
| CWRU SDLE (OSF 4qrtv) | CC BY 4.0 (page) — **no files** | NO | NO | NO | Files must actually appear |
| Solar-Cell-Segmentation | CC BY-NC-SA 4.0, **derived from ELPV** | YES **only under L1 split governance** | YES with attribution | NO | Shared split with ELPV mandatory |
| Jülich/ZAE DOI | Dead link (404) | NO | NO | NO | Never (closed record) |

**Global rules (repeat, non-negotiable):**
1. `unknown_requires_review` / `restricted_request_required` ⇒ **no use of any kind** until resolved in writing.
2. Non-commercial datasets never enter any deliverable that could be commercialized (product demo screenshots, paid pilots, industrial deployments).
3. Redistribution: no dataset (or substantial derived copy) is committed to git or re-shared; manifests carry metadata only.
4. Derived datasets (Solar-Cell-Seg from ELPV; PVEL-S possibly from PVEL-AD) inherit restrictions and **add** leakage governance (L1–L4).

## 2. Readiness matrix — Wameed capabilities vs datasets (2026-12-04)

Legend: **READY** = authorized + locally verified; **PENDING** = authorized but access/verification incomplete; **BLOCKED** = external dependency.

| Capability (phase) | ELPV | SUPSI | UCF | Benchmark | PVEL-AD | Solar-Seg | CWRU | DuraMat |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Quality gates / preprocessing (P4) | READY | READY | — | — | — | — | — | — |
| Cell-level classification (P5) | **READY** (severity target) | READY (protocol-regression only) | — | — | — | — | — | — |
| Semantic segmentation (P7) | PENDING (needs Solar-Seg masks, L1) | — (no masks) | BLOCKED (license) | BLOCKED (license) | — | PENDING (L1 governance) | BLOCKED (no files) | BLOCKED (access) |
| Object detection (P6) | — (no boxes) | — | — | — | BLOCKED (license) | — | — | — |
| Module geometry / cell extraction (P4/P8) | — (cell-level only) | — (cell-level, pre-rectified) | — | — | — | — | BLOCKED (no files) | — |
| Power-loss calibration (P10) | — (no measurements) | **READY (proof-of-concept only, L5)** | — | — | — | — | — | — |
| Independent external test | READY (held-out split) | READY (protocol-bound) | BLOCKED | BLOCKED | BLOCKED | **NEVER** (L1) | BLOCKED | BLOCKED |

**Readiness conclusions (honest):**
- Phase 4 (this repo's current phase) can proceed fully on **ELPV + SUPSI** — both authorized, downloaded, audited, loaded by tested adapters.
- Phase 5 classification has exactly one usable training corpus (ELPV) — cross-dataset generalization claims (RQ6) currently have **no** second authorized training source; this is recorded, not hidden.
- Phase 7 segmentation and Phase 6 detection are **blocked by license reviews**, not by engineering. The dependency register (governance §6) is the tracking place.
- Phase 10 power calibration has one protocol-bound source (SUPSI, 2 physical cells) — proof-of-concept scope only (RQ4 negative-result path is pre-authorized if evidence is insufficient).

## 3. Enforcement hooks (implemented)

- `wameed.data.registry` validates every registry entry (status enums, evidence required).
- `wameed.data.loaders` refuses to invent loaders for datasets whose native files are absent.
- `wameed.data.duplicates` + `wameed.data.splits` enforce leakage governance before any training use (near-duplicate clusters share split groups; SHA-256 cross-split check).
- Split manifests are immutable JSON with seed + policy; `validate_split_manifest` must return `[]` before any training run (checked in `scripts/data_audit/make_elpv_splits.py`, exit code 2 on failure).

## 4. Phase 6 MSPS eligibility addendum (verified 2026-12-18)

MSPS (DOI 10.5281/zenodo.21549573) is the selected source for the first Phase 6 detection baseline. Its companion repository declares CC BY 4.0 and documents 1,500 EL crops, an official 1,000/500 split, and binary expert masks. The archive has not yet been downloaded or audited in Wameed; the registry therefore records it as open for download but not downloaded locally.

Permitted baseline scope:
- One binary foreground category: `defect_region`.
- Convert 8-connected components in the binary expert masks into XYXY boxes.
- Preserve the official test split; carve validation from official train only.
- Cite the DOI and accompanying work; preserve CC BY 4.0 attribution requirements.

Prohibited claims:
- Do not imply MSPS provides 12 defect classes or native instance-level boxes.
- Do not call mask-derived boxes independent human box annotations.
- Do not claim group-disjoint, unseen-module, multi-camera, electrical, or power-loss validation.
- Do not commit the dataset, masks, predictions, or trained weights.

PVEL-AD remains the candidate for a later fine-grained multi-class detection task only after its request and license conditions are explicitly satisfied.