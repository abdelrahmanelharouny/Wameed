"""Processing report: full traceability for every image (NFR-002, FR-020 basis).

A ``ProcessingReport`` records, per image: provenance, the quality-gate
verdict, every executed stage (name, parameters, duration, output summary),
and any warnings. Reports are JSON-serializable and written atomically.
The report never contains image pixels — only metadata and metrics.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..common import write_json

REPORT_SCHEMA_VERSION = "phase4.1"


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

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "params": self.params,
            "duration_ms": self.duration_ms,
            "outputs": self.outputs,
            "notes": list(self.notes),
            "error": self.error,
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

    def add_stage(self, record: StageRecord) -> StageRecord:
        self.stages.append(record)
        return record

    def to_dict(self) -> dict:
        return {
            "report_schema_version": self.report_schema_version,
            "image_id": self.image_id,
            "provenance": self.provenance,
            "quality": self.quality,
            "stages": [s.to_dict() for s in self.stages],
            "warnings": list(self.warnings),
            "cells": self.cells,
            "structures": self.structures,
            "features": self.features,
            "config_snapshot": self.config_snapshot,
            "total_duration_ms": self.total_duration_ms,
            "started_utc": self.started_utc,
        }

    def save(self, path) -> str:
        return str(write_json(path, self.to_dict()))

    def stage(self, name: str) -> StageRecord | None:
        for s in self.stages:
            if s.name == name:
                return s
        return None


def timed_stage(report: "ProcessingReport", name: str, params: dict | None = None):
    """Context manager producing a StageRecord with duration measurement.

    The record is ALWAYS appended to ``report`` on exit — including when the
    body raised (status becomes ``error``), so partial evidence stays auditable.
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
        return False  # propagate; caller decides policy
