"""Native-to-canonical label mapping with epistemic validation (DATA-005/006).

Key rule enforced here: an image-derived model may assert *observed* classes;
*inferred* electrical states (Layer C 'inferred') must never be presented as
direct observations. Mapping files record rationale and status per entry.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from .ontology import Ontology

VALID_KINDS = {"label", "attribute"}
VALID_STATUS = {"approved", "tentative", "excluded_as_class", "pending_native_audit"}


@dataclass
class MappingEntry:
    native_label: str
    kind: str                     # "label" (class) or "attribute" (non-class, e.g. severity)
    canonical_id: str | None      # required for kind == "label"
    status: str
    rationale: str


class LabelMapping:
    def __init__(self, dataset_id: str, mapping_version: str, ontology_version: str,
                 entries: list[MappingEntry], notes: str = ""):
        self.dataset_id = dataset_id
        self.mapping_version = mapping_version
        self.ontology_version = ontology_version
        self.entries = entries
        self.notes = notes

    @classmethod
    def load_yaml(cls, path: Path | str) -> "LabelMapping":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        entries = [
            MappingEntry(
                native_label=e["native_label"],
                kind=e.get("kind", "label"),
                canonical_id=e.get("canonical_id"),
                status=e.get("status", "tentative"),
                rationale=e.get("rationale", ""),
            )
            for e in raw.get("entries", [])
        ]
        return cls(
            dataset_id=raw["dataset_id"],
            mapping_version=str(raw.get("mapping_version", "0")),
            ontology_version=str(raw.get("ontology_version", "0")),
            entries=entries,
            notes=raw.get("notes", ""),
        )

    def validate(self, ontology: Ontology) -> list[str]:
        errors: list[str] = []
        if self.ontology_version != ontology.version:
            errors.append(
                f"ontology version mismatch: mapping pinned to {self.ontology_version}, "
                f"ontology is {ontology.version}"
            )
        seen: set[str] = set()
        for e in self.entries:
            if e.native_label in seen:
                errors.append(f"duplicate native label: {e.native_label}")
            seen.add(e.native_label)
            if e.kind not in VALID_KINDS:
                errors.append(f"{e.native_label}: invalid kind {e.kind}")
            if e.status not in VALID_STATUS:
                errors.append(f"{e.native_label}: invalid status {e.status}")
            if e.kind == "label":
                if e.canonical_id is None:
                    errors.append(f"{e.native_label}: label entries require canonical_id")
                elif e.canonical_id not in ontology.classes:
                    errors.append(f"{e.native_label}: unknown canonical id {e.canonical_id}")
                elif not e.rationale:
                    errors.append(f"{e.native_label}: rationale required for label entries")
            elif e.kind == "attribute" and e.canonical_id is not None:
                errors.append(f"{e.native_label}: attribute entries must not carry canonical_id")
        return errors

    def apply(self, native_label: str, ontology: Ontology) -> str | None:
        """Return canonical id, or None for attributes/exclusions/unknowns."""
        for e in self.entries:
            if e.native_label == native_label and e.kind == "label":
                if e.status in ("excluded_as_class", "pending_native_audit"):
                    return None
                if e.canonical_id is None:
                    raise KeyError(f"{native_label}: label entry without canonical id")
                ontology.get(e.canonical_id)  # raises if unknown
                return e.canonical_id
        return None
