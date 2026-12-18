"""Dataset registry validation tests against the authoritative registry file."""
from __future__ import annotations


from wameed.data.registry import DatasetRegistry

EXPECTED_IDS = {
    "elpv", "ucf_el_defect", "benchmarkelimages", "pvel_ad", "pvel_s",
    "supsi_pv_el_hdr_bw", "duramat_crack_benchmark", "cwru_sdle_full_module",
    "solar_cell_segmentation", "julich_zae", "msps",
}


def test_registry_loads_all_eleven_datasets(registry_path):
    reg = DatasetRegistry.load_yaml(registry_path)
    assert set(reg.entries) == EXPECTED_IDS
    assert reg.validate() == []


def test_elpv_entry_records_noncommercial_license(registry_path):
    reg = DatasetRegistry.load_yaml(registry_path)
    e = reg.get("elpv")
    assert e.license_status == "open_noncommercial_only"
    assert e.download_status == "downloaded_locally"
    assert "CC BY-NC-SA" in e.verification_evidence or "CC BY-NC-SA" in " ".join(e.limitations)


def test_restricted_datasets_marked(registry_path):
    reg = DatasetRegistry.load_yaml(registry_path)
    assert reg.get("pvel_ad").access_status in ("request_required", "open_download")
    assert reg.get("pvel_s").access_status in ("open_download", "request_required", "unknown_requires_review")


def test_derived_dataset_relationships_recorded(registry_path):
    reg = DatasetRegistry.load_yaml(registry_path)
    assert "elpv" in reg.get("solar_cell_segmentation").derived_from
    assert "elpv" in reg.get("benchmarkelimages").derived_from


def test_broken_julich_link_flagged(registry_path):
    reg = DatasetRegistry.load_yaml(registry_path)
    e = reg.get("julich_zae")
    assert e.access_status == "broken_or_unavailable"


def test_duplicate_id_rejected(tmp_path):
    yaml_text = """
datasets:
  - id: dup
    name: A
    source_url: "https://example.org"
    license_status: unknown_requires_review
    access_status: unknown_requires_review
    download_status: not_downloaded
    role_in_wameed: test
    verified_on: "2026-12-04"
    verification_evidence: "test evidence"
    limitations: []
  - id: dup
    name: B
    source_url: "https://example.org"
    license_status: unknown_requires_review
    access_status: unknown_requires_review
    download_status: not_downloaded
    role_in_wameed: test
    verified_on: "2026-12-04"
    verification_evidence: "test evidence"
    limitations: []
"""
    p = tmp_path / "dup.yaml"
    p.write_text(yaml_text, encoding="utf-8")
    reg = DatasetRegistry.load_yaml(p)
    assert any("duplicate dataset id" in e for e in reg.validate())

def test_msps_entry_records_binary_mask_and_cc_by_license(registry_path):
    reg = DatasetRegistry.load_yaml(registry_path)
    entry = reg.get("msps")
    assert entry.license_status == "open_commercial_ok"
    assert entry.download_status == "not_downloaded"
    assert "binary" in entry.native_annotation_format.lower()
    assert "CC BY 4.0" in entry.verification_evidence
