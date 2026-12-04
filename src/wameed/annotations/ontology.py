"""Canonical Defect Ontology (Wameed Ontology v1) — loader and validator.

Ontology file: configs/ontology/wameed_ontology_v1.yaml
Implements master reference Section 11 discipline:
- Layer A = cell structure (observed)
- Layer B = physical defects (observed)
- Layer C = electrical appearance / inferred impact; classes are explicitly
  tagged observed (appearance) or inferred (requires electrical validation).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

VALID_LAYERS = {"A", "B", "C"}
VALID_EPISTEMIC = {"observed", "inferred"}
VALID_ANNOTATION_TYPES = {"polygon", "mask", "box", "region_flag", "cell_label"}


@dataclass
class CanonicalClass:
    id: str
    name: str
    layer: str
    observed_or_inferred: str
    definition: str
    annotation_types: list[str]
    notes: str = ""


class Ontology:
    def __init__(self, version: str, classes: list[CanonicalClass]):
        self.version = version
        # keep raw list so duplicate ids remain detectable
        self._class_list = list(classes)
        self.classes = {c.id: c for c in classes}

    @classmethod
    def load_yaml(cls, path: Path | str) -> "Ontology":
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        classes = []
        for layer_key, layer in raw["layers"].items():
            for c in layer["classes"]:
                classes.append(CanonicalClass(
                    id=c["id"],
                    name=c["name"],
                    layer=layer_key,
                    observed_or_inferred=c["observed_or_inferred"],
                    definition=c.get("definition", ""),
                    annotation_types=list(c.get("annotation_types", [])),
                    notes=c.get("notes", ""),
                ))
        return cls(version=str(raw.get("version", "0")), classes=classes)

    def validate(self) -> list[str]:
        errors: list[str] = []
        seen: set[str] = set()
        for c in self._class_list:
            if c.id in seen:
                errors.append(f"duplicate canonical id: {c.id}")
            seen.add(c.id)
            if c.layer not in VALID_LAYERS:
                errors.append(f"{c.id}: invalid layer {c.layer}")
            if c.observed_or_inferred not in VALID_EPISTEMIC:
                errors.append(f"{c.id}: invalid observed_or_inferred {c.observed_or_inferred}")
            bad = set(c.annotation_types) - VALID_ANNOTATION_TYPES
            if bad:
                errors.append(f"{c.id}: invalid annotation types {sorted(bad)}")
            if not c.definition:
                errors.append(f"{c.id}: missing definition")
        # epistemic discipline: inferred classes only exist in layer C
        for c in self.classes.values():
            if c.observed_or_inferred == "inferred" and c.layer != "C":
                errors.append(f"{c.id}: inferred class outside layer C")
        return errors

    def get(self, class_id: str) -> CanonicalClass:
        return self.classes[class_id]

    def layer_of(self, class_id: str) -> str:
        return self.classes[class_id].layer
