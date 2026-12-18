# Wameed Project Governance

**Version:** 0.1 · **Date:** 2026-12-04 · Reference: master §25–§29.

## 1. Roadmap & Gates (P0–P16)

| Phase | Focus | Gate (mandatory pass condition) |
| --- | --- | --- |
| P0 Initiation | Charter, scope, SRS, governance | **G0:** scope/requirements reviewed; claims consistent with available data — *pending user/team sign-off* |
| P1 Dataset audit | Sources, licenses, integrity | **G1:** no dataset enters training without verified provenance, license, schema, dedup |
| P2 Hardware feasibility | Camera/excitation design, safety | **G2:** hardware direction + acquisition architecture + safety plan approved by qualified electrical engineer |
| P3 Data platform | Loaders, ontology, splits, tests | **G3:** a second developer can reproduce data preparation from docs + authorized files |
| P4 Quality & classical CV | Preprocessing, quality gates | Transformations do not distort crack geometry |
| P5 Classification | ELPV baseline | Documented performance on non-leaked split with stated limits |
| P6 Detection | MSPS binary defect-region baseline; PVEL-AD multi-class work is access-gated | Held-out AP50/AP50:95, with derived-box and one-class limits explicit |
| P7 Segmentation | MSPS binary U-Net baseline; multi-class sources remain license-gated | Held-out Dice/IoU and mask review; no generalization claim without external test |
| P8 Geometry | Metrics engine | Metrics agree with manual references |
| P9 Connectivity | Topology graph | Graph connectivity ≠ power loss without calibration |
| P10 Power model | Calibration | Insufficient data ⇒ ship as experimental/relative only |
| P11 Real-time pipeline | Capture events, queues | Every capture traceable; no silent diagnostic loss |
| P12 Optimization | ONNX/TensorRT, benchmarks | Targets met without unacceptable recall/segmentation drop |
| P13 Application | Dashboard, reports | Non-developer can run a session end-to-end |
| P14 Integration | E2E validation | No open Critical/High issues in data integrity/safety/traceability |
| P15 Field pilot | External validation | Sample size & conditions explicitly stated; no overgeneralization |
| P16 Release | Docs, handover | Third party reproduces a documented result unaided |

## 2. Sprint plan (2-week cadence, S01–S16, master §26)

S01 charter/scope/risk → S02 dataset contracts and provenance tooling → S03 loaders/dedup/splits → S04 preprocessing & quality baseline → S05 ELPV classifier + acceptance tooling → S06 MSPS U-Net binary segmentation + mask metrics → S07 MSPS binary defect-region detection; PVEL-AD fine-grained detection after access approval → S08 cell/module geometry → S09 geometry metrics → S10 electrical graph prototype → S11 SUPSI parsing/calibration → S12 camera adapter/mock stream → S13 real-time inference/optimization → S14 dashboard live view → S15 reports/security/integration → S16 HIL/field validation/release.
**Power-loss calibration and field pilot may require extra sprints; they are never compressed to fit a schedule.**

## 3. Milestones

M0 = G0 passed (project baseline) · M1 = clean data registry (S03) · M2 = first baselines (S05–S07) · M3 = geometry + electrical prototype (S09–S11) · M4 = real-time lab demo (S12–S14) · M5 = release candidate + evidence package (S16).

## 4. Risk register (top items, master §27)

| Risk | Prob. | Impact | Mitigation |
| --- | --- | --- | --- |
| Dataset overlap / train-test leakage | High | High | Hashes, source IDs, group split, audit tooling (implemented) |
| Incompatible class labels across datasets | High | High | Native labels + canonical ontology + versioned mappings (implemented) |
| Extremely rare classes (PVEL-AD tail) | High | Med/High | Class-wise reporting; no general claims |
| Camera/domain shift | High | High | External tests; camera metadata; cautious domain adaptation |
| Thin-crack mask quality | Med/High | High | High-res patches, boundary metrics, expert review |
| Watts-from-image-only overclaim | High | Very High | Level separation, uncertainty, NOT_ESTIMABLE states |
| SUPSI limited to ~2 cells | High | High | Proof-of-concept framing; collect more specimens |
| Camera procurement delay | Med | High | Mock camera + file mode first (implemented) |
| Electrical exposure during field work | Low/Med | Catastrophic | Qualified staff, LOTO, interlocks; never software-authorized |
| Real-time overclaim | Med | High | Precise latency definitions, end-to-end measurement |
| Misleading user reports | Med | High | Status labels, uncertainty display, engineering review |

## 5. Assumption register

| ID | Assumption | Validation |
| --- | --- | --- |
| A-001 | Dataset URLs/availability remain stable during Phase 4+ | Re-verify at download time (registry records 2026-12-04 status) |
| A-002 | A qualified electrical engineer will review Phase 2 outputs | **Open** — see issue tracker |
| A-003 | Team members will be assigned to roles before P4 | **Open** |
| A-004 | Development hardware with GPU becomes available by P5 | **Open** |

## 6. Dependency register

| ID | Dependency | Blocks | Status |
| --- | --- | --- | --- |
| DEP-001 | GitHub repository access (owner creates repo) | All pushes | **Owner action pending** |
| DEP-002 | PVEL-AD signed request form and written terms | Fine-grained multi-class detection | Access/license gate open |
| DEP-003 | Kaggle account for PVEL-S + license clarity | PVEL-S experiments | Not started |
| DEP-004 | DuraMat/CWRU re-check | External crack/module tests | Re-check scheduled |
| DEP-005 | Qualified EE approval | Any energized hardware work | Not started |
| DEP-006 | Camera procurement decision | P11–P12 hardware path | Open decision OD-01 |

## 7. Definition of Ready / Done (master §26.1–26.2)
**Ready:** requirement testable; dependencies available or mocked; inputs/outputs + acceptance known; safety/license risks covered.
**Done:** implementation complete; unit/integration tests pass with evidence; metrics/logs attached; docs updated; no secrets or unlicensed data; domain review; failure cases recorded.

## 8. Open decisions (OD, from master §28) — tracked as GitHub issues
OD-01 camera model/sensor tech · OD-02 hardware target · OD-03 first physical target · OD-04 field vs lab MVP · OD-05 module configuration · OD-06 excitation protocol (EE-owned) · OD-07 segmentation ontology freeze · OD-08 power target variable · OD-09 additional measured data · OD-10 frontend stack · OD-11 storage deployment · OD-12 user roles/security model · OD-13 release target.

---

## 9. Phase 4.1 governance addendum (2026-12-05)

- **Licensing (WS6.5):** D-009 remains OPEN — no code license chosen yet; `pyproject.toml` keeps `license = {text = "TBD"}` and no LICENSE file is committed (nothing implies reuse rights). This is a maintainer decision, deliberately NOT invented by the implementer.
- **Branch protection (WS6.5):** assessed and DOCUMENTED, not changed — repository admin settings require explicit owner authorization; current branches (`main`, `phase4`, `phase4.1-hardening`) are unprotected. Recommended (owner action): protect `main` (require PR + CI), enable the CI workflow's status checks.
- **Review-only PR workflow (G2):** automated PR creation did not persist during the assisted Phase 4 session (4 attempts; connector write path blocked, `gh` CLI unavailable — recorded in `reports/final_handover_report.md`). The complete Phase 4 PR body is preserved at `reports/phase4_pr_description.md` for manual opening. Phase 4.1 follows the same rule: dedicated branch, NO merge into `main`, no history rewrites.
- **New decisions:** D-014..D-019 (see `docs/decisions/decision_log.md`).


---

## 10. Phase 5 governance addendum — Classification Baseline

- **Scope lock:** ELPV is used for four-level cell severity-proxy classification only. It does not supply physical defect-type ground truth. Predictions must not be relabelled as crack/finger/busbar/corrosion diagnoses.
- **Baseline lock:** compare HOG+balanced RBF-SVM with one grayscale ResNet-18 trained from scratch. No model zoo sweep or unreviewed augmentation is in scope.
- **Leakage gate:** the exact local split manifest must match the committed SHA-256 summary; near-duplicate groups and exact image hashes must not cross partitions. ELPV lacks per-image module identity, so module-level/cross-module validation is not possible and must not be claimed.
- **Calibration gate:** temperature scaling and the `UNCERTAIN` threshold are fitted on validation only. Test is a one-time held-out report and is excluded from tuning/model selection.
- **License boundary:** ELPV image data is CC BY-NC-SA 4.0. Keep raw files, full local split manifest, trained weights and predictions outside Git. Commercial use or redistribution requires a separate rights review.
- **Phase 5 status:** the implementation and synthetic code preflight are delivered on `phase5-classification-baseline`; the real-data scientific acceptance gate remains **OPEN/BLOCKED** until both models are trained on authorized ELPV data and metrics/error cases are reviewed. Do not advance to a generalized classification claim or close the gate based only on synthetic tests.

---

## 11. Main-branch consolidation and Phase 5.1 / Phase 6 addendum (2026-12-18)

- **Repository source of truth:** `main` is the only active integration branch. PR #4 merged the completed Phase 4.1–4.3 and Phase 5.0 implementation line into `main`; old phase branches are historical references, not integration targets. CI push triggers are restricted to `main`; pull requests are still supported when isolation is useful.
- **Phase 5.1:** implementation/evidence validation is added. Scientific acceptance remains BLOCKED until the authorized local ELPV images and pinned full split manifest are used to train both baselines, held-out outputs pass the validator, and a domain owner reviews error analysis and Model Cards.
- **Phase 6:** MSPS is the selected source for a one-class defect-region detector. Binary masks are converted to 8-connected component boxes. This is not PVEL-AD's multi-class task. The MSPS archive must be downloaded and audited before real training; no real-data acceptance is recorded from synthetic tests.
- **License boundary:** MSPS companion repository declares CC BY 4.0; cite the Zenodo DOI and authors. The PVEL-AD request process and written terms remain mandatory for any PVEL-AD use.
- **Evidence language:** hosted CI and synthetic tests prove software contracts only. They do not close real-data scientific or field-acceptance gates.

---

## 12. Dataset-last development policy and Phase 7 software baseline (2026-12-18)

- **Development order:** complete reusable software contracts, adapters, model code, configuration, artifact formats, CLI workflows and synthetic fixtures before the consolidated local dataset run. Missing local datasets are data-execution gates, not reasons to pause independent software implementation.
- **Dataset boundary:** the committed dataset registry remains authoritative. No archive, image, mask, or trained weight is added to Git. Each adapter fails closed on schema, pairing, count, and integrity inconsistencies and emits local provenance.
- **Phase 7:** the first segmentation implementation is a one-class grayscale U-Net on MSPS binary expert masks. MSPS is reused by Phase 6 detection and Phase 7 segmentation. UCF-EL-Defect and BenchmarkELimages remain optional multi-class sources pending license/schema approval.
- **Test discipline:** validation comes only from official training data; checkpoint and threshold selection never use official test. Synthetic CI proves software contracts only.
- **Working convention:** main is the sole integration branch. Temporary branches are not created for routine phase work unless isolation is required for a concrete reason.


---

## 13. Phase 8 geometry software baseline (2026-12-18)

- **Input contract:** a reviewed or model-produced binary defect-region mask with an explicit source image reference.
- **Measurements:** pixel area/fraction, pixel-edge perimeter, skeleton length, connected components, component boxes and centroids.
- **Physical units:** mm/mm² are emitted only with both axis scales and a calibration ID/source; anisotropic scale and area uncertainty are supported.
- **Semantic boundary:** visual defect geometry is not automatically inactive electrical area, electrical disconnection, or power loss.
- **Remaining gate:** validate measurements against manual reference masks and a calibrated imaging plane before making engineering-accuracy claims.


---

## 14. Phases 9–10 software baselines (2026-12-18)

- **Phase 9:** observed busbar/finger masks feed pixel-topology analysis; only independently reviewed interruption annotations may be excluded. Outputs are candidates, always REVIEW_REQUIRED / NOT_MEASURED; C06 is not asserted from pixels.
- **Phase 10:** paired V/I measurement records produce protocol-specific output-power comparisons with uncertainty. Comparison is rejected unless specimen, condition, protocol and instrument calibration match.
- **Power-model gate:** a visual-to-power predictor is disabled until independent specimens, paired image/electrical evidence, declared validity domain, calibration validation and domain review exist. SUPSI's two physical cells are not a generalization benchmark.


---

## 15. Phase 11 capture runtime software baseline (2026-12-18)

- Each capture is persisted before entering a bounded diagnostic queue.
- Queue saturation blocks by default; optional reject mode retains the frame and records an explicit backpressure status.
- Per-capture source, metadata, result/error and lifecycle status are durable; append-only event log is fsynced.
- Shutdown must drain diagnostic jobs; silent cancellation is disabled.
- Real camera trigger gating, sensor-side buffering and throughput acceptance remain hardware-in-the-loop requirements.


---

## 16. Dataset-last local installation contract (2026-12-18)

- The selected local dataset locations are frozen in configs/datasets/local_layout.yaml and docs/datasets/final_local_layout.md.
- The first consolidated research run requires ELPV (Phase 5), MSPS (Phases 6–7), and SUPSI (protocol-specific measured-power proof-of-concept).
- MSPS is reused for detection and segmentation to avoid duplicating data sources.
- Camera-reference capture manifests, reviewed topology annotations and electrical comparison pairs remain separate optional evidence inputs, each with an explicit schema.
- PVEL-AD remains excluded until written access/licence clearance. UCF-EL-Defect and BenchmarkELimages remain excluded until licence/schema review.
- Preflight checks local files only. It never downloads, modifies or adds datasets to Git.


---

## 17. Consolidated dataset-last execution workflow (2026-12-18)

- Required local sources are ELPV, MSPS and SUPSI at the exact paths in configs/datasets/local_layout.yaml.
- One-shot execution stops before training if any required adapter, sample count, image/mask pairing, dimensions or exact-image split check fails.
- The run executes ELPV audit and leakage-safe split generation; Phase 5 HOG-SVM/ResNet-18 and evidence validation; Phase 6 MSPS detection; Phase 7 MSPS segmentation; Phase 8 geometry summaries; and Phase 11 file-mode imaging.
- Phase 4.3 camera calibration/reference validation and Phase 9/10 evidence analysis are conditional on independent manifests and review requirements.
- Each step writes a log and status record under the full-run directory. The root run manifest records completed, failed and skipped steps.
- The workflow is dataset-last: no training occurs until preflight passes, and no dataset download is performed by the application.


---

## 18. SUPSI Phase 10 descriptive proof-of-concept (2026-12-18)

- The consolidated run generates a descriptive report from SUPSI's native V/I-derived protocol labels and P_alo_light values after audit.
- It validates 84 sets, two physical specimens, complete EL/BW/HDR triplets, numeric measured-power fields and a source CSV SHA-256.
- No predictive model is fitted and no random sample-level train/test split is created. The report is explicitly protocol-specific and non-generalizable.
- The local ELPV per-image split manifest is ignored by Git and remains on the developer's machine.


---

## 19. Phase 6–11 engineering completion gates (2026-12-18)

- Phase 6 retains the MSPS one-class detector and adds a separate reviewed-COCO multi-class detector. Subtype labels are never inferred from MSPS binary masks. Small/medium/large recall is reported alongside per-class AP; specimen-group leakage is blocked. Empirical acceptance remains conditional on reviewed subtype annotations and a real training run.
- Phase 7 adds a scratch-initialized, project-specific SegFormer-style model and a same-split U-Net comparison. The official MSPS test is not used for checkpoint or threshold selection. This does not establish new-module generalization because public MSPS specimen-group identifiers are unavailable.
- Phase 8 adds planar homography calibration, independent check-point acceptance, calibration artifact integrity, physical mask metrics and module cell-grid assignment. It applies only to masks in the calibrated camera/plane/resolution; visual defect area is not called electrically inactive area.
- Phase 9 adds an explicit graph of observed finger segments and busbar regions with visible paths/disconnections. Graph edges represent image-mask contact only; electrical state remains NOT_MEASURED and C06 remains unasserted until independent electrical evidence exists.
- Phase 10 adds protocol-/instrument-specific non-negative power-loss calibration, specimen-disjoint holdout and feature-domain checks. A minimum of eight independent specimens and full-rank features are software entry gates; SUPSI two-cell data is descriptive only. External-site validation is not claimed.
- Phase 11 adds a generic GenICam/Harvester adapter, durable capture persistence, bounded backpressure, lifecycle-safe shutdown, capture reconnect retries, processing retries and a gated HIL test. The live-camera CLI is available, but HIL and throughput acceptance require the actual camera, vendor CTI producer and calibrated capture setup.
- These phases do not authorize Phase 12 until local reviewed annotations, reference calibration and electrical measurements are placed and relevant real-data acceptance runs are recorded. Camera HIL evidence remains hardware-specific.


---

## 20. Durable full-run journaling and output isolation (2026-12-19)

- Each child step is atomically journaled as RUNNING before launch and as COMPLETE, FAILED or INTERRUPTED after exit. Optional skipped steps are persisted immediately.
- Child stdout/stderr stream directly to the step log; the runner does not accumulate unbounded subprocess output in memory. Each child step has a configurable wall-clock timeout (default 12 hours).
- ELPV/SUPSI audit reports and ELPV split manifests are stored under the unique run directory. Phase 5 consumes the split and audit manifests generated in that same run; the consolidated runner does not overwrite shared data/manifests or reports paths.
- The run manifest records source-control revision/dirty state, Python/platform/package versions, hashes for compact configuration and annotation manifests, preflight results, command arguments, step timings/return codes/log paths, and an artifact inventory. Files up to 64 MiB are SHA-256 hashed; larger outputs retain size/path without an expensive digest.
- Forced termination may leave the current step marked RUNNING. Automatic resume is intentionally unsupported because partial model/checkpoint outputs are not safe to reuse without phase-specific validation. Start a new unique run directory after inspecting the prior journal.
- Raw dataset contents are not re-hashed as a second full scan by the runner; preflight remains responsible for adapter-level counts, pairing and declared integrity checks. The journal alone does not constitute model or scientific acceptance.
