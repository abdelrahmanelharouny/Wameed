"""Dataset loaders.

Implemented: ELPV (full adapter + manifest, validated against the official
PyPI distribution). Documented stubs: UCF-EL-Defect, BenchmarkELimages,
PVEL-AD — these require dataset access/audit before loaders can be final
(native annotation files not yet locally available; see dataset cards).
"""

from .base import DatasetAdapter, DatasetError, Sample
from .elpv import ELPVDatasetAdapter

__all__ = ["DatasetAdapter", "DatasetError", "Sample", "ELPVDatasetAdapter"]
