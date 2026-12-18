# Wameed — Software Requirements Specification (SRS)

**Version:** 0.1 · **Date:** 2026-12-04 · **Status:** Complete — pending G0 sign-off
FR-001..FR-020 adopt the master reference §6 verbatim-in-meaning; this SRS adds rationale, verification, dependencies, and phase. Verification methods: **T**=unit/integration test, **D**=demonstration, **I**=inspection/review, **A**=analysis/measurement.

## 1. Functional Requirements (FR)

| ID | Requirement | Pri | Verify | Phase | Deps |
| --- | --- | --- | --- | --- | --- |
| FR-001 | Import PNG/JPEG/TIFF; accept valid, reject unsupported with clear error | Must | T | R1 | — |
| FR-002 | Camera input via CameraAdapter; documented hardware-in-the-loop tests | Must (field) | T+D | R2/P11 | DEP-006 |
| FR-003 | Capture metadata recorded: session_id, timestamp, camera profile, file source | Must | T | R1 | FR-001 |
| FR-004 | Quality gate: blur/saturation/underexposure/ambient-light checks → PASS/WARN/RETAKE/UNSUPPORTED_INPUT | Must | T | R1/P4 | FR-001 |
| FR-005 | Cell-level images feed models without module slicing when source is cell-level | Must | T | R1/P5 | — |
| FR-006 | Module-level: contour detect, rectify, extract cell grid | Should | T | R1/P4 | FR-004 |
| FR-007 | Defect classification output: class, confidence, model version | Must | T | R1/P5 | FR-005 |
| FR-008 | Detection: boxes + class + coordinates mappable to original image | Should | T | R2/P6 | FR-005 |
| FR-009 | Semantic segmentation: displayable, evaluable masks | Must | T | R1/P7 | FR-005 |
| FR-010 | Anomaly detection as separate path; anomaly score ≠ class probability | Could | T | P7+ | FR-005 |
| FR-011 | Geometric metrics (area/length/location/ratios) with defined units | Must | T+A | R1/P8 | FR-009 |
| FR-012 | Electrical connectivity report from graph analysis, re-testable | Should | T | R3/P9 | FR-009, FR-011 |
| FR-013 | Power-loss estimate shown **only** with calibration metadata; else NOT_ESTIMABLE | Cond. Must | T+I | R3/P10 | FR-012, DEP-005 |
| FR-014 | WebSocket progress events for processing state | Must | T | R1/P11 | — |
| FR-015 | Persistence: images + results survive restart | Must | T | R1/P11 | FR-003 |
| FR-016 | Diagnostic report: source, limits, model/data versions | Must | I | R1/P13 | FR-011 |
| FR-017 | Inspection comparison conditional on comparable capture conditions | Could | T | R3+ | FR-003 |
| FR-018 | Export JSON/CSV/PDF with documented schema version | Should | T | R1/P13 | FR-016 |
| FR-019 | User/role management with tested permissions | Should | T | R4+ | — |
| FR-020 | Audit trail for every capture, model run, report | Must | T | R1/P11 | FR-015 |

## 2. Non-Functional Requirements (NFR)

| ID | Requirement | Pri | Verify | Phase |
| --- | --- | --- | --- | --- |
| NFR-001 | Reliability: camera/model failure never corrupts a previous capture | Must | T (HIL) | P11 |
| NFR-002 | Traceability: every result links to original image, dataset/model version, config, run time | Must | T+I | All |
| NFR-003 | Performance reported as P50/P95 (never single averages); preview FPS separate from diagnostic capture | Must | A | P12 |
| NFR-004 | Data integrity: checksums, atomic writes, backup discipline | Must | T | P11 |
| NFR-005 | Security: authn/authz, no secrets in code, least privilege | Must | I+T | P13+ |
| NFR-006 | Maintainability: Acquisition/CV/Electrical/API/UI as separated modules | Must | I | All |
| NFR-007 | Reproducibility: pinned deps, seeds, dataset manifests, model hashes | Must | T | All |
| NFR-008 | Explainability: visual evidence + metrics + uncertainty, not bare labels | Must | I | P7+ |
| NFR-009 | Usability for non-ML inspectors | Should | D | P13 |
| NFR-010 | Offline edge capability with later synchronization | Should | D | R4 |

## 3. Hardware Requirements (HW) — detail in `docs/hardware/`

| ID | Requirement | Pri | Verify | Phase |
| --- | --- | --- | --- | --- |
| HW-001 | Sensor spectral response covers Si EL band ≈950–1350 nm; datasheet evidence, not marketing | Must | I | P2 |
| HW-002 | QE documented near ≈1150 nm emission peak | Must | I | P2 |
| HW-003 | Raw output; ≥8-bit mandatory, ≥12-bit preferred; fixed pixel format | Must | I+D | P2 |
| HW-004 | Exposure & gain control + trigger support (snapshot/trigger mode) | Must | D | P2/P11 |
| HW-005 | SDK with stable driver; pinned versions; Linux support evaluated | Must | I+D | P2/P11 |
| HW-006 | Interface USB3 Vision / GigE Vision / vendor — per actual product | Must | I | P2 |
| HW-007 | Lens: FOV for cell/module target, low distortion, locked focus/aperture; distortion measured with calibration pattern | Must | D | P2/P4 |
| HW-008 | Rigid mount/tripod with repeatable position/angle | Must | D | P2 |
| HW-009 | Dark environment: enclosure or controlled night protocol | Must | D | P2 |
| HW-010 | DC excitation supply: current limit, OV/OC protection, interlock, V/I logging | Must | I+D | P2/P11 |
| HW-011 | Calibrated measurement instruments with known accuracy | Must | I | P2/P10 |
| HW-012 | Compute: CPU/GPU/VRAM/thermal headroom sized to measured data rate | Must | A | P2/P12 |
| HW-013 | Environmental logging (temperature; irradiance where needed) | Should | I | P2/P15 |
| HW-014 | Safety equipment: LOTO kit, rated meter, PPE, emergency procedures | Must | I | P2/P15 |
| HW-015 | Camera evaluation test on real samples before purchase (healthy cell, micro-crack, exposure sweep, SNR, transfer time, repeatability) | Must | D | P2 (GATE) |

## 4. AI/ML Requirements (ML)

| ID | Requirement | Pri | Verify | Phase |
| --- | --- | --- | --- | --- |
| ML-001 | Classical baseline (HOG+SVM) precedes CNN baseline | Must | T | P5 |
| ML-002 | Metrics: Macro-F1, Balanced Accuracy, PR-AUC, per-class recall, confusion matrix; accuracy never alone | Must | T | P5–P7 |
| ML-003 | Detection: mAP50, mAP50-95, per-class AP + recall; small-object recall analysis | Must | T | P6 |
| ML-004 | Segmentation: per-class Dice/IoU + boundary/thin-structure metrics | Must | T | P7 |
| ML-005 | Anomaly score kept separate from defect class probability | Must | I+T | P7+ |
| ML-006 | Confidence calibration measured (ECE/Brier); thresholds from validation only; UNCERTAIN for low-confidence/OOD | Must | T | P5+ |
| ML-007 | Group-aware splits; no related images across partitions; hash-leak check | Must | T | P3/P5 (implemented) |
| ML-008 | Model Card mandatory per model (data, licenses, limits, calibration, latency, intended use) | Must | I | P5+ |
| ML-009 | Experiment record (Appendix C template): commit, manifests, seeds, config hashes, metrics | Must | I | P5+ |
| ML-010 | No watts without calibration metadata (mirrors FR-013) | Must | T+I | P10 |

## 5. Data Requirements (DATA)

| ID | Requirement | Pri | Verify | Phase |
| --- | --- | --- | --- | --- |
| DATA-001 | Registry entry with provenance before any training use | Must | T+I | P1/P3 (implemented) |
| DATA-002 | License register; no commercial use of NC-licensed data; no redistribution | Must | I | All |
| DATA-003 | Exact + near-duplicate detection before splitting | Must | T | P1/P3 (implemented) |
| DATA-004 | Group-aware splits with immutable manifests | Must | T | P3 (implemented) |
| DATA-005 | Native labels preserved unchanged | Must | T | P3 (implemented) |
| DATA-006 | Canonical mapping versioned with rationale; observed vs inferred discipline | Must | T | P3 (implemented) |
| DATA-007 | Datasets outside git unless license permits | Must | I | All (.gitignore) |
| DATA-008 | Audit tooling reproducible from repo | Must | T | P3 (implemented) |

## 6. Safety Requirements (SAF) — detail in `docs/hardware/safety_assessment.md`

| ID | Requirement | Pri | Verify |
| --- | --- | --- | --- |
| SAF-001 | Only qualified persons isolate strings / connect excitation; LOTO applied | Must | I (procedure review) |
| SAF-002 | Software never issues connect/disconnect or changes excitation settings without interlock + qualified approval | Must | I+T |
| SAF-003 | No solo night field work; documented safety checklist per session | Must | I |
| SAF-004 | Polarity/voltage/current verification before energization; rated cables/connectors | Must | I |
| SAF-005 | Safety equipment present: interlocks, rated meter, PPE, emergency plan | Must | I |
| SAF-006 | IEC TS 60904-13 compliance claims only after documented standards review | Must | I |

## 7. Traceability
See `requirements_traceability_matrix.md` for requirement → phase → artifact mapping. Phase 0–3 implemented subset: DATA-001..008, ML-007, FR-003 (mock capture metadata), HW abstraction (HW-004/005 interface), FR-020 foundations (audit logs to be wired in P11).


---

## Phase 5 classification addendum

The Phase 5 classification task uses ELPV's native cell-level `defect_probability` as an **ordered severity proxy** with four levels (0, 1/3, 2/3, 1). These levels are not physical defect classes and must not be mapped to crack, finger, busbar, corrosion, or electrical-connectivity ontology labels. Equivalent decimal serializations of the middle levels are accepted within the documented tolerance while native values are preserved.

| ID | Requirement | Pri | Verify | Phase |
|---|---|---|---|---|
| ML-011 | ELPV classification must preserve four ordered severity levels and distinguish severity-proxy prediction from physical defect-type recognition | Must | T+I | P5 |
| ML-012 | Compare HOG+SVM with exactly one representative CNN baseline; disclose class balancing and validation-only model selection | Must | T | P5 |
| ML-013 | Training must enforce pinned split identity, group exclusivity, full sample coverage and exact-image hash leakage checks | Must | T | P5 |
| ML-014 | Fit probability temperature and `UNCERTAIN` threshold on validation only; never use test for selection or calibration | Must | T | P5 |
| ML-015 | Report per-level metrics, ordinal error, calibration (ECE/Brier), mono/poly subgroup results, failure examples and latency | Must | T+A | P5 |
| ML-016 | Each trained model must emit a Model Card and reproducible experiment record including data/split/config/code/environment/checkpoint provenance | Must | I+T | P5 |
| ML-017 | Trained artifacts and licensed-derived predictions stay outside Git; respect ELPV CC BY-NC-SA 4.0 restrictions | Must | I | P5 |

**Verification status:** implementation and synthetic smoke tests are delivered in `phase5-classification-baseline`. ML-011..ML-017 must not be reported as scientifically accepted until authorized real ELPV execution and held-out review pass the Phase 5 acceptance report.
