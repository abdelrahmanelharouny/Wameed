# Wameed — Project Charter

**Version:** 0.1 (Phase 0 deliverable) · **Date:** 2026-12-04 · **Status:** Complete — pending team sign-off (Gate G0)
**Authoritative source:** `Wameed_Master_Project_Reference_v1.0.md` (Arabic, v1.0, 2026-12-03). This charter summarizes and operationalizes it; on any conflict, the master reference wins (priority rule 0.2).

## 1. Identity

| Field | Value |
| --- | --- |
| Arabic name | وميض |
| English name | Wameed |
| Technical name | Automated Real-Time Electroluminescence Solar Cell Diagnostics & Physics-Informed Power-Loss Estimation |
| Slogan | See the invisible. Understand the electrical impact. |
| Repository | github.com/abdelrahmanelharouny/Wameed (created by owner; private until publication decision) |

## 2. Vision

A diagnostic platform that helps PV inspection and maintenance teams **see internal cell defects invisible to RGB imaging** (via Electroluminescence) and **understand their potential electrical impact** through an interpretable, measured-where-possible chain:
**EL Acquisition → Image Quality → Cell/Defect Understanding → Electrical Connectivity → Measured/Physics-Informed Power Impact → Diagnostic Decision.**

## 3. Mission

Turn each EL image from a specialized inspection photo into a **traceable, quantified diagnostic record**: quality-checked, defect-localized at pixel level, geometrically measured, electrically analyzed under a stated model, and reportable — supporting early defect detection, condition comparison across sessions, and follow-up electrical inspection.

## 4. Problem Statement

PV cells can contain micro-cracks, finger interruptions, broken interconnects, and electrically isolated dark regions that do not appear in ordinary visual images. Manual EL interpretation is slow and inspector-dependent; a "defective/healthy" label does not quantify interrupted area or lost power. EL imaging places the cell in forward bias and captures the resulting NIR emission (~950–1350 nm, peak ≈ 1150 nm); emission-intensity differences are *indicators* of internal defects — but pixel darkness is **not** a direct current or power measurement (it depends on excitation current, exposure, gain, optics, temperature, ambient light, cell technology).

## 5. Scientific Motivation and the Central Constraint

The decisive engineering question is the link between *what the camera sees* and *what the module loses*:

- Crack **presence** ≠ crack **impact**. A crack may not isolate any significant area.
- Wameed therefore separates: Crack Presence → Crack Geometry → Inactive Area (criterion-based) → Electrical Connectivity → Power Impact (measured/calibrated).
- **Hard rule (FR-013 / ML-010 / SAF-002):** a power value in watts is displayed only with calibration metadata and valid electrical measurements; otherwise the system shows visual indicators and marks power as `NOT_ESTIMABLE`. Dark-pixel ratio is never presented as power loss.

## 6. Objectives (from master §2.4)

| ID | Objective |
| --- | --- |
| O1 | Reliable, provenance-tracked data pipeline |
| O2 | Comparable baselines for defect detection |
| O3 | Segmentation that identifies *electrically relevant* regions, not just boxes |
| O4 | Interpretable electrical connectivity analysis |
| O5 | Initial power-loss model with electrical calibration and a stated validity domain |
| O6 | Real-time / capture-triggered acquisition-to-diagnosis workflow |
| O7 | Dashboard, reports, traceable result storage |
| O8 | Validation on unseen data, then on real hardware when available |

## 7. Non-Goals (binding, from master §2.5)

1. No claim of diagnosing all defect types without representative data.
2. Grad-CAM is not segmentation ground truth; bounding boxes are not defect areas.
3. Dark-pixel ratio ≠ power loss. NetworkX alone is not a non-linear I–V solver.
4. Stored-image throughput does not prove hardware acquisition rates.
5. Wameed never replaces I–V curve tracing, thermography, or a qualified engineer when those are required.
6. No field wiring by unqualified persons. Software never authorizes energization.

## 8. Target Users and Environments

**Users:** Inspection Operator; PV/Electrical Engineer; AI/ML Engineer; System Administrator; Research Reviewer (role definitions in `03_stakeholders_roles.md`).
**Environments:** laboratory demonstrator (dark enclosure, bench supply) → portable field pilot (night/covering protocol, approved excitation) → future industrial integration (production line / robotic platform, edge deployment).

## 9. Release Tiers (master §30)

| Release | Scope |
| --- | --- |
| R1 Research MVP | File import; classification; detection/segmentation baselines; quality checks; geometry metrics; diagnostic report |
| R2 Connected Real-Time Lab | Camera adapter; capture-triggered processing; live preview; durable queues; dashboard overlays |
| R3 Electrical Insight | Topology graph; calibration workflow; measured electrical data; experimental/validated power states |
| R4 Portable Field Pilot | Portable kit; offline-capable edge app; field safety workflows; field validation |
| R5 Industrial Readiness | Device matrix; formal security/reliability review; licensing clearance; diverse-module validation; support process |

## 10. Success Definition (master §1.1, condensed)

Within a declared operating scope, Wameed succeeds when it: receives EL captures without unexplained loss; rejects/flags invalid images instead of producing misleading results; detects supported defect classes; produces evaluable segmentation masks; quantifies affected area with stated limits; analyzes connectivity with a published, testable model; shows power only when calibration conditions are met; and provides results reviewable back to the original image, model version, and measurement data.

## 11. Boundaries

- **In scope (MVP):** single-cell and/or full-module EL images from files/camera; detection/segmentation; geometric metrics; UI display; reports.
- **Out of scope until later releases:** field deployment, industrial integration, multi-user production operation, automatic repair recommendations.
- **Gate discipline:** no phase transition without passing its GATE (see `05_governance.md`).
