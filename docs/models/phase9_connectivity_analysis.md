# Phase 9 — Conservative Metallization Topology Analysis

**Software baseline:** implemented on main. Electrical validation is not established from imagery alone.

## Input contract

- Observed A03 finger mask.
- Observed A02 busbar mask.
- Optional, independently reviewed interruption annotation.

A generic crack mask or Phase 7 defect-region mask must not be used as the interruption mask. The module labels connected components in the conductor union and records which components touch observed busbar pixels. A separately reviewed interruption annotation can be excluded to inspect an explicitly documented topology hypothesis.

## Output semantics

Every result carries review_status = REVIEW_REQUIRED, electrical_state = NOT_MEASURED, and c06_asserted = false.

A component not touching a detected busbar is a pixel-topology candidate only. It can result from missed or fragmented metallization, occlusion, blur, geometry, segmentation error, or annotation issues. The method cannot prove electrical continuity or disconnection. C06 remains inferred and requires independent topology review and/or electrical measurements.

## Reproduce synthetic checks

    pytest -q tests/test_phase9_connectivity.py
