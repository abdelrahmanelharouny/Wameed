"""Native-to-canonical mapping tests against the real project mapping files."""
from __future__ import annotations

from pathlib import Path

import pytest

from wameed.annotations.mapping import LabelMapping
from wameed.annotations.ontology import Ontology


@pytest.fixture(scope="module")
def ontology(ontology_path):
    return Ontology.load_yaml(ontology_path)


MAPPING_DIR = None  # resolved via repo_root fixture below


@pytest.fixture(scope="module")
def mapping_dir(repo_root):
    return repo_root / "configs" / "label_mappings"


def test_elpv_mapping_attributes_only(ontology, mapping_dir):
    m = LabelMapping.load_yaml(mapping_dir / "elpv.yaml")
    assert m.validate(ontology) == []
    # every entry is an attribute with no canonical id
    assert all(e.kind == "attribute" and e.canonical_id is None for e in m.entries)
    # applying any native label yields None (no classes to map)
    assert m.apply("defect_probability", ontology) is None


def test_pvel_ad_mapping_covers_all_12_classes(ontology, mapping_dir):
    m = LabelMapping.load_yaml(mapping_dir / "pvel_ad.yaml")
    assert m.validate(ontology) == []
    native = {e.native_label for e in m.entries}
    expected = {
        "crack", "star_crack", "finger", "black_core", "thick_line",
        "horizontal_dislocation", "short_circuit", "vertical_dislocation",
        "printing_error", "corner", "fragment", "scratch",
    }
    assert native == expected
    assert m.apply("crack", ontology) == "B01"
    assert m.apply("finger", ontology) == "C02"
    assert m.apply("short_circuit", ontology) == "C05"


def test_ucf_mapping_is_tentative_but_valid(ontology, mapping_dir):
    m = LabelMapping.load_yaml(mapping_dir / "ucf_el_defect.yaml")
    assert m.validate(ontology) == []
    assert all(e.status == "tentative" for e in m.entries)
    assert m.apply("corrosion", ontology) == "B04"


def test_benchmark_mapping_pending_is_allowed(ontology, mapping_dir):
    m = LabelMapping.load_yaml(mapping_dir / "benchmarkelimages.yaml")
    assert m.validate(ontology) == []
    assert m.entries == []


def test_unknown_canonical_id_rejected(tmp_path, ontology):
    yaml_text = """
dataset_id: fake
mapping_version: 0.1.0
ontology_version: 1.0.0
entries:
  - native_label: mystery
    kind: label
    canonical_id: Z99
    status: tentative
    rationale: "test"
"""
    p = tmp_path / "bad.yaml"
    p.write_text(yaml_text, encoding="utf-8")
    m = LabelMapping.load_yaml(p)
    errors = m.validate(ontology)
    assert any("unknown canonical id" in e for e in errors)
    with pytest.raises(KeyError):
        m.apply("mystery", ontology)


def test_attribute_entry_must_not_carry_canonical_id(tmp_path, ontology):
    yaml_text = """
dataset_id: fake2
mapping_version: 0.1.0
ontology_version: 1.0.0
entries:
  - native_label: severity
    kind: attribute
    canonical_id: B01
    status: approved
    rationale: "wrong"
"""
    p = tmp_path / "bad2.yaml"
    p.write_text(yaml_text, encoding="utf-8")
    m = LabelMapping.load_yaml(p)
    assert any("must not carry canonical_id" in e for e in m.validate(ontology))
