# Wameed — Stakeholders & Responsibility Map

**Rule:** roles are role-based until real owners are named (kickoff §4.4). The table below must be updated, not guessed.

## 1. Roles (RACI-style)

| Role | Responsibilities | Owner | Phase involvement |
| --- | --- | --- | --- |
| Project Manager | Scope, schedule, risk/decision logs, phase gates | **TBD** | All |
| Computer Vision Engineer | Preprocessing, cell extraction, quality gates | **TBD** | P4+ |
| Deep Learning Engineer | Classification/detection/segmentation baselines, calibration, model cards | **TBD** | P5–P8 |
| Data Engineer | Dataset audit, loaders, manifests, splits, dedup | Interim: repository bootstrap (this Phase 0–3 execution) | P1, P3 |
| Electrical Engineer (qualified) | Excitation protocol approval, safety review, measurement validation | **TBD — GATE dependency** | P2, P9–P10, P15 |
| Hardware/Imaging Engineer | Camera selection, lens/mount, dark environment, acquisition tests | **TBD** | P2, P11–P12 |
| Backend Developer | API, queues, persistence, WebSocket | **TBD** | P11, P13 |
| Frontend Developer | Dashboard, viewers, reports UI | **TBD** | P13 |
| QA Engineer | Test strategy, HIL tests, regression, acceptance evidence | **TBD** | All |
| Research Reviewer | Reproducibility, metrics review, claims-vs-evidence audit | **TBD** | P14–P16 |

## 2. External stakeholders

| Stakeholder | Interest | Notes |
| --- | --- | --- |
| Dataset publishers (ZAE Bayern, UCF PV lab, CSIR/Pratt, Hebei UT & Beihang, SUPSI/Polenghi et al., NREL DuraMat, CWRU SDLE) | Citation, license compliance | Contact only per license terms; PVEL-AD requires signed request form |
| Site owner (future field pilot) | Safe inspection, minimal downtime | Formal permission required before any pilot |
| Certification context (IEC TS 60904-13) | Standards alignment | Compliance claims only after documented review (SAF-006) |

## 3. Decision authority
- Engineering decisions: recorded in `docs/decisions/decision_log.md` with evidence.
- Safety decisions: **qualified electrical engineer only** — software and AI outputs never substitute (SAF-001/002).
- Scope changes: Project Manager + decision log.

## 4. Communication artifacts
Phase reports in `reports/`, open decisions as GitHub issues, dataset status in `docs/datasets/dataset_registry.yaml` (single source of truth for data state).
