from __future__ import annotations

from copy import deepcopy

from wameed.pilot.gate import validate_field_pilot_gate


def _passing_payload():
    digest = "a" * 64
    approval = {"approved": True, "evidence_sha256": digest}
    return {
        "schema_version": "wameed.field-pilot-gate.v1",
        "pilot_id": "pilot-001",
        "site": {
            "site_id": "site-01", "country": "Egypt",
            "facility_owner": "facility", "site_contact_role": "site engineer",
        },
        "schedule": {"start_date": "2027-02-01", "end_date": "2027-02-03"},
        "safety_approvals": {
            name: deepcopy(approval) for name in (
                "site_authorization", "documented_risk_assessment", "approved_safe_work_method",
                "electrical_isolation_and_loto_plan", "emergency_and_stop_work_plan",
                "operator_training_and_competency", "required_ppe_confirmed",
                "site_safety_officer_approval",
            )
        },
        "system_scope": {
            "inspection_only": True, "may_control_or_energize_equipment": False,
            "human_authority_required": True, "camera_id": "cam-01",
            "edge_device_id": "edge-01", "approved_model_id": "model-01",
            "model_artifact_sha256": digest,
        },
        "edge_acceptance": {
            "status": "PASS", "target_device_tested": True,
            "profile_sha256": digest, "benchmark_sha256": digest,
        },
        "data_and_protocol": {
            "specimen_manifest_id": "specimens-v1", "specimen_manifest_sha256": digest,
            "annotation_manifest_sha256": digest, "split_manifest_sha256": digest,
            "measurement_protocol_id": "iv-protocol-v1",
            "annotation_protocol_id": "expert-review-v1",
            "test_split_frozen_before_pilot": True,
            "traceability_to_specimen_required": True,
        },
        "reference_instrument": {
            "instrument_type": "reference I-V tracer",
            "manufacturer_model": "model-x", "serial_number": "serial-01",
            "calibration_certificate_id": "cal-01", "certificate_sha256": digest,
            "calibration_valid_until": "2027-03-01", "calibration_verified": True,
            "measurement_protocol_id": "iv-protocol-v1",
            "measurements_independent_of_model": True, "uncertainty_recorded": True,
        },
        "independent_review": {
            "reviewer_ids": ["reviewer-a", "reviewer-b"],
            "blinded_to_model_output": True, "disagreements_adjudicated": True,
            "adjudication_record_sha256": digest,
        },
        "pre_registered_acceptance": {
            "max_false_positive_rate": 0.05, "max_false_negative_rate": 0.05,
            "max_ood_miss_rate": 0.05, "max_review_fraction": 0.2,
            "frozen_before_first_inspection": True,
        },
        "sign_offs": {
            name: {"approved": True, "role": name, "approval_evidence_sha256": digest}
            for name in ("site_safety_officer", "technical_owner", "data_quality_owner")
        },
        "pilot_completed": False,
        "pilot_report_sha256": None,
    }


def test_complete_evidence_package_passes_readiness_completeness_gate():
    result = validate_field_pilot_gate(_passing_payload())
    assert result["status"] == "PASS"
    assert result["warnings"] == ["pilot execution and outcome analysis have not been recorded"]


def test_template_or_missing_safety_approvals_is_blocked():
    result = validate_field_pilot_gate({
        "schema_version": "wameed.field-pilot-gate.v1",
        "pilot_id": "replace-me",
        "safety_approvals": {"site_authorization": {"approved": False}},
    })
    assert result["status"] == "BLOCKED"
    assert any("site_authorization" in blocker for blocker in result["blockers"])
    assert any("edge acceptance" in blocker for blocker in result["blockers"])


def test_expired_instrument_calibration_and_unsafe_scope_are_blocked():
    payload = _passing_payload()
    payload["reference_instrument"]["calibration_valid_until"] = "2027-02-02"
    payload["system_scope"]["may_control_or_energize_equipment"] = True
    result = validate_field_pilot_gate(payload)
    assert result["status"] == "BLOCKED"
    assert any("expires before" in blocker for blocker in result["blockers"])
    assert any("must not control" in blocker for blocker in result["blockers"])


def test_duplicate_reviewers_and_unfrozen_thresholds_are_blocked():
    payload = _passing_payload()
    payload["independent_review"]["reviewer_ids"] = ["reviewer-a", "reviewer-a"]
    payload["pre_registered_acceptance"]["frozen_before_first_inspection"] = False
    result = validate_field_pilot_gate(payload)
    assert result["status"] == "BLOCKED"
    assert any("reviewer IDs must be distinct" in blocker for blocker in result["blockers"])
    assert any("frozen before" in blocker for blocker in result["blockers"])


def test_completed_pilot_requires_final_report_digest():
    payload = _passing_payload()
    payload["pilot_completed"] = True
    result = validate_field_pilot_gate(payload)
    assert result["status"] == "BLOCKED"
    assert any("final report SHA-256" in blocker for blocker in result["blockers"])
