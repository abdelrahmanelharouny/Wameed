# Imaging Requirements Specification

**Version:** 0.1 · **Date:** 2026-12-04 · Reference: master §7.2–7.3, §8. Facts tagged: FACT (physics, sourced) / DESIGN (our choice) / TBD.

## 1. Spectral requirements
- **FACT:** c-Si EL emission lies mainly in the NIR; the master reference cites ≈950–1350 nm with a peak near ≈1150 nm [R15]. IEC TS 60904-13:2018 covers EL imaging of PV modules with forward-bias excitation [R10].
- **DESIGN (HW-001/002):** candidate cameras must present *datasheet* spectral response + QE at ≈1150 nm; "NIR-capable" marketing claims are not acceptance evidence.

## 2. Sensor & camera requirements
| Property | Requirement | Tag |
| --- | --- | --- |
| Spectral response | Covers ≈950–1350 nm band with usable QE near 1150 nm | DESIGN (HW-001) |
| Sensor technology | Silicon CMOS/CCD (NIR-enhanced) or InGaAs — decision by signal quality + budget (OD-01) | TBD |
| Resolution | Sufficient to resolve fingers and thin cracks at target FOV; exact px/mm TBD after first target decision (OD-03) | TBD |
| Read noise / dark current | Low read noise preferred; cooled sensors considered for long exposures | DESIGN |
| Bit depth | ≥8-bit mandatory; ≥12-bit preferred; raw output retained | DESIGN (HW-003) |
| Exposure control | Manual exposure range adequate for EL signal; fixed settings for comparability | DESIGN (HW-004) |
| Trigger | Snapshot/trigger mode support | DESIGN (HW-004) |
| Interface/SDK | USB3 Vision / GigE Vision / vendor SDK with pinned driver versions; Linux support evaluated | DESIGN (HW-005/006) |

## 3. Optics & geometry
- Camera normal to module plane where possible; fixed working distance recorded in Camera Profile (master §7.3).
- Lens distortion measured with a calibration pattern; geometric calibration performed when required — **never** re-run homography on pre-corrected cell-level dataset images (master §12.3).
- Original frames preserved before any denoising/contrast manipulation (immutable raw rule).

## 4. Timing model (master §4; separates capture from processing)
| Symbol | Meaning |
| --- | --- |
| T_capture | exposure start → image available (camera-dependent; EL needs adequate exposure — NOT a 30 FPS guarantee) |
| T_ingest | arrival into Wameed |
| T_pre | validation/rectification/cell extraction |
| T_model | inference |
| T_electrical | connectivity + power analysis |
| T_total_after_capture | capture complete → result visible |
| FPS_preview | preview rate — explicitly NOT the diagnostic capture rate |

Initial planning targets (master §4.4): preview 10–15 FPS **only if** hardware supports it (not a success condition); full-module post-capture analysis < 2–3 s on defined hardware — **to be re-baselined after first real benchmark** [R12 figures are reference-only, not transferable].

## 5. Quality gate metrics (implemented design, Phase 4)
Saturation ratio; underexposure ratio; sharpness/blur score; SNR proxy; ambient-light contamination; module boundary visibility; cell-grid detectability; missing/duplicated cell count. Thresholds are **calibrated from a reference set**, never arbitrary (master §8.3). Outputs: `PASS | WARN | RETAKE | UNSUPPORTED_INPUT`.
