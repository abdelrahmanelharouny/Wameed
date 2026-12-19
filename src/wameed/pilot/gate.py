"""Strict pre-flight checks for a safety-approved, independently measured field pilot."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any


_SCHEMA = "wameed.field-pilot-gate.v1"


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value.lower())
    )


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def validate_field_pilot_gate(payload: dict) -> dict:
    """Return BLOCKED unless every mandatory safety, evidence and sign-off gate passes.

    This checks completeness and internal consistency of a supplied approval package.
    It is not a safety certification, electrical-work authorization, or legal approval.
    """
    blockers: list[str] = []
    warnings: list[str] = []
    if not isinstance(payload, dict):
        return {
            "schema_version": "wameed.field-pilot-validation.v1",
            "status": "BLOCKED",
            "blockers": ["pilot gate payload must be a JSON object"],
            "warnings": [],
        }
    if payload.get("schema_version") != _SCHEMA:
        blockers.append(f"schema_version must equal {_SCHEMA}")

    pilot_id = payload.get("pilot_id")
    if not isinstance(pilot_id, str) or not pilot_id.strip() or "replace" in pilot_id.lower():
        blockers.append("pilot_id must be assigned")

    site = payload.get("site")
    if not isinstance(site, dict):
        blockers.append("site details are missing")
        site = {}
    for field in ("site_id", "country", "facility_owner", "site_contact_role"):
        value = site.get(field)
        if not isinstance(value, str) or not value.strip() or "pending" in value.lower():
            blockers.append(f"site.{field} must be supplied")

    schedule = payload.get("schedule")
    if not isinstance(schedule, dict):
        blockers.append("pilot schedule is missing")
        schedule = {}
    start = _parse_date(schedule.get("start_date"))
    end = _parse_date(schedule.get("end_date"))
    if start is None or end is None:
        blockers.append("schedule start_date and end_date must be ISO dates")
    elif start > end:
        blockers.append("pilot start_date must not be after end_date")

    approvals = payload.get("safety_approvals")
    if not isinstance(approvals, dict):
        blockers.append("safety_approvals section is missing")
        approvals = {}
    required_approvals = (
        "site_authorization",
        "documented_risk_assessment",
        "approved_safe_work_method",
        "electrical_isolation_and_loto_plan",
        "emergency_and_stop_work_plan",
        "operator_training_and_competency",
        "required_ppe_confirmed",
        "site_safety_officer_approval",
    )
    for name in required_approvals:
        item = approvals.get(name)
        if not isinstance(item, dict) or item.get("approved") is not True:
            blockers.append(f"safety approval {name} is not approved")
        elif not isinstance(item.get("evidence_sha256"), str) or not _is_sha256(
            item.get("evidence_sha256")
        ):
            blockers.append(f"safety approval {name} requires an evidence SHA-256")

    system_scope = payload.get("system_scope")
    if not isinstance(system_scope, dict):
        blockers.append("system_scope section is missing")
        system_scope = {}
    if system_scope.get("inspection_only") is not True:
        blockers.append("pilot system must be explicitly restricted to inspection-only use")
    if system_scope.get("may_control_or_energize_equipment") is not False:
        blockers.append("pilot software must not control or energize electrical equipment")
    if system_scope.get("human_authority_required") is not True:
        blockers.append("human authority and stop-work control must remain explicit")
    for field in ("camera_id", "edge_device_id", "approved_model_id"):
        value = system_scope.get(field)
        if not isinstance(value, str) or not value.strip() or "pending" in value.lower():
            blockers.append(f"system_scope.{field} must be supplied")
    model_hash = system_scope.get("model_artifact_sha256")
    if not _is_sha256(model_hash):
        blockers.append("system_scope.model_artifact_sha256 must be a valid SHA-256 digest")

    edge = payload.get("edge_acceptance")
    if not isinstance(edge, dict) or edge.get("status") != "PASS":
        blockers.append("edge acceptance: target-device Phase 12 acceptance must be PASS")
    else:
        if edge.get("target_device_tested") is not True:
            blockers.append("edge acceptance must identify a completed target-device test")
        if not _is_sha256(edge.get("profile_sha256")):
            blockers.append("edge acceptance requires the exact accepted device-profile SHA-256")
        if not _is_sha256(edge.get("benchmark_sha256")):
            blockers.append("edge acceptance requires the benchmark report SHA-256")

    data = payload.get("data_and_protocol")
    if not isinstance(data, dict):
        blockers.append("data_and_protocol section is missing")
        data = {}
    for field in ("specimen_manifest_id", "measurement_protocol_id", "annotation_protocol_id"):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip() or "pending" in value.lower():
            blockers.append(f"data_and_protocol.{field} must be supplied")
    for field in ("specimen_manifest_sha256", "annotation_manifest_sha256", "split_manifest_sha256"):
        if not _is_sha256(data.get(field)):
            blockers.append(f"data_and_protocol.{field} must be a valid SHA-256 digest")
    if data.get("test_split_frozen_before_pilot") is not True:
        blockers.append("held-out test split must be frozen before the pilot")
    if data.get("traceability_to_specimen_required") is not True:
        blockers.append("every inspection and reference measurement must be traceable to a specimen")

    instrument = payload.get("reference_instrument")
    if not isinstance(instrument, dict):
        blockers.append("independent reference instrument section is missing")
        instrument = {}
    for field in ("instrument_type", "manufacturer_model", "serial_number",
                  "calibration_certificate_id", "measurement_protocol_id"):
        value = instrument.get(field)
        if not isinstance(value, str) or not value.strip() or "pending" in value.lower():
            blockers.append(f"reference_instrument.{field} must be supplied")
    if instrument.get("calibration_verified") is not True:
        blockers.append("reference instrument calibration must be independently verified")
    if not _is_sha256(instrument.get("certificate_sha256")):
        blockers.append("reference instrument certificate SHA-256 is required")
    expiry = _parse_date(instrument.get("calibration_valid_until"))
    if expiry is None:
        blockers.append("reference instrument calibration_valid_until must be an ISO date")
    elif end is not None and expiry < end:
        blockers.append("reference instrument calibration expires before pilot end_date")
    if instrument.get("measurements_independent_of_model") is not True:
        blockers.append("reference measurements must be independent of model predictions")
    if instrument.get("uncertainty_recorded") is not True:
        blockers.append("reference measurement uncertainty must be recorded")

    review = payload.get("independent_review")
    if not isinstance(review, dict):
        blockers.append("independent_review section is missing")
        review = {}
    reviewers = review.get("reviewer_ids")
    if not isinstance(reviewers, list) or len(reviewers) < 2 or any(
        not isinstance(value, str) or not value.strip() for value in reviewers
    ):
        blockers.append("at least two named independent reviewers are required")
    elif len(set(reviewers)) != len(reviewers):
        blockers.append("independent reviewer IDs must be distinct")
    if review.get("blinded_to_model_output") is not True:
        blockers.append("expert review must be blinded to model output before reference labels are frozen")
    if review.get("disagreements_adjudicated") is not True:
        blockers.append("expert label disagreements require an adjudication record")
    if not _is_sha256(review.get("adjudication_record_sha256")):
        blockers.append("independent review adjudication record SHA-256 is required")

    thresholds = payload.get("pre_registered_acceptance")
    if not isinstance(thresholds, dict):
        blockers.append("pre_registered_acceptance thresholds are missing")
        thresholds = {}
    for field in ("max_false_positive_rate", "max_false_negative_rate",
                  "max_ood_miss_rate", "max_review_fraction"):
        value = thresholds.get(field)
        if not isinstance(value, (int, float)) or not 0 <= float(value) <= 1:
            blockers.append(f"pre_registered_acceptance.{field} must be in [0,1]")
    if thresholds.get("frozen_before_first_inspection") is not True:
        blockers.append("acceptance thresholds must be frozen before the first pilot inspection")

    signoffs = payload.get("sign_offs")
    if not isinstance(signoffs, dict):
        blockers.append("sign_offs section is missing")
        signoffs = {}
    for name in ("site_safety_officer", "technical_owner", "data_quality_owner"):
        item = signoffs.get(name)
        if not isinstance(item, dict) or item.get("approved") is not True:
            blockers.append(f"final sign-off {name} is not approved")
        else:
            if not isinstance(item.get("role"), str) or not item["role"].strip():
                blockers.append(f"final sign-off {name} requires a role")
            if not _is_sha256(item.get("approval_evidence_sha256")):
                blockers.append(f"final sign-off {name} requires an approval evidence SHA-256")

    if payload.get("pilot_completed") is True:
        if not _is_sha256(payload.get("pilot_report_sha256")):
            blockers.append("a completed pilot requires a final report SHA-256")
    else:
        warnings.append("pilot execution and outcome analysis have not been recorded")

    payload_digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": "wameed.field-pilot-validation.v1",
        "status": "PASS" if not blockers else "BLOCKED",
        "pilot_id": pilot_id,
        "pilot_manifest_sha256": payload_digest,
        "blockers": blockers,
        "warnings": warnings,
        "interpretation": (
            "PASS means required evidence fields and approvals are present; it is not a substitute "
            "for the competent site's independent authorization or safe-work judgement."
        ),
    }
