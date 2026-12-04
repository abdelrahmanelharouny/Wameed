"""Dataset loaders.

Implemented: ELPV (full adapter + manifest, validated against the official
PyPI distribution) and SUPSI PV_EL_HDR_BW (full adapter parsing the measured
V/I/P tables + damage descriptions). Documented stubs: UCF-EL-Defect,
BenchmarkELimages, PVEL-AD — these require dataset access/audit before loaders
can be final (native annotation files not yet locally available; see cards).
"""

from .base import DatasetAdapter, DatasetError, Sample
from .elpv import ELPVDatasetAdapter
from .supsi import SUPSIDatasetAdapter

__all__ = ["DatasetAdapter", "DatasetError", "Sample", "ELPVDatasetAdapter", "SUPSIDatasetAdapter"]
