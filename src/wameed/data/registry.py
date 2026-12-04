"""Dataset Registry: machine-readable provenance for every dataset (DATA-001).

The authoritative registry file is ``docs/datasets/dataset_registry.yaml``.
This module loads and validates it; entries must record source, license
status, access status, verification evidence and known limitations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

REQUIRED_FIELDS = (
    "id",
    "name",
    "source_url",
    "license_status",
    "access_status",
    "download_status",
    "role_in_wameed",
    "verified_on",
    "verification_evidence",
    "limitations",
)

VALID_LICENSE_STATUS = {"open_commercial_ok", "open_noncommercial_only", "restricted_request_required", "unknown_requires_review"}
VALID_ACCESS_STATUS = {"open_download", "public_repo_no_data_in_git", "request_required", "broken_or_unavailable", "unknown_requires_review"}
VALID_DOWNLOAD_STATUS = {"downloaded_locally", "not_downloaded", "blocked", "not_applicable"}


@dataclass
class DatasetEntry:
    id: str
    name: str
    source_url: str
    license_status: str
    access_status: str
    download_status: str
    role_in_wameed: str
    verified_on: str
    verification_evidence: str
    limitations: list[str] = field(default_factory=list)
    native_annotation_format: str = ""
    derived_from: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        errors: list[str] = []
        for f in REQUIRED_FIELDS:
            if getattr(self, f) in (None, "", []):
                errors.append(f"missing required field: {f}")
        if self.license_status not in VALID_LICENSE_STATUS:
            errors.append(f"invalid license_status: {self.license_status}")
        if self.access_status not in VALID_ACCESS_STATUS:
            errors.append(f"invalid access_status: {self.access_status}")
        if self.download_status not in VALID_DOWNLOAD_STATUS:
            errors.append(f"invalid download_status: {self.download_status}")
        return errors


class DatasetRegistry:
    def __init__(self, entries: list[DatasetEntry]):
        # keep the raw list so duplicate ids remain detectable (a dict would
        # silently collapse them)
        self._entries = list(entries)
        self.entries = {e.id: e for e in entries}

    @classmethod
    def load_yaml(cls, path: Path | str) -> "DatasetRegistry":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or "datasets" not in raw:
            raise ValueError("registry YAML must contain a top-level 'datasets' list")
        entries = []
        for item in raw["datasets"]:
            entries.append(DatasetEntry(
                id=item["id"],
                name=item["name"],
                source_url=item.get("source_url", ""),
                license_status=item.get("license_status", ""),
                access_status=item.get("access_status", ""),
                download_status=item.get("download_status", ""),
                role_in_wameed=item.get("role_in_wameed", ""),
                verified_on=item.get("verified_on", ""),
                verification_evidence=item.get("verification_evidence", ""),
                limitations=list(item.get("limitations", [])),
                native_annotation_format=item.get("native_annotation_format", ""),
                derived_from=list(item.get("derived_from", [])),
            ))
        return cls(entries)

    def validate(self) -> list[str]:
        errors: list[str] = []
        seen: set[str] = set()
        for e in self._entries:
            if e.id in seen:
                errors.append(f"duplicate dataset id: {e.id}")
            seen.add(e.id)
            errors.extend(f"{e.id}: {msg}" for msg in e.validate())
        return errors

    def get(self, dataset_id: str) -> DatasetEntry:
        return self.entries[dataset_id]
