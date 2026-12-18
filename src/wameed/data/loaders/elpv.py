"""ELPV dataset adapter (ZAE Bayern).

Images are distributed under CC BY-NC-SA 4.0 (non-commercial); adapter code
is Apache-2.0. Native labels are cell-level severity proxies, not defect-type
labels. Native scores are preserved; 0.33/0.67 and repeating thirds are
accepted as equivalent serializations.
"""
from __future__ import annotations

import csv
import math
from collections import Counter
from pathlib import Path

from .base import DatasetAdapter, DatasetError, Sample

_EXPECTED_LEVELS = (0.0, 1.0 / 3.0, 2.0 / 3.0, 1.0)
_LEVEL_TOLERANCE = 5e-3


def _is_expected_probability(value: float) -> bool:
    return any(abs(value - expected) <= _LEVEL_TOLERANCE for expected in _EXPECTED_LEVELS)


class ELPVDatasetAdapter(DatasetAdapter):
    dataset_id = "elpv"

    def __init__(self, root: Path | str):
        super().__init__(root)
        self.labels_path = self.root / "labels.csv"
        if not self.labels_path.exists():
            raise DatasetError(f"labels.csv not found under {self.root}")

    def load(self) -> list[Sample]:
        samples: list[Sample] = []
        with self.labels_path.open(newline="", encoding="utf-8") as stream:
            reader = csv.reader(stream, delimiter=" ", skipinitialspace=True)
            for row_idx, row in enumerate(reader):
                if not row or len(row) < 3:
                    raise DatasetError(f"malformed labels.csv row {row_idx}: {row!r}")
                rel_path, probability_raw, module_type = row[0], row[1], row[2]
                image_file = self.root / rel_path
                if not image_file.exists():
                    raise DatasetError(f"missing image for row {row_idx}: {rel_path}")
                try:
                    probability = float(probability_raw)
                except ValueError as exc:
                    raise DatasetError(
                        f"non-numeric probability at row {row_idx}: {probability_raw!r}"
                    ) from exc
                if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
                    raise DatasetError(
                        f"probability must be finite and within [0, 1] at row {row_idx}: {probability_raw!r}"
                    )
                if module_type not in ("mono", "poly"):
                    raise DatasetError(f"unexpected module type at row {row_idx}: {module_type!r}")
                samples.append(Sample(
                    sample_id=f"elpv_{Path(rel_path).stem}",
                    source=self.dataset_id,
                    image_path=str(image_file),
                    native_labels={"defect_probability": probability, "module_type": module_type},
                    metadata={"native_relative_path": rel_path},
                ))
        return samples

    def build_manifest(self) -> dict:
        samples = self.load()
        probabilities = Counter(sample.native_labels["defect_probability"] for sample in samples)
        module_types = Counter(sample.native_labels["module_type"] for sample in samples)
        unexpected = sorted(value for value in probabilities if not _is_expected_probability(value))
        return {
            "dataset_id": self.dataset_id,
            "root": str(self.root),
            "labels_csv_sha256": _sha256(self.labels_path),
            "n_samples": len(samples),
            "defect_probability_distribution": {str(key): value for key, value in sorted(probabilities.items())},
            "module_type_distribution": dict(module_types),
            "unexpected_probability_values": unexpected,
            "native_label_semantics": {
                "defect_probability": "cell-level severity proxy ordered as 0, 1/3, 2/3, 1; native values preserved",
                "module_type": "mono|poly",
            },
            "canonical_task_note": (
                "ELPV provides cell-level severity only; no defect-type classes. "
                "Do not map probabilities to Layer B physical defect classes."
            ),
        }


def _sha256(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
