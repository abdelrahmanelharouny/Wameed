# Master Reference → Phase 0–3 Traceability Map

Maps the authoritative master reference (`Wameed_Master_Project_Reference_v1.0.md`, Arabic, v1.0) to the executed Phase 0–3 work, per kickoff Step 1. Contradictions found: **none blocking**; two clarifications recorded (M1, M2).

| Master section | Content | Phase 0–3 artifact |
| --- | --- | --- |
| §0.2–0.5 | Priority order; FACT/DESIGN/ASSUMPTION/TBD/GATE | Charter §0 note; governance gates; decision log |
| §1 | Exec summary, success definition | Charter §2–§3, §10 |
| §2 | Charter: vision, problem, objectives, non-goals, scope | `01_project_charter.md`, `02_scope_definition.md` |
| §3 | EL physics; defect types; crack ≠ loss | Charter §4–§5; ontology layers B/C |
| §4 | Real-time definition, modes, queues, timing metrics | `02_scope_definition.md` R2; `imaging_requirements.md` timing table; camera abstraction |
| §5 | Roles & use cases | `03_stakeholders_roles.md` |
| §6 | FR-001..020, NFR | `docs/requirements/SRS.md` (adopted + expanded) |
| §7 | Hardware components, sensor checks, excitation safety | `docs/hardware/hardware_requirements.md`, `imaging_requirements.md`, `safety_assessment.md` |
| §8 | Acquisition protocol, quality metrics, naming, metadata | `docs/hardware/acquisition_protocol.md` |
| §9 | Architecture layers, folder structure | `docs/architecture/data_platform_architecture.md`; repo layout follows master §9.6 |
| §10 | Dataset registry, intake checklist, dedup, splits | `docs/datasets/*`; `wameed.data.audit`; `wameed.data.splits` |
| §11 | Canonical ontology, observed vs inferred | `configs/ontology/wameed_ontology_v1.yaml`; `docs/annotation/ontology_v1.md` |
| §12 | CV pipeline stages | SRS ML requirements; roadmap P4–P7 |
| §13 | Training discipline | SRS ML-001..010 (for P5+) |
| §14 | Geometry metrics | SRS FR-011; roadmap P8 |
| §15 | Electrical connectivity & power-loss | SRS FR-012/013; roadmap P9–P10; research questions RQ3/RQ4 |
| §16 | Runtime & optimization | Roadmap P11–P12; scope R2 |
| §17–19 | Dashboard, API, DB | Roadmap P13; SRS FR-014..019 (design docs deferred to their phases, not Phase 0–3 scope) |
| §20 | MLOps | SRS NFR-007; decision D-006 |
| §21 | Testing strategy | `tests/` suite; SRS verification methods |
| §22 | Safety & standards | `docs/hardware/safety_assessment.md`; SAF-001..006 |
| §23–24 | Security, deployment | SRS NFR-005; roadmap P16 |
| §25–26 | Phases 0–16, sprints | `05_governance.md` §1–2 |
| §27–28 | Risks, open decisions | `05_governance.md` §4, §8 |
| §29 | Acceptance criteria | `reports/phase0-3_execution_report.md` |
| §30–32 | Releases, glossary, appendices | Charter §9; report templates adopted in registry/cards |
| §33 | References R00–R17 | Registry verification evidence; cards |

**Clarifications:**
- **M1:** kickoff says "17-phase roadmap"; master has P0–P16 = 17 phases — consistent.
- **M2:** master §10.2 lists UCF counts as source-reported; a 2026 study reports a subset (11,851/17,064). Registry records counts as "reported, not locally verified" — resolved via G1 (count at download).
