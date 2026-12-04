"""ELPV dataset adapter (ZAE Bayern).

Source: https://github.com/zae-bayern/elpv-dataset
Official distribution channel used by Wameed: the ``elpv-dataset`` PyPI wheel,
which bundles ``data/labels.csv`` and ``data/images/cellNNNN.png``.
Images license: CC BY-NC-SA 4.0 (non-commercial); code Apache-2.0.

Native annotation semantics (verified from official README, 2026-12-04):
- ``probability``: cell-level defect probability in [0, 1] (observed values
  0.0 / 0.33 / 0.67 / 1.0). This is a *severity proxy*, NOT a defect-type class.
- ``type``: ``mono`` | ``poly`` crystalline module type.

Therefore this adapter maps samples to a *cell-level severity* task and must
never be used to claim defect-type ground truth.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .base import DatasetAdapter, DatasetError, Sample

_EXPECTED_PROBABILITY_BINS = {0.0, 0.33, 0.67, 1.0}


class ELPVDatasetAdapter(DatasetAdapter):
    dataset_id = "elpv"

    def __init__(self, root: Path | str):
        super().__init__(root)
        self.labels_path = self.root / "labels.csv"
        if not self.labels_path.exists():
            raise DatasetError(f"labels.csv not found under {self.root}")

    def load(self) -> list[Sample]:
        samples: list[Sample] = []
        with self.labels_path.open(newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh, delimiter=" ", skipinitialspace=True)
            for row_idx, row in enumerate(reader):
                if not row or len(row) < 3:
                    raise DatasetError(f"malformed labels.csv row {row_idx}: {row!r}")
                rel_path, prob_raw, cell_type = row[0], row[1], row[2]
                image_file = self.root / rel_path
                if not image_file.exists():
                    raise DatasetError(f"missing image for row {row_idx}: {rel_path}")
                try:
                    probability = float(prob_raw)
                except ValueError as exc:
                    raise DatasetError(
                        f"non-numeric probability at row {row_idx}: {prob_raw!r}"
                    ) from exc
                if cell_type not in ("mono", "poly"):
                    raise DatasetError(
                        f"unexpected module type at row {row_idx}: {cell_type!r}"
                    )
                samples.append(
                    Sample(
                        sample_id=f"elpv_{Path(rel_path).stem}",
                        source=self.dataset_id,
                        image_path=str(image_file),
                        native_labels={
                            "defect_probability": probability,
                            "module_type": cell_type,
                        },
                        metadata={"native_relative_path": rel_path},
                    )
                )
        return samples

    def build_manifest(self) -> dict:
        samples = self.load()
        prob_counter = Counter(s.native_labels["defect_probability"] for s in samples)
        type_counter = Counter(s.native_labels["module_type"] for s in samples)
        unexpected = sorted(set(prob_counter) - _EXPECTED_PROBABILITY_BINS)
        return {
            "dataset_id": self.dataset_id,
            "root": str(self.root),
            "labels_csv_sha256": _sha256(self.labels_path),
            "n_samples": len(samples),
            "defect_probability_distribution": {str(k): v for k, v in sorted(prob_counter.items())},
            "module_type_distribution": dict(type_counter),
            "unexpected_probability_values": unexpected,
            "native_label_semantics": {
                "defect_probability": "cell-level defect severity proxy (0/0.33/0.67/1.0)",
                "module_type": "mono|poly",
            },
            "canonical_task_note": (
                "ELPV provides cell-level severity only; no defect-type classes. "
                "Do not map probabilities to Layer B physical defect classes."
            ),
        }


def _sha256(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()
