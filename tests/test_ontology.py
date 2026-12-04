"""Ontology loading + validation tests against the real project config."""
from __future__ import annotations

import pytest

from wameed.annotations.ontology import Ontology


@pytest.fixture(scope="module")
def ontology(ontology_path):
    return Ontology.load_yaml(ontology_path)


def test_ontology_loads_all_17_classes(ontology):
    assert ontology.version == "1.0.0"
    assert len(ontology.classes) == 17


def test_ontology_valid(ontology):
    assert ontology.validate() == []


def test_layer_membership(ontology):
    assert ontology.layer_of("B01") == "B"
    assert ontology.layer_of("C01") == "C"
    assert ontology.layer_of("A02") == "A"


def test_epistemic_discipline(ontology):
    # C06 must be inferred; everything in A/B observed; C01-C05 observed candidates
    assert ontology.get("C06").observed_or_inferred == "inferred"
    for cid in ("A01", "A05", "B01", "C01", "C04"):
        assert ontology.get(cid).observed_or_inferred == "observed"


def test_c01_and_c06_distinction_documented(ontology):
    assert "CANDIDATE" in ontology.get("C01").notes.upper()
    assert "INFERRED" in ontology.get("C06").notes.upper()


def test_duplicate_id_is_rejected(tmp_path, ontology_path):
    import yaml

    raw = yaml.safe_load(ontology_path.read_text(encoding="utf-8"))
    # corrupt a copy: duplicate id
    raw["layers"]["A"]["classes"].append(dict(raw["layers"]["A"]["classes"][0]))
    p = tmp_path / "bad_ontology.yaml"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    bad = Ontology.load_yaml(p)
    assert any("duplicate canonical id" in e for e in bad.validate())
