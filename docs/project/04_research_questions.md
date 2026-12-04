# Wameed — Research Questions, Hypotheses & Required Evidence

**Version:** 0.1 · **Date:** 2026-12-04 · Acceptance thresholds are set *after* baselines exist (master §21.6); hypotheses below state direction and evidence, not invented numbers.

## RQ1 — Detection accuracy across PV defect types
**Q:** How accurately can EL image analysis detect the supported defect types?
**H1a:** Cell-level severity (ELPV) is learnable with Macro-F1 and balanced accuracy clearly above the majority-class baseline on leakage-controlled splits.
**H1b:** Multi-class segmentation (UCF/Benchmark) reaches usable per-class Dice for the *frequent* classes; rare classes are reported separately and never hidden behind aggregate metrics.
**Evidence required:** group/holdout splits; per-class metrics + confusion matrices; external test where data allows; failure-case review. *Phases 5–7.*

## RQ2 — From pixels to engineering quantities
**Q:** How can pixel-level segmentation translate into meaningful geometric measurements?
**H2:** Crack length (skeleton-based) and inactive-candidate area ratios are reproducible (variance across re-runs ≈ 0) and correlate with manual measurements on a reference subset.
**Evidence required:** geometry-vs-manual agreement study; pixel-to-mm calibration only where a documented physical scale exists (no mm claims without it). *Phase 8.*

## RQ3 — Visual defects → electrical connectivity
**Q:** How can visual defects be related to electrical connectivity?
**H3:** A topology graph built from structural masks (busbars/fingers/interconnects) + defect masks identifies disconnected/weakly-connected regions consistent with expert review on a reference set.
**Evidence required:** synthetic-circuit unit tests; known-pattern validation; explicit separation of `observed` vs `inferred` states (ontology Layer C discipline). *Phase 9.*

## RQ4 — Conditions for power-loss estimation
**Q:** Under what conditions can power-loss be estimated from images + measurements?
**H4:** On SUPSI-like data (same specimen, known measurement protocol), calibrated regression from image/geometry features predicts relative output-power degradation within a measurable error band **for that domain only**; outside the calibration domain the system reports `OUT_OF_DOMAIN`/`NOT_ESTIMABLE`.
**Evidence required:** measured V·I·P under stated conditions; per-specimen baselines; specimen-level train/test split (2-cell data = proof-of-concept only); uncertainty intervals on every estimate. *Phase 10.*

## RQ5 — Capture-triggered real-time feasibility
**Q:** Can diagnosis run capture-triggered with measurable latency?
**H5:** End-to-end post-capture latency (T_ingest→result) is measurable and meets a *target to be set after the first hardware benchmark*; preview FPS is reported separately and never conflated with diagnostic capture rate.
**Evidence required:** P50/P95 latency on target hardware; queue/backpressure tests; zero silent diagnostic-frame loss. *Phases 11–12.*

## RQ6 — Generalization across datasets, cameras, technologies
**Q:** How well does the system generalize across datasets, cameras, PV technologies?
**H6:** Models trained on one source family degrade measurably on external families (quantified as the domain gap); quality-gate + OOD detection flags most out-of-distribution inputs instead of producing confident wrong outputs.
**Evidence required:** cross-source evaluation matrix; camera/condition metadata in every training record; external test set from a different source. *Phases 5–7, 14.*

## Aborted/negative-result handling
If H4 cannot be supported (insufficient independent specimens), the power feature ships as *relative visual impact score* + `NOT_ESTIMABLE` power state — an explicit, honest outcome (master Phase 10 gate).
