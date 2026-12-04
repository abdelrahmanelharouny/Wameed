"""Annotation governance: canonical ontology and native label mappings."""

from .mapping import LabelMapping, MappingEntry
from .ontology import CanonicalClass, Ontology

__all__ = ["Ontology", "CanonicalClass", "LabelMapping", "MappingEntry"]
