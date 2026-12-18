"""Pipeline failure classification & stage policy (Phase 4.1, Workstream 5, D-018).

Before Phase 4.1 the pipeline documented a partial-result behavior ("failures
of later stages degrade the report (warnings) instead of aborting") while
``timed_stage`` re-raised every exception — so one bad enhancement op aborted
the whole run with no report at all. This module makes the failure behavior
explicit and executable.

Error categories (machine-readable codes, stable contract):

======================  ========================================  ==============
Code                    Meaning                                   Default policy
======================  ========================================  ==============
``E001_INVALID_INPUT``  Structurally invalid input (validate)     TERMINATE
``E002_UNSUPPORTED_INPUT`` Unsupported dtype/layout/suffix        TERMINATE
``E101_QUALITY_GATE``   Quality verdict RETAKE/WARN               CONTINUE, needs review
``E201_ENHANCEMENT``    Enhancement op failed                     CONTINUE on un-enhanced
                                                                  canonical source;
                                                                  enhancement outputs
                                                                  invalidated; result
                                                                  marked partial
``E301_GEOMETRY``       Rectification/homography failure          TERMINATE all
                                                                  rectify-dependent
                                                                  stages (grid,
                                                                  structures,
                                                                  cell_features);
                                                                  result partial
``E302_GRID``           Grid detection failed / not accepted      CONTINUE: structures
                                                                  run whole-image,
                                                                  cell_features
                                                                  invalidated; partial
``E401_FEATURES``       Feature extraction config/runtime failure CONTINUE; feature
                                                                  outputs invalidated;
                                                                  partial
``E501_SERIALIZATION``  Report could not be serialized as valid   RAISE at save()
                        JSON
``E999_INTERNAL``       Unexpected internal exception             RECORD + RE-RAISE
                                                                  (never hidden
                                                                  behind a warning)
======================  ========================================  ==============

Policies (Workstream 5.2):

- TERMINATE: no further stages run; earlier stage outputs stay in the report;
  ``report.status`` becomes ``"failed"`` (input) or ``"partial"`` (geometry).
- CONTINUE: downstream stages run; every invalidated/degraded output is listed
  in ``report.partial_results`` so no output can silently mislead.
- Unexpected exceptions (not a ``PipelineFailure``) are always recorded in the
  stage record AND re-raised — the pipeline never swallows unknown errors.
"""
from __future__ import annotations

# ----------------------------------------------------------------- codes
E001_INVALID_INPUT = "E001_INVALID_INPUT"
E002_UNSUPPORTED_INPUT = "E002_UNSUPPORTED_INPUT"
E101_QUALITY_GATE = "E101_QUALITY_GATE"
E201_ENHANCEMENT = "E201_ENHANCEMENT"
E301_GEOMETRY = "E301_GEOMETRY"
E302_GRID = "E302_GRID"
E401_FEATURES = "E401_FEATURES"
E501_SERIALIZATION = "E501_SERIALIZATION"
E999_INTERNAL = "E999_INTERNAL"

SEVERITY_CRITICAL = "critical"
SEVERITY_RECOVERABLE = "recoverable"

# code -> (severity, default_policy, terminates_which_stages)
REGISTRY: dict[str, dict] = {
    E001_INVALID_INPUT: {"severity": SEVERITY_CRITICAL, "policy": "terminate",
                         "invalidates": [], "note": "no downstream stage can run on invalid input"},
    E002_UNSUPPORTED_INPUT: {"severity": SEVERITY_CRITICAL, "policy": "terminate",
                             "invalidates": [], "note": "input unsupported; report records the reason"},
    E101_QUALITY_GATE: {"severity": SEVERITY_RECOVERABLE, "policy": "continue_needs_review",
                        "invalidates": [], "note": "quality verdict is an assessment; processing continues "
                        "but the image is flagged for manual review"},
    E201_ENHANCEMENT: {"severity": SEVERITY_RECOVERABLE, "policy": "continue_degraded",
                       "invalidates": ["enhance"],
                       "note": "downstream stages continue on the un-enhanced canonical source; the "
                               "enhanced working image is NOT used and this is recorded"},
    E301_GEOMETRY: {"severity": SEVERITY_CRITICAL, "policy": "terminate_dependent",
                    "invalidates": ["rectify", "grid", "structures", "cell_features"],
                    "note": "rectification failure invalidates every coordinate-bearing downstream "
                            "output; continuing would risk mislocated evidence"},
    E302_GRID: {"severity": SEVERITY_RECOVERABLE, "policy": "continue_degraded",
                "invalidates": ["cell_features"],
                "note": "structures fall back to whole-image mode; per-cell features are invalidated"},
    E401_FEATURES: {"severity": SEVERITY_RECOVERABLE, "policy": "continue_degraded",
                    "invalidates": ["features"],
                    "note": "feature outputs invalidated; other stages unaffected"},
    E501_SERIALIZATION: {"severity": SEVERITY_CRITICAL, "policy": "raise",
                         "invalidates": [], "note": "a report that cannot be serialized must never be "
                         "silently replaced by a misleading one"},
    E999_INTERNAL: {"severity": SEVERITY_CRITICAL, "policy": "record_and_raise",
                    "invalidates": [], "note": "unexpected exceptions are recorded and re-raised — "
                    "never converted into generic warnings"},
}


class PipelineFailure(Exception):
    """A classified pipeline failure carrying its machine-readable contract."""

    def __init__(self, code: str, message: str, stage: str = "",
                 details: dict | None = None,
                 invalidates: list[str] | None = None):
        if code not in REGISTRY:
            raise ValueError(f"unknown failure code '{code}' (see errors.REGISTRY)")
        super().__init__(message)
        self.code = code
        self.message = message
        self.stage = stage
        self.details = dict(details or {})
        entry = REGISTRY[code]
        self.severity = entry["severity"]
        self.policy = entry["policy"]
        self.invalidates = list(entry["invalidates"] if invalidates is None else invalidates)
        self.note = entry["note"]

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "stage": self.stage,
            "policy": self.policy,
            "message": self.message,
            "invalidates": self.invalidates,
            "recovery": self.note,
            "details": self.details,
        }


def wrap_unexpected(exc: Exception, stage: str) -> PipelineFailure:
    """Convert an arbitrary exception into the E999 internal contract.

    The original type/message is preserved in ``details``; the failure is still
    RE-RAISED by the pipeline (policy ``record_and_raise``).
    """
    return PipelineFailure(
        E999_INTERNAL,
        f"unexpected internal failure in stage '{stage}': {type(exc).__name__}: {exc}",
        stage=stage,
        details={"exception_type": type(exc).__name__},
    )
