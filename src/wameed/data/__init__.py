"""Data engineering package: audit, loaders, registry, splits, duplicates, visualization."""

from .audit import audit_directory, find_exact_duplicates, inspect_image, scan_directory, sha256_file
from .duplicates import ahash, dhash, find_near_duplicate_clusters, hamming
from .loaders import DatasetAdapter, DatasetError, ELPVDatasetAdapter, Sample, SUPSIDatasetAdapter
from .registry import DatasetEntry, DatasetRegistry
from .splits import group_split, validate_split_manifest

__all__ = [
    "audit_directory",
    "find_exact_duplicates",
    "inspect_image",
    "scan_directory",
    "sha256_file",
    "ahash",
    "dhash",
    "find_near_duplicate_clusters",
    "hamming",
    "DatasetAdapter",
    "DatasetError",
    "ELPVDatasetAdapter",
    "SUPSIDatasetAdapter",
    "Sample",
    "DatasetEntry",
    "DatasetRegistry",
    "group_split",
    "validate_split_manifest",
]
