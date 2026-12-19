from __future__ import annotations

import hashlib
import json
from pathlib import Path

from wameed.release.gates import evaluate_release_readiness

ROOT = Path(__file__).resolve().parents[1]
H = "a" * 64


def _write(root: Path, name: str, content: str) -> str:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ready(root: Path) -> dict:
    license_hash = _write(root, "LICENSE", "Selected license\n")
    notices_hash = _write(root, "THIRD_PARTY_NOTICES.md", "Reviewed notices\n")
    lock_text = (
        "pillow==10.0.0 " + chr(92) + "\n"
        + "    --hash=sha256:" + "1" * 64 + "\n"
        + "pyyaml==6.0 " + chr(92) + "\n"
        + "    --hash=sha256:" + "2" * 64 + "\n"
    )
    lock_hash = _write(root, "requirements/production.lock", lock_text)
    threat_hash = _write(root, "threat.md", "Reviewed threat model\n")
    sbom_hash = _write(
        root, "sbom.json",
        json.dumps({
            "bomFormat": "CycloneDX",
            "specVersion": "1.5",
            "components": [
                {"type": "library", "name": "Pillow", "version": "10.0.0"},
                {"type": "library", "name": "PyYAML", "version": "6.0"}
            ]
        }),
    )
    model_hash = _write(root, "model.md", "Approved model card\n")
    dataset_hash = _write(root, "dataset.md", "Approved dataset card\n")
    legal_review_hash = _write(root, "legal-review.md", "Reviewed legal evidence\n")
    security_review_hash = _write(root, "security-review.md", "Reviewed security evidence\n")
    dependency_scan_hash = _write(root, "dependency-scan.json", "No known vulnerable packages\n")
    signature_hash = _write(root, "signature-verification.json", "Signature verified\n")
    provenance_hash = _write(root, "build-provenance.json", "Build provenance\n")
    edge_profile_hash = _write(root, "edge-profile.yaml", "accepted: true\n")
    edge_benchmark_hash = _write(root, "edge-benchmark.json", "benchmark evidence\n")
    edge_parity_hash = _write(root, "edge-parity.json", "parity evidence\n")
    pilot_report_hash = _write(root, "pilot-report.pdf", "independent pilot report\n")
    backup_hash = _write(root, "backup-restore.md", "Restore verified\n")
    health_hash = _write(root, "health-check.md", "Health checks passed\n")
    signoff_hashes = {
        role: _write(root, f"{role}-signoff.md", f"{role} approval\n")
        for role in ("technical_owner", "security_owner", "operations_owner")
    }
    return {
        "schema_version": "wameed.release-gate.v1",
        "release": {
            "version": "1.0.0",
            "git_commit": "b" * 40,
            "build_date": "2027-03-01"
        },
        "licensing": {
            "project_spdx_id": "Apache-2.0",
            "legal_review_approved": True,
            "license_file": "LICENSE",
            "license_file_sha256": license_hash,
            "third_party_notices": "THIRD_PARTY_NOTICES.md",
            "third_party_notices_sha256": notices_hash,
            "legal_review_evidence_path": "legal-review.md",
            "legal_review_evidence_sha256": legal_review_hash
        },
        "dependency_lock": {
            "path": "requirements/production.lock",
            "sha256": lock_hash
        },
        "security": {
            "review_approved": True,
            "review_evidence_path": "security-review.md",
            "review_evidence_sha256": security_review_hash,
            "dependency_vulnerability_scan": "PASS",
            "dependency_scan_report_path": "dependency-scan.json",
            "dependency_scan_sha256": dependency_scan_hash,
            "threat_model_reviewed": True,
            "threat_model_path": "threat.md",
            "threat_model_sha256": threat_hash
        },
        "sbom": {
            "path": "sbom.json",
            "sha256": sbom_hash
        },
        "container": {
            "image_digest": "sha256:" + "c" * 64,
            "signature_verified": True,
            "signature_evidence_path": "signature-verification.json",
            "signature_evidence_sha256": signature_hash,
            "build_provenance_path": "build-provenance.json",
            "build_provenance_sha256": provenance_hash
        },
        "model_cards": [{
            "id": "model-1",
            "status": "APPROVED",
            "path": "model.md",
            "sha256": model_hash,
            "reviewer_role": "independent-reviewer",
            "limitations_disclosed": True
        }],
        "dataset_cards": [{
            "id": "dataset-1",
            "status": "APPROVED",
            "path": "dataset.md",
            "sha256": dataset_hash,
            "reviewer_role": "data-steward",
            "limitations_disclosed": True
        }],
        "edge_acceptance": {
            "status": "PASS",
            "profile_path": "edge-profile.yaml",
            "profile_sha256": edge_profile_hash,
            "benchmark_path": "edge-benchmark.json",
            "benchmark_sha256": edge_benchmark_hash,
            "parity_report_path": "edge-parity.json",
            "parity_report_sha256": edge_parity_hash
        },
        "field_pilot": {
            "status": "PASS",
            "final_report_path": "pilot-report.pdf",
            "final_report_sha256": pilot_report_hash
        },
        "deployment": {
            "tls_termination_verified": True,
            "secrets_managed_externally": True,
            "role_access_reviewed": True,
            "backup_restore_tested": True,
            "health_check_passed": True,
            "incident_response_ready": True,
            "data_retention_approved": True,
            "operational_owner_role": "operations-lead",
            "hosting_environment": "approved-host",
            "retention_policy_id": "RET-01",
            "backup_restore_evidence_path": "backup-restore.md",
            "backup_restore_evidence_sha256": backup_hash,
            "health_check_evidence_path": "health-check.md",
            "health_check_evidence_sha256": health_hash
        },
        "sign_offs": {
            role: {
                "approved": True,
                "evidence_path": f"{role}-signoff.md",
                "evidence_sha256": signoff_hashes[role],
            }
            for role in ("technical_owner", "security_owner", "operations_owner")
        }
    }


def test_checked_in_release_template_is_blocked():
    payload = json.loads(
        (ROOT / "configs/release/release_gate.template.json").read_text(encoding="utf-8")
    )
    result = evaluate_release_readiness(payload, ROOT)
    assert result["status"] == "BLOCKED"
    assert any("project license must be selected" in item for item in result["blockers"])
    assert any("production dependency lock" in item for item in result["blockers"])
    assert any("target-device acceptance" in item for item in result["blockers"])
    assert any("field-pilot" in item for item in result["blockers"])


def test_complete_synthetic_release_evidence_passes(tmp_path):
    result = evaluate_release_readiness(_ready(tmp_path), tmp_path, expected_commit="b" * 40)
    assert result["status"] == "READY_FOR_RELEASE"
    assert result["blockers"] == []
    assert len(result["manifest_sha256"]) == 64


def test_release_gate_rejects_unpinned_or_unhashed_dependencies(tmp_path):
    payload = _ready(tmp_path)
    lock = tmp_path / "requirements/production.lock"
    lock.write_text("pillow>=10.0\npyyaml==6.0\n", encoding="utf-8")
    payload["dependency_lock"]["sha256"] = hashlib.sha256(lock.read_bytes()).hexdigest()
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert any("non-exact" in item for item in result["blockers"])
    assert any("no SHA-256 hash" in item for item in result["blockers"])


def test_release_gate_detects_tampered_card_and_path_traversal(tmp_path):
    payload = _ready(tmp_path)
    (tmp_path / "model.md").write_text("tampered\n", encoding="utf-8")
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert any("SHA-256 mismatch" in item for item in result["blockers"])
    payload["model_cards"][0]["path"] = "../../outside.md"
    payload["model_cards"][0]["sha256"] = H
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert any("repository-relative file" in item for item in result["blockers"])


def test_sbom_must_be_valid_cyclonedx_or_spdx(tmp_path):
    payload = _ready(tmp_path)
    path = tmp_path / "sbom.json"
    path.write_text('{"components":[]}', encoding="utf-8")
    payload["sbom"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert any("CycloneDX or SPDX" in item for item in result["blockers"])


def test_release_gate_rejects_mutable_container_tags_and_missing_approvals(tmp_path):
    payload = _ready(tmp_path)
    payload["container"]["image_digest"] = "wameed:latest"
    payload["security"]["review_approved"] = False
    payload["field_pilot"]["status"] = "NOT_RUN"
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert result["status"] == "BLOCKED"
    assert any("immutable sha256 digest" in item for item in result["blockers"])
    assert any("security review" in item for item in result["blockers"])
    assert any("field-pilot acceptance" in item for item in result["blockers"])


def test_duplicate_card_ids_and_unapproved_limitations_are_blocked(tmp_path):
    payload = _ready(tmp_path)
    duplicate = dict(payload["model_cards"][0])
    duplicate["limitations_disclosed"] = False
    payload["model_cards"].append(duplicate)
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert any("id must be unique" in item for item in result["blockers"])
    assert any("must disclose intended-use limits" in item for item in result["blockers"])


def test_non_finite_manifest_values_do_not_crash_the_gate(tmp_path):
    payload = _ready(tmp_path)
    payload["unexpected_numeric_value"] = float("nan")
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert result["status"] == "BLOCKED"
    assert any("JSON-compatible finite values" in item for item in result["blockers"])


def test_all_evidence_references_are_verified_against_file_bytes(tmp_path):
    payload = _ready(tmp_path)
    (tmp_path / "edge-benchmark.json").write_text("changed after acceptance\\n", encoding="utf-8")
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="b" * 40)
    assert result["status"] == "BLOCKED"
    assert any("target-device benchmark report SHA-256 mismatch" in item
               for item in result["blockers"])


def test_release_git_commit_must_match_the_expected_source(tmp_path):
    payload = _ready(tmp_path)
    result = evaluate_release_readiness(payload, tmp_path, expected_commit="c" * 40)
    assert result["status"] == "BLOCKED"
    assert any("does not match the expected source commit" in item
               for item in result["blockers"])
