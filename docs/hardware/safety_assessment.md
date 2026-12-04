# Safety Assessment — Preliminary (Phase 2 desk study)

**Status:** draft for review by a qualified electrical engineer — **GATE G2 requires their approval. Nothing in this document authorizes energized work.**
References: master §7.4, §22; IEC TS 60904-13:2018 [R10]; PVPA field guide [R11].

## 1. Hazard identification

| Hazard | Scenario | Severity |
| --- | --- | --- |
| Electric shock / arc | Connecting excitation supply to a module/string; contact with energized conductors; night field work | Catastrophic |
| Backfeed from PV array | String illuminated while connected; inverter/source active during connection | High |
| Overcurrent/overvoltage | Wrong supply settings for the specific module | High |
| Equipment damage | Wrong polarity; un-rated cables/connectors | Medium |
| Data risk (non-safety) | Changing settings between comparable captures | Quality only |

## 2. Controls (mandatory)
1. **Qualified persons only** isolate strings, wire, and energize (SAF-001). Software/UI never performs or authorizes these actions (SAF-002).
2. **LOTO** on relevant sources; verify absence of voltage with a rated meter before touching conductors; check no active PV backfeed before starting (SAF-004).
3. Excitation supply must provide **current limit + OV/OC protection + hardware interlock**; polarity double-checked; cables/connectors rated for actual V/I (HW-010).
4. Power off before touching any connector; interlock prevents connect/disconnect under load.
5. Session safety checklist recorded with named approver (Appendix A of master reference) — checklist lives **outside** Wameed; Wameed only records its completion (SAF-003).
6. No solo night field work; emergency procedures and PPE at the site.
7. Electrical supply testing (when it eventually happens) starts in a controlled low-risk lab with a qualified supervisor; **no software test may bypass a physical interlock**.

## 3. Standards positioning
- IEC TS 60904-13:2018 is the technical reference for EL imaging procedure; obtaining the official version and a documented requirements review precedes any compliance language. **No "compliant" claims until a documented audit exists** (SAF-006).
- Site/country electrical safety rules and manufacturers' instructions (module, connectors, supply, camera) take precedence over this document wherever stricter.

## 4. Decision boundaries
- Wameed outputs are **recommendations for engineering review**, never verdicts of safe/unsafe.
- Un-calibrated power estimates are displayed as such (`NOT_ESTIMABLE`), never as measured power.
- OOD images are escalated to human review; costly-maintenance decisions require a qualified engineer.

## 5. Open safety items (blocking hardware phases)
- EE review of this assessment + excitation protocol (DEP-005 / OD-06) — **GATE G2**.
- Emergency shutdown drill documented before first energized lab session.
- Interlock specification for any custom enclosure (industrial phase only).
