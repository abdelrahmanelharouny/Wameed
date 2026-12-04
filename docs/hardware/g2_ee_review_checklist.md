# G2 Electrical-Engineering Review Package (checklist)

**Purpose:** make Gate G2 reviewable by a qualified electrical engineer in one sitting. **Nothing here authorizes energized work; G2 approval is a human, external step (DEP-005).**
**Reference:** master §7.4, §22; safety assessment; acquisition protocol draft.

## 1. Documents for review (in reading order)

| # | Document | What the EE must confirm |
| --- | --- | --- |
| 1 | `docs/hardware/safety_assessment.md` | Hazard list complete; controls adequate; decision boundaries correct; no software-authorized energization paths |
| 2 | `docs/hardware/hardware_requirements.md` | Component list realistic for Lab Demonstrator; excitation supply spec (current limit, OV/OC, interlock, logging) matches the target module class |
| 3 | `docs/hardware/acquisition_protocol.md` | Session checklist covers LOTO, polarity, backfeed, PPE, no-solo-night-work; naming/metadata consistent |
| 4 | `docs/hardware/camera_comparison.md` | Spectral claims (950–1350 nm; QE ≈1150 nm) accepted as acceptance criteria; shortlist logic sane |
| 5 | `docs/hardware/imaging_requirements.md` | Timing model and quality-gate metric set appropriate |
| 6 | `configs/` + `src/wameed/hardware/camera.py` | Safety boundary verified: **no electrical control surface exists in code** (inspection item) |

## 2. Explicit review questions (answer Y/N + comment)

1. Is any energized-work step missing from the hazard table?
2. Are the LOTO / absence-of-voltage / backfeed checks sufficient for the intended lab demonstrator?
3. Is the "excitation profile is module-specific and EE-approved (OD-06)" rule workable as written?
4. Does the mock-first camera strategy create any safety risk you would flag?
5. Are there country/site-specific electrical rules that override any document here?
6. Is the emergency-shutdown drill requirement (before first energized session) correctly placed?

## 3. Outputs of the review

- Verdict per question + overall G2 status: **APPROVED / APPROVED-WITH-CONDITIONS / REJECTED**.
- Conditions become new rows in the risk/dependency registers (`docs/project/05_governance.md`) and, if needed, decision-log entries (`docs/decisions/decision_log.md`).
- The excitation protocol (OD-06) is finalized **by the EE**, not by this project, for the concrete module to be used.

## 4. Sign-off record (to be completed by the reviewer)

| Field | Value |
| --- | --- |
| Reviewer name & qualification | TBD |
| Review date | TBD |
| Documents version reviewed | TBD (git commit SHA) |
| Verdict | TBD |
| Conditions / follow-ups | TBD |

**Status: awaiting external review (DEP-005). Wameed software proceeds mock-first and makes no electrical claims meanwhile.**
