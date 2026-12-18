"""Processing report: full traceability for every image (NFR-002, FR-020 basis).

A ``ProcessingReport`` records, per image: provenance, the quality-gate
verdict, every executed stage (name, parameters, duration, output summary),
warnings, and — Phase 4.1 (Workstream 5.3, D-018) — an explicit processing
status model:

- ``status``: ``complete`` | ``partial`` | ``failed``
- ``error_summary``: structured entries (code, severity, stage, message,
  recovery, invalidated outputs) fed by ``errors.PipelineFailure``
- ``partial_results``: which outputs were invalidated or degraded, so no
  report can silently contain misleading data
- ``needs_review``: set by quality-gate verdicts (RETAKE/WARN)

Report schema version ``phase4.1.1``. Compatibility strategy: the schema
evolves ADDITIVELY — new keys are appended, existing keys keep name/meaning;
consumers must ignore unknown keys (forward-compatible). No key was removed
or renamed in Phase 4.1.

The report never contains image pixels — only metadata and metrics.
Serialization (Workstream 5.4) is JSON-STRICT: numpy arrays/scalars, NaN/inf
and other non-JSON values are converted or nulled with an explicit note in
``serialization_notes``; writes are atomic (tmp + rename).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..common import write_json

REPORT_SCHEMA_VERSION = "phase4.1.1"
STATUS_COMPLETE = "complete"
STATUS_PARTIAL = "partial"
STATUS_FAILED = "failed"


def sanitize_json(obj: Any, notes: list[str] | None = None, _path: str = "$") -> Any:
    """Recursively convert an object into strict-JSON-safe data.

    - numpy arrays -> nested lists; numpy scalars -> Python scalars
    - NaN / +-inf -> None, with a note recording WHERE it happened (a report
      must never silently contain misleading data, and must never emit the
      invalid JSON tokens NaN/Infinity)
    - tuples -> lists; sets -> sorted string lists; Path -> str; dict keys -> str
    """
    own_notes = notes if notes is not None else []
    if isinstance(obj, np.ndarray):
        return sanitize_json(obj.tolist(), own_notes, _path)
    if isinstance(obj, np.generic):
        return sanitize_json(obj.item(), own_notes, _path)
    if isinstance(obj, float):
        if np.isnan(obj) or np.isinf(obj):
            own_notes.append(f"{_path}: non-finite float ({obj!r}) serialized as null")
            return None
        return obj
    if isinstance(obj, (str, int, bool)) or obj is None:
        return obj
    if isinstance(obj, dict):
        return {str(k): sanitize_json(v, own_notes, f"{_path}.{k}") for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json(v, own_notes, f"{_path}[{i}]") for i, v in enumerate(obj)]
    if isinstance(obj, set):
        return sorted(str(v) for v in obj)
    if hasattr(obj, "__fspath__"):  # Path-like
        return str(obj)
    return str(obj)  # last resort: honest stringification


@dataclass
class StageRecord:
    """One executed pipeline stage (params + duration + honest output summary)."""

    name: str
    status: str                     # "ok" | "skipped" | "error"
    params: dict = field(default_factory=dict)
    duration_ms: float | None = None
    outputs: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    error: str | None = None
    error_code: str | None = None        # Phase 4.1: machine-readable failure code
    error_severity: str | None = None    # Phase 4.1: "critical" | "recoverable"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "params": self.params,
            "duration_ms": self.duration_ms,
            "outputs": self.outputs,
            "notes": list(self.notes),
            "error": self.error,
            "error_code": self.error_code,
            "error_severity": self.error_severity,
        }


@dataclass
class ProcessingReport:
    """Everything needed to audit one image's journey (master §12, §16.4)."""

    report_schema_version: str = REPORT_SCHEMA_VERSION
    image_id: str = ""
    provenance: dict = field(default_factory=dict)
    quality: dict = field(default_factory=dict)          # quality gate verdict block
    stages: list[StageRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cells: list[dict] = field(default_factory=list)      # extracted cell records (module mode)
    structures: dict = field(default_factory=dict)       # busbar/finger observations
    features: dict = field(default_factory=dict)         # feature vector summary (not the pixels)
    config_snapshot: dict = field(default_factory=dict)
    total_duration_ms: float | None = None
    started_utc: str = ""
    # ---- Phase 4.1 (additive, Workstream 5.3) ---------------------------
    status: str = STATUS_COMPLETE                        # complete | partial | failed
    completion_state: str = ""                           # human-readable status explanation
    needs_review: bool = False                           # set by quality gate / manual-review rules
    error_summary: list[dict] = field(default_factory=list)   # structured PipelineFailure dicts
    partial_results: dict = field(default_factory=lambda: {
        "invalidated_outputs": [],
        "degraded_notes": [],
    })
    rectification: dict = field(default_factory=dict)    # homography/coordinate record (module mode)
    serialization_notes: list[str] = field(default_factory=list)

    def add_stage(self, record: StageRecord) -> StageRecord:
        self.stages.append(record)
        return record

    def record_failure(self, failure) -> None:
        """Integrate a classified :class:`~wameed.imaging.errors.PipelineFailure`.

        Appends the structured error, downgrades the report status, and lists
        every invalidated output so partial results can never mislead.
        """
        entry = failure.to_dict()
        self.error_summary.append(entry)
        stage_rec = self.stage(failure.stage) if failure.stage else None
        if stage_rec is not None:
            stage_rec.error_code = failure.code
            stage_rec.error_severity = failure.severity
        for out in failure.invalidates:
            if out not in self.partial_results["invalidated_outputs"]:
                self.partial_results["invalidated_outputs"].append(out)
        if failure.note and failure.note not in self.partial_results["degraded_notes"]:
            self.partial_results["degraded_notes"].append(failure.note)
        if failure.code in ("E001_INVALID_INPUT", "E002_UNSUPPORTED_INPUT"):
            self.status = STATUS_FAILED
            self.completion_state = (f"processing failed: {failure.code} — no downstream "
                                     "output was produced")
        elif failure.code == "E101_QUALITY_GATE":
            pass  # quality verdicts never invalidate outputs; needs_review set below
        elif failure.severity == "critical" or self.status == STATUS_FAILED:
            if self.status != STATUS_FAILED:
                self.status = STATUS_PARTIAL
            self.completion_state = (f"partial result: {failure.code} terminated dependent "
                                     "stages; earlier outputs preserved and traceable")
        elif self.status == STATUS_COMPLETE:
            self.status = STATUS_PARTIAL
            self.completion_state = (f"partial result: {failure.code} invalidated some outputs "
                                     "while processing continued")
        if failure.code == "E101_QUALITY_GATE":
            self.needs_review = True

    def finalize(self, duration_ms: float | None = None) -> None:
        """Set the final status text (call once at the end of a run)."""
        if duration_ms is not None:
            self.total_duration_ms = duration_ms
        if self.status == STATUS_COMPLETE and not self.completion_state:
            self.completion_state = ("complete: every configured stage produced valid output"
                                     + ("; manual review requested" if self.needs_review else ""))

    def to_dict(self) -> dict:
        notes: list[str] = []
        payload = {
            "report_schema_version": self.report_schema_version,
            "image_id": self.image_id,
            "status": self.status,
            "completion_state": self.completion_state,
            "needs_review": bool(self.needs_review),
            "provenance": self.provenance,
            "quality": self.quality,
            "stages": [s.to_dict() for s in self.stages],
            "warnings": list(self.warnings),
            "cells": self.cells,
            "structures": self.structures,
            "features": self.features,
            "rectification": self.rectification,
            "error_summary": self.error_summary,
            "partial_results": self.partial_results,
            "config_snapshot": self.config_snapshot,
            "total_duration_ms": self.total_duration_ms,
            "started_utc": self.started_utc,
        }
        safe = sanitize_json(payload, notes)
        if notes:
            self.serialization_notes.extend(notes)
            safe["serialization_notes"] = list(self.serialization_notes)
        elif self.serialization_notes:
            safe["serialization_notes"] = list(self.serialization_notes)
        return safe

    def save(self, path) -> str:
        """Atomic, STRICT-JSON write (NaN/Infinity tokens impossible)."""
        return str(write_json(path, self.to_dict(), allow_nan=False))

    def stage(self, name: str) -> StageRecord | None:
        for s in self.stages:
            if s.name == name:
                return s
        return None


def timed_stage(report: "ProcessingReport", name: str, params: dict | None = None):
    """Context manager producing a StageRecord with duration measurement.

    The record is ALWAYS appended to ``report`` on exit — including when the
    body raised (status becomes ``error``), so partial evidence stays auditable.
    The exception itself PROPAGATES to the pipeline's failure-policy layer,
    which classifies it (:mod:`wameed.imaging.errors`) and decides
    terminate/continue per the recorded contract — the pipeline no longer
    relies on ad-hoc behavior.
    """
    return _TimedStage(report, name, params or {})


class _TimedStage:
    def __init__(self, report: "ProcessingReport", name: str, params: dict):
        self._report = report
        self.record = StageRecord(name=name, status="ok", params=dict(params))
        self._t0 = time.perf_counter()

    def __enter__(self) -> StageRecord:
        return self.record

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.record.duration_ms = round((time.perf_counter() - self._t0) * 1000, 3)
        if exc_type is not None:
            self.record.status = "error"
            self.record.error = f"{exc_type.__name__}: {exc}"
        self._report.add_stage(self.record)
        return False  # propagate; the pipeline's failure policy decides
