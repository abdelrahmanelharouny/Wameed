# Wameed Dashboard Report JSON Contract (Additive, Phases 4–16)

**Status:** Active additive contract for `web/dashboard-src/` and `src/wameed/application/api.py`  
**Base schema:** `phase4.1.1` (from `wameed.imaging.report.ProcessingReport`)  
**Compatibility rule:** Consumers ignore unknown keys. Existing Phase 4 keys keep their names and semantics. Optional Phase 5–12 sections are omitted or `null` until produced by an actual model/calibration run — **never** populated with placeholder or fabricated metrics.

## 1. Three-State Honesty Model

Every dashboard panel renders one of three explicit states:

1. **Available & Validated** — real backend data exists with provenance and units.
2. **Warning / Uncalibrated / `UNCERTAIN`** — partial, degraded, low-confidence, OOD, or pixel-only output; highlighted in amber with explicit limits.
3. **Not Run / Not Attached / Blocked** — section absent, uncalibrated, or gated; rendered as `NOT_MEASURED`, `NOT_ESTIMABLE`, `BLOCKED`, or `Not run` (never disguised as `0`).

## 2. Core & Active Blocks (Currently Emitted by `InspectionService`)

```json
{
  "report_schema_version": "phase4.1.1",
  "image_id": "opaque-id",
  "status": "complete | partial | failed",
  "completion_state": "human-readable status",
  "needs_review": false,
  "provenance": { "width": 300, "height": 300, "sha256": "..." },
  "quality": { "status": "PASS | WARN | RETAKE | UNSUPPORTED_INPUT", "reasons": [] },
  "stages": [
    {
      "name": "validate | quality | enhance | rectify | grid | structures | features | cell_features",
      "status": "ok | skipped | error",
      "duration_ms": 2.1,
      "params": {},
      "outputs": {},
      "notes": [],
      "error": null,
      "error_code": null,
      "error_severity": null
    }
  ],
  "warnings": [],
  "cells": [],
  "structures": {},
  "features": {},
  "rectification": {},
  "error_summary": [],
  "partial_results": { "invalidated_outputs": [], "degraded_notes": [] },
  "total_duration_ms": 12.3,
  "started_utc": "2026-12-21T00:00:00+00:00"
}
```

## 3. Optional Future Blocks (Phases 5–12)

When ML, calibration, and electrical workflows are wired into `InspectionService`, they attach additive top-level keys:

| Key | Phase | Scientific / UI Rule |
|---|---|---|
| `classification` | P5 | 4-level ELPV severity proxy (`0`, `1/3`, `2/3`, `1`), `confidence`, `uncertain: boolean`, `model_version`, `checkpoint_sha256`, `calibration: { temperature, ece, brier }`. Never labeled as physical defect type (`ML-011`). |
| `detection` | P6 | `{ model_version, checkpoint_sha256, boxes: [{ x1, y1, x2, y2, class_name, score }] }` in image pixel coordinates for `<canvas>` overlay. |
| `segmentation` | P7 | `{ model_version, checkpoint_sha256, threshold, coverage_ratio, artifact_id?, summary? }`. Mask bytes remain authenticated artifacts linked by `artifact_id`. |
| `geometry` | P8 | `{ calibrated: boolean, units: "mm" | "px", scale_mm_per_px?, check_point_error_mm?, metrics: [{ name, value, unit }] }`. Shows amber `UNCALIBRATED` warning if `calibrated !== true`. |
| `electrical_diagnostics` | P9–P10 | `{ electrical_state: "NOT_MEASURED" | "EVIDENCE_ATTACHED_UNVALIDATED" | "MEASURED", topology_summary?, interruptions?, power_loss: { status: "NOT_ESTIMABLE" | "ESTIMATED", estimated_loss_pct?, estimated_watts?, uncertainty?, calibration_metadata? } }`. **Hard rule (`FR-013`, `ML-010`):** never display watts without `calibration_metadata`. |
| `inference_meta` | P12 | `{ backend, device, model_id, checkpoint_sha256, p50_ms, p95_ms, p99_ms }`. Report P50/P95 instead of single averages (`NFR-003`). |

## 4. Supporting Application Endpoints

- `GET /api/v1/me` (`viewer+`): returns `{ actor, role, permissions }` for RBAC-aware UI controls.
- `GET /api/v1/system/gates` (`viewer+`): returns the 17-phase architecture matrix (`Phase 0..16`), runtime inference probe, and live evaluations of `field_pilot_gate.template.json` (P15) and `release_gate.template.json` (P16). All local filesystem paths are redacted.
- `GET /api/v1/configs` (`viewer+`): allowlisted imaging pipeline IDs for dynamic intake selection.
- `GET /api/v1/inspections/{id}/events` (`viewer+`): hash-chained inspection audit timeline.
- `POST /api/v1/inspections/{id}/artifacts` (`operator+`): attach `overlay`, `mask`, `electrical_evidence` (JSON), or `attachment`.
- `GET /api/v1/audit/verify` (`admin`): verify SQLite audit hash chain.
