# Hardware Requirements Specification

**Version:** 0.1 · **Date:** 2026-12-04 · **Status:** desk study complete; procurement/EE approval pending (GATE G2)
Reference: master §7.1–7.5. No specific voltage/current values are prescribed — excitation parameters are module-specific and require qualified electrical engineer approval (SAF-001/OD-06).

## 1. Component requirements (Lab Demonstrator first)

| # | Component | Essential for Lab Demo? | Requirement highlights |
| --- | --- | --- | --- |
| 1 | EL/NIR camera | Yes | HW-001..006: verified spectral response over Si EL band; QE at ≈1150 nm; low read noise; raw output ≥8-bit (≥12 preferred); exposure/gain control; trigger; stable SDK |
| 2 | Lens | Yes | FOV matched to target (cell/mini-module); low distortion (measured); locked focus/aperture; documented working distance |
| 3 | Mount/Tripod | Yes | Repeatable position/angle; vibration-safe |
| 4 | Dark environment | Yes | Light-tight enclosure for lab; controlled night protocol for field (later) |
| 5 | DC excitation supply | Yes | Current limit; OV/OC protection; hardware interlock; V/I readback+logging; rating per specific module/cell (EE-approved) |
| 6 | Electrical measurement | Yes (P10) | Calibrated instruments, known accuracy; isolation |
| 7 | Computer/Edge device | Yes | CPU/GPU/VRAM/thermal sized after profiling (OD-02) |
| 8 | Environmental sensors | Nice-to-have | Temperature (mandatory for calibration work P10) |
| 9 | Safety equipment | **Always** | LOTO kit, rated meter, PPE, emergency procedures (HW-014, SAF-00x) |

**Optional / later releases:** triggering/PLC integration, enclosure with interlocks for industrial line, multi-camera rigs.

## 2. Deployment options (kickoff §6.4)

| Option | Description | Recommendation |
| --- | --- | --- |
| A — Laboratory Demonstrator | Bench setup: cell/mini-module, NIR camera, dark enclosure, bench supply | **Recommended start** — safest, cheapest path to calibrate the full chain; aligns with master §7.5 Lab Prototype |
| B — Portable Field Inspection | Portable camera + approved field excitation + safety kit | After A proves the chain; requires DEP-005 (EE) and site permission |
| C — Industrial Integration | Production-line/robotic, edge deployment | Future; separate scope decision (OD-13) |

Trade-off rationale: Option A gives measurement-grade control (dark environment, calibrated instruments) required for the scientifically hardest part (power-loss calibration), while hardware risk stays low; Option B adds real-world evidence (RQ6) but multiplies safety and logistics complexity.

## 3. Procurement gates
- **G2 (P2):** documented hardware direction + safety plan approved by qualified EE.
- **HW-015:** camera evaluation test on real samples BEFORE purchase (healthy cell, micro-crack specimen, exposure sweep, SNR, transfer time, repeatability).
- No energized work is authorized by this Phase 0–3 assignment.
