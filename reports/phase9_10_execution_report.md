# Phases 9–10 — Software Execution Report

**Code location:** main · **Software implementation:** delivered · **Electrical evidence acceptance:** pending independent measurements and domain review.

## Phase 9 delivered

- Strict A02 busbar / A03 finger mask inputs.
- Optional independently reviewed interruption mask; generic defect-region masks are prohibited substitutes.
- Pixel-connected conductor components and busbar-touch observations.
- Every result is REVIEW_REQUIRED / NOT_MEASURED; C06 is never asserted by image connectivity alone.
- Synthetic connected, unconnected-candidate, reviewed-interruption and invalid-input tests.

## Phase 10 delivered

- Measurement records with specimen, condition, protocol, instrument calibration and timestamp provenance.
- V × I output-power calculation with first-order uncertainty propagation.
- Paired comparisons reject any mismatch in specimen, condition, protocol or instrument-calibration identifiers.
- Signed power difference (reference minus observed), percent difference and uncertainty.
- Pmax terminology is prohibited unless maximum power was explicitly measured.
- Visual-to-power prediction remains disabled until independently validated calibration evidence and review exist.

## Evidence boundary

Synthetic tests establish software contracts only. Real electrical measurements, expert topology review, model calibration and field validation remain empirical gates. No electrical conclusion or watts-from-image estimate is claimed.
