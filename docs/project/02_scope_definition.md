# Wameed — Scope Definition

**Version:** 0.1 · **Date:** 2026-12-04 · **Rule:** every feature has a priority (Must/Should/Could) and a justification; scope expansion requires a decision-log entry (D-xxx).

## 1. Release-by-release scope

### R1 — Research MVP (current target)
**Included (Must):**
- File import: PNG/JPEG/TIFF; explicit rejection of unsupported inputs with clear errors (FR-001)
- Cell-level classification with confidence + model version (FR-007)
- Semantic segmentation producing displayable, evaluable masks (FR-009)
- Object detection where box annotations are native (FR-008, Should)
- Geometric defect metrics with defined units (FR-011)
- Image quality gate with PASS/WARN/RETAKE/UNSUPPORTED_INPUT (FR-004)
- Persistence: raw images + results + audit trail (FR-015, FR-020)
- Diagnostic report with source/limits/model-data versions (FR-016); JSON/CSV/PDF export (FR-018, Should)
- WebSocket progress events (FR-014)
- Dataset registry, leakage governance, reproducible splits (DATA-001..008)

**Excluded from R1:** live camera acquisition (adapter code exists, camera hardware pending), electrical connectivity UI, calibrated power loss, user/role management UI (FR-019), inspection comparison (FR-017).

### R2 — Connected Real-Time Lab System
- Camera Adapter for the selected camera (FR-002), capture-triggered processing, live preview (latest-frame-wins), durable diagnostic queue (no silent capture loss), dashboard live view.
- Distinct timing metrics: T_capture / T_ingest / T_pre / T_model / T_electrical / T_total_after_capture; preview FPS reported separately from diagnostic capture (FR per master §4.4).

### R3 — Electrical Insight
- Electrical topology graph from masks (FR-012), calibration workflow, measured electrical data ingestion (FR-013 as Conditional Must), power estimate record with uncertainty + validity status (master §15.6), measured-vs-predicted distinction.

### R4 — Portable Field Pilot
- Portable hardware kit per approved procurement; offline edge operation with later sync (NFR-010); field safety workflows (safety checklist outside the system, qualified-personnel rule); site/module inventory; field validation protocol.

### R5 — Industrial Readiness (future)
- Supported camera/device matrix, formal security and reliability reviews, maintenance plan, licensing clearance for all components, validation across module technologies, customer acceptance.

## 2. Priority register (top-level)

| Capability | Priority | Justification |
| --- | --- | --- |
| Quality gate (reject bad images) | Must | Prevents misleading diagnostics; cheapest failure guard |
| Classification baseline (ELPV) | Must | Fastest scientific value; established benchmark |
| Segmentation baseline | Must | Required for area metrics and later electrical analysis |
| Geometry metrics | Must | Bridges vision → engineering quantities |
| Reports + audit trail | Must | Traceability is a core product claim |
| Detection (boxes) | Should | PVEL-AD supports it; adds localization detail |
| Electrical connectivity | Should (R3) | Core differentiator; gated by data availability |
| Power-loss estimate | Conditional Must (R3) | Only with calibration; otherwise NOT_ESTIMABLE |
| Anomaly detection | Could | Independent score path; normal-only data needed |
| Inspection comparison | Could | Conditional on comparable capture conditions |

## 3. Explicit exclusions (never in scope without a new decision)
- Diagnosis of defect types without representative data; real-time claims without measured P50/P95 on target hardware; compliance claims against IEC TS 60904-13 without a documented review process; any model training before Phase 5 gates pass.

## 4. Phase 0–3 boundary (this assignment)
Phases 0–3 deliver planning + data/hardware foundation + data platform. **Model training, real camera procurement, and energized electrical work are out of scope here** (kickoff §9.12; safety assessment).
