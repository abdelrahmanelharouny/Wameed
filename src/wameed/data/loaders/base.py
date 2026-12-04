"""Dataset adapter framework.

Design rules (master reference Section 10, kickoff Phase 3):
- Preserve native labels exactly; canonical mapping is a *separate* layer.
- Every sample carries provenance (source dataset id, original relative path).
- Adapters never modify files under ``data/raw``.
- Adapters report invalid/missing samples instead of silently skipping them.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


class DatasetError(RuntimeError):
    """Raised when a dataset cannot be loaded or is structurally invalid."""


@dataclass
class Sample:
    """One dataset sample with provenance and native (unchanged) labels."""

    sample_id: str
    source: str                 # dataset registry id, e.g. "elpv"
    image_path: str | None      # relative to dataset root; None for non-image rows
    native_labels: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    sha256: str | None = None   # image file hash, when computed

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.sample_id:
            errors.append("sample_id is empty")
        if not self.source:
            errors.append("source (dataset id) is empty")
        if self.image_path is not None and not Path(self.image_path).exists():
            errors.append(f"image_path does not exist: {self.image_path}")
        if not self.native_labels:
            errors.append("native_labels is empty; native labels must never be dropped")
        return errors


class DatasetAdapter(ABC):
    """Base class for per-dataset loaders."""

    dataset_id: str = "unset"

    def __init__(self, root: Path | str):
        self.root = Path(root)
        if not self.root.exists():
            raise DatasetError(f"dataset root does not exist: {self.root}")

    @abstractmethod
    def load(self) -> list[Sample]:
        """Return all samples with native labels and provenance."""

    @abstractmethod
    def build_manifest(self) -> dict:
        """Return a reproducible manifest (counts, label-file hash, schema)."""
