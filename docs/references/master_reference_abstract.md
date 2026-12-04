# Master Reference Abstract & Traceability Index

**Authoritative document:** `Wameed_Master_Project_Reference_v1.0.md` (Arabic, v1.0, 2026-12-03, 34 sections, ~2,085 lines). Maintained by the project team outside git at Phase 0–3 (see decision log D-001/README); this index makes its structure navigable from the repo. On any conflict, the master reference wins (priority rule §0.2).

## Section map

| § | Content | Repo mirror |
| --- | --- | --- |
| 0 | Document control; FACT/DESIGN/ASSUMPTION/TBD/GATE taxonomy; update rules | governance + decision log discipline |
| 1 | Executive summary; 5 subsystems; success definition | charter §2, §10 |
| 2 | Charter: vision/mission/problem/objectives/non-goals/scope | `01_project_charter.md`, `02_scope_definition.md` |
| 3 | EL physics; defect taxonomy; crack ≠ power loss | charter §4–5; ontology layers B/C |
| 4 | Real-Time definition; 4 operating modes; queue model; timing metrics | scope R2; imaging requirements §4 |
| 5 | Stakeholder roles; 12 use cases; image-rejection scenario | `03_stakeholders_roles.md` |
| 6 | FR-001..020 + NFRs | `requirements/SRS.md` |
| 7 | Hardware components; sensor verification checklist; excitation safety; IEC ref | `hardware/*` |
| 8 | Acquisition protocol; quality metrics; naming; metadata | `hardware/acquisition_protocol.md` |
| 9 | Architecture layers; components; data flow; folder structure | repo layout + `architecture/data_platform_architecture.md` |
| 10 | Dataset strategy: registry, 10 sources, intake checklist, dedup, splits, annotation governance | `datasets/*` + audit/splits code |
| 11 | Canonical defect ontology (layers A/B/C); observed vs inferred | `configs/ontology/` + `annotation/ontology_v1.md` |
| 12 | CV pipeline stages 0–7 + execution order; anti-overengineering rule | SRS ML section; roadmap P4–P7 |
| 13 | Training discipline: reproducibility, augmentation, losses, calibration, model cards | SRS ML-006..009 |
| 14 | Geometry & defect quantification; ROI; pixel-to-mm rule | SRS FR-011; guidelines §2 |
| 15 | Electrical connectivity & power-loss: 3 layers, output levels 1–3, equations, graph design, uncertainty, validation plan | SRS FR-012/013; research questions RQ3/RQ4 |
| 16 | Real-time runtime; event states; optimization sequence; benchmark reporting | roadmap P11–P12 |
| 17 | Dashboard screens 1–13; display rules (Estimated ≠ Measured) | scope R3/R4 |
| 18 | REST API + WebSocket schema + 15 error codes | roadmap P13 |
| 19 | DB entities; storage rules; file paths; retention | roadmap P11/P13 |
| 20 | MLOps: DVC/MLflow/model registry; promotion workflow | NFR-007 |
| 21 | Testing strategy: unit/integration/HIL/model/regression; acceptance metrics | `tests/`; governance §1 gates |
| 22 | Safety rules & standards; decision boundaries | `hardware/safety_assessment.md` |
| 23–24 | Security & governance; deployment modes; health; recovery | SRS NFR-005; roadmap P16 |
| 25–26 | Phases 0–16 with gates; S01–S16; DoR/DoD | `project/05_governance.md` |
| 27–28 | Risk register; 14 open decisions | governance §4, §8 |
| 29 | Release acceptance (scientific/software/hardware/real-time/power) | execution report §F |
| 30–32 | Product roadmap R1–R5; glossary; operational templates (capture checklist, dataset/model/power records, worked example) | charter §9; registry/card templates |
| 33 | References R00–R17 (web review date 2026-12-03) | dataset cards + camera matrix sources |
| 34 | Executive direction: data truth → vision reliability → electrical truth → real-time → usability → field evidence | governance priority order |

## Key equations (verbatim meaning, master §15.4)
- `P_measured = V_measured × I_measured` (simultaneous measurements)
- `Power_Loss_W = P_reference − P_damaged`; `Power_Loss_pct = 100 × (P_ref − P_dmg) / P_ref` — same specimen, comparable conditions; "Pmax" only if MPP was actually measured/extracted.
