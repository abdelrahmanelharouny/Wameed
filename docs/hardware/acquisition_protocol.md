# Acquisition Protocol (Draft SOP v0.1)

**Status:** draft for review with qualified electrical engineer (DEP-005) — **not** an authorization to energize equipment.
Reference: master §8, Appendix A. Naming/metadata rules implemented in code (`wameed.hardware.FrameMetadata`).

## Phase 1 — Before capture (checklist, every session)
1. Record Site / Module / String IDs; confirm module type & configuration from datasheet/nameplate.
2. Select Camera Profile (camera, lens, distance, angle, focus, aperture, gain, exposure, bit depth) — fixed for comparable sessions.
3. **Excitation Profile approved by qualified EE for THIS module** (OD-06). No generic voltage/current values are allowed.
4. Safety checklist completed and signed by the responsible qualified person: isolation/LOTO state, no active backfeed/PV source, polarity verified, rated cables/connectors, interlock functional, PPE, no solo night work.
5. Environmental conditions recorded (temperature; time; irradiance if needed).
6. Capture a reference/quality frame before the measurement series.

## Phase 2 — During capture
- Camera settings unchanged between compared captures unless the change is logged.
- Exposure start/end times logged; excitation V/I values logged from instrument readback.
- **Raw image saved first, unmodified** (immutable original artifact); any processed version is a separate derived file.
- Every frame gets UUID + SHA-256 checksum; metadata sidecar JSON per master §8.5 (capture/session/site/module/string IDs, camera make/model/serial/firmware, lens, distance/angle, exposure/gain/bit-depth/pixel format, excitation supply ID + V/I + polarity + instrument + calibration date, environment, raw path + checksum + quality status, operator/approver per privacy policy).

## Phase 3 — Automatic quality check (design)
Metrics per `imaging_requirements.md` §5; thresholds calibrated from a reference capture set; result ∈ {PASS, WARN, RETAKE, UNSUPPORTED_INPUT}; RETAKE shows actionable reason (saturation / underexposure / blur / ambient light / grid not found).

## Phase 4 — Naming convention (master §8.4)
`{site_id}_{module_id}_{session_id}_{capture_utc}_{camera_profile}_{frame_id}.tiff` — no personal names or private addresses in filenames; metadata lives in sidecar JSON/DB.

## Mock-first development
Until hardware arrives (DEP-006), the identical protocol is exercised via `MockCamera` and `FileImageSource` (see `camera_abstraction_spec.md`) so that capture metadata discipline is built and tested before real cameras exist.
