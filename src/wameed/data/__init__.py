"""Data engineering package: audit, loaders, registry, splits, visualization."""

from .audit import audit_directory, find_exact_duplicates, inspect_image, scan_directory, sha256_file
from .loaders import DatasetAdapter, DatasetError, ELPVDatasetAdapter, Sample
from .registry import DatasetEntry, DatasetRegistry
from .splits import group_split, validate_split_manifest

__all__ = [
    "audit_directory",
    "find_exact_duplicates",
    "inspect_image",
    "scan_directory",
    "sha256_file",
    "DatasetAdapter",
    "DatasetError",
    "ELPVDatasetAdapter",
    "Sample",
    "DatasetEntry",
    "DatasetRegistry",
    "group_split",
    "validate_split_manifest",
]
