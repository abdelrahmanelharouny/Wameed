"""Fail-closed production release evidence validation.

The gate validates repository-relative evidence files and their SHA-256 digests. It
cannot replace legal, security, safety, engineering or operational approval.
"""
from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

RELEASE_SCHEMA_VERSION = "wameed.release-gate.v1"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
_GIT_COMMIT_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$", re.IGNORECASE)
_SEMVER_RE = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
_PACKAGE_PIN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9][A-Za-z0-9.+!_-]*$")
_HASH_TOKEN_RE = re.compile(r"^--hash=sha256:([0-9a-f]{64})$", re.IGNORECASE)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def _is_digest_uri(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(
        r"sha256:[0-9a-f]{64}", value, re.IGNORECASE
    ) is not None


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _safe_file(root: Path, raw_path: Any, label: str, blockers: list[str]) -> Path | None:
    """Resolve an evidence path without permitting traversal, symlinks or missing files."""
    if not _nonempty(raw_path):
        blockers.append(f"{label} must name a repository-relative evidence file")
        return None
    normalized = raw_path.replace("\\", "/")
    relative = PurePosixPath(normalized)
    if (
        relative.is_absolute()
        or not relative.parts
        or ":" in normalized
        or any(part in {"", ".", ".."} for part in relative.parts)
    ):
        blockers.append(f"{label} must be a safe repository-relative file path")
        return None

    candidate = root
    for part in relative.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            blockers.append(f"{label} must not resolve through a symbolic link")
            return None
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError):
        blockers.append(f"{label} must resolve to an existing file inside the repository root")
        return None
    if not resolved.is_file():
        blockers.append(f"{label} must resolve to a regular file")
        return None
    return resolved


def _verify_file_hash(
    root: Path,
    raw_path: Any,
    expected_digest: Any,
    label: str,
    blockers: list[str],
) -> Path | None:
    path = _safe_file(root, raw_path, label, blockers)
    if not _is_sha256(expected_digest):
        blockers.append(f"{label} requires a valid SHA-256 digest")
        return path
    if path is None:
        return None
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        blockers.append(f"{label} could not be read for checksum verification")
        return path
    if digest != expected_digest.lower():
        blockers.append(f"{label} SHA-256 mismatch")
    return path


def _verify_digest_evidence(
    root: Path,
    section: Any,
    path_field: str,
    digest_field: str,
    label: str,
    blockers: list[str],
) -> Path | None:
    """Verify a manifest's evidence-file path and digest as one indivisible claim."""
    if not isinstance(section, dict):
        blockers.append(f"{label} evidence section is missing")
        return None
    return _verify_file_hash(
        root, section.get(path_field), section.get(digest_field), label, blockers,
    )


def _validate_hashed_lock(path: Path | None, blockers: list[str]) -> None:
    if path is None:
        return
    try:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        blockers.append("production dependency lock must be readable UTF-8 text")
        return

    logical_lines: list[str] = []
    pending = ""
    for raw in raw_lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        continued = line.endswith("\\")
        if continued:
            line = line[:-1].strip()
        pending = f"{pending} {line}".strip()
        if not continued:
            logical_lines.append(pending)
            pending = ""
    if pending:
        blockers.append("production dependency lock contains an incomplete line continuation")
    if not logical_lines:
        blockers.append("production dependency lock must contain exact, hashed dependencies")
        return

    seen: set[str] = set()
    for line_number, line in enumerate(logical_lines, start=1):
        try:
            tokens = shlex.split(line, comments=True)
        except ValueError:
            blockers.append(f"production dependency lock line {line_number} is malformed")
            continue
        if not tokens:
            continue
        requirement = tokens[0]
        if not _PACKAGE_PIN_RE.fullmatch(requirement):
            blockers.append(
                f"production dependency lock contains a non-exact or unsupported pin: {requirement}"
            )
        package_name = requirement.split("==", 1)[0].lower().replace("_", "-")
        if package_name in seen:
            blockers.append(f"production dependency lock repeats package {package_name}")
        seen.add(package_name)
        hashes = [token for token in tokens[1:] if token.startswith("--hash=")]
        valid_hashes = [token for token in hashes if _HASH_TOKEN_RE.fullmatch(token)]
        if not valid_hashes:
            blockers.append(
                f"production dependency lock package {requirement} has no SHA-256 hash"
            )
        if len(valid_hashes) != len(hashes):
            blockers.append(
                f"production dependency lock package {requirement} has an invalid hash token"
            )
        unsupported = [
            token for token in tokens[1:]
            if not token.startswith("--hash=sha256:")
        ]
        if unsupported:
            blockers.append(
                f"production dependency lock package {requirement} contains unsupported options"
            )


def _validate_sbom(path: Path | None, blockers: list[str]) -> None:
    if path is None:
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        blockers.append("SBOM must be valid CycloneDX or SPDX JSON")
        return
    if not isinstance(payload, dict):
        blockers.append("SBOM must be a JSON object")
        return

    if payload.get("bomFormat") == "CycloneDX":
        if not _nonempty(payload.get("specVersion")):
            blockers.append("CycloneDX SBOM must declare specVersion")
        components = payload.get("components")
        if not isinstance(components, list) or not components:
            blockers.append("CycloneDX SBOM must contain at least one component")
        elif any(not isinstance(item, dict) or not _nonempty(item.get("name")) for item in components):
            blockers.append("CycloneDX SBOM components must each declare a name")
        return

    spdx_version = payload.get("spdxVersion")
    if isinstance(spdx_version, str) and spdx_version.startswith("SPDX-2."):
        required = ("SPDXID", "name", "dataLicense", "creationInfo")
        for field in required:
            if field not in payload:
                blockers.append(f"SPDX SBOM is missing {field}")
        return

    blockers.append("SBOM must declare a supported CycloneDX or SPDX format")


def _require_approved_section(
    root: Path,
    payload: Any,
    section_name: str,
    required_evidence: tuple[tuple[str, str, str], ...],
    blockers: list[str],
) -> None:
    if not isinstance(payload, dict) or payload.get("status") != "PASS":
        blockers.append(f"{section_name} acceptance must be PASS")
    for path_field, digest_field, label in required_evidence:
        _verify_digest_evidence(
            root, payload, path_field, digest_field, f"{section_name} {label}", blockers,
        )


def evaluate_release_readiness(
    payload: dict,
    repo_root: str | Path,
    *,
    expected_commit: str | None = None,
) -> dict:
    """Evaluate whether the supplied release evidence is complete and untampered.

    READY_FOR_RELEASE means the declared evidence package is internally complete. It is
    not a certification that a reviewer, regulator, site or customer has accepted it.
    """
    if not isinstance(payload, dict):
        return {
            "schema_version": "wameed.release-validation.v1",
            "status": "BLOCKED",
            "manifest_sha256": None,
            "blockers": ["release manifest must be a JSON object"],
            "warnings": [],
        }

    blockers: list[str] = []
    warnings: list[str] = []
    root = Path(repo_root).expanduser().resolve()

    if payload.get("schema_version") != RELEASE_SCHEMA_VERSION:
        blockers.append(f"schema_version must equal {RELEASE_SCHEMA_VERSION}")

    release = payload.get("release")
    if not isinstance(release, dict):
        blockers.append("release identity section is missing")
        release = {}
    version = release.get("version")
    if not isinstance(version, str) or not _SEMVER_RE.fullmatch(version):
        blockers.append("release.version must be a semantic version")
    manifest_commit = release.get("git_commit")
    if not isinstance(manifest_commit, str) or not _GIT_COMMIT_RE.fullmatch(manifest_commit):
        blockers.append("release.git_commit must be a full 40- or 64-character commit SHA")
    else:
        candidate_commit = expected_commit
        if candidate_commit is None and (root / ".git").exists():
            try:
                candidate_commit = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=5,
                ).stdout.strip()
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                blockers.append("repository HEAD could not be verified; supply --expected-commit")
        elif candidate_commit is None:
            blockers.append("repository metadata is unavailable; supply --expected-commit")
        if candidate_commit is not None:
            if not isinstance(candidate_commit, str) or not _GIT_COMMIT_RE.fullmatch(
                candidate_commit
            ):
                blockers.append("expected source commit must be a full 40- or 64-character SHA")
            elif manifest_commit.lower() != candidate_commit.lower():
                blockers.append("release.git_commit does not match the expected source commit")
    if _parse_iso_date(release.get("build_date")) is None:
        blockers.append("release.build_date must be an ISO date")

    licensing = payload.get("licensing")
    if not isinstance(licensing, dict):
        blockers.append("licensing evidence section is missing")
        licensing = {}
    spdx_id = licensing.get("project_spdx_id")
    if (
        not _nonempty(spdx_id)
        or spdx_id.strip().lower() in {"tbd", "licenseref-tbd", "unknown"}
        or "tbd" in spdx_id.lower()
    ):
        blockers.append("project license must be selected using an SPDX identifier")
    if licensing.get("legal_review_approved") is not True:
        blockers.append("project license requires recorded legal review approval")
    _verify_file_hash(
        root, licensing.get("license_file"), licensing.get("license_file_sha256"),
        "project license file", blockers,
    )
    _verify_file_hash(
        root, licensing.get("third_party_notices"),
        licensing.get("third_party_notices_sha256"), "third-party notices", blockers,
    )
    _verify_digest_evidence(
        root, licensing, "legal_review_evidence_path", "legal_review_evidence_sha256",
        "legal review evidence", blockers,
    )

    lock = payload.get("dependency_lock")
    if not isinstance(lock, dict):
        blockers.append("production dependency lock evidence is missing")
        lock = {}
    lock_path = _verify_file_hash(
        root, lock.get("path"), lock.get("sha256"), "production dependency lock", blockers,
    )
    _validate_hashed_lock(lock_path, blockers)

    security = payload.get("security")
    if not isinstance(security, dict):
        blockers.append("security review evidence section is missing")
        security = {}
    if security.get("review_approved") is not True:
        blockers.append("security review must be approved")
    _verify_digest_evidence(
        root, security, "review_evidence_path", "review_evidence_sha256",
        "security review evidence", blockers,
    )
    if security.get("dependency_vulnerability_scan") != "PASS":
        blockers.append("dependency vulnerability scan must be PASS")
    _verify_digest_evidence(
        root, security, "dependency_scan_report_path", "dependency_scan_sha256",
        "dependency vulnerability scan report", blockers,
    )
    if security.get("threat_model_reviewed") is not True:
        blockers.append("threat model must be reviewed")
    _verify_file_hash(
        root, security.get("threat_model_path"), security.get("threat_model_sha256"),
        "threat model", blockers,
    )

    sbom = payload.get("sbom")
    if not isinstance(sbom, dict):
        blockers.append("software bill of materials evidence is missing")
        sbom = {}
    sbom_path = _verify_file_hash(
        root, sbom.get("path"), sbom.get("sha256"), "SBOM", blockers,
    )
    _validate_sbom(sbom_path, blockers)

    container = payload.get("container")
    if not isinstance(container, dict):
        blockers.append("container provenance evidence is missing")
        container = {}
    if not _is_digest_uri(container.get("image_digest")):
        blockers.append("container image must be identified by an immutable sha256 digest")
    if container.get("signature_verified") is not True:
        blockers.append("container signature must be independently verified")
    _verify_digest_evidence(
        root, container, "signature_evidence_path", "signature_evidence_sha256",
        "container signature evidence", blockers,
    )
    _verify_digest_evidence(
        root, container, "build_provenance_path", "build_provenance_sha256",
        "container build provenance", blockers,
    )

    for collection_name, status_label in (
        ("model_cards", "model card"),
        ("dataset_cards", "dataset card"),
    ):
        cards = payload.get(collection_name)
        if not isinstance(cards, list) or not cards:
            blockers.append(f"at least one approved {status_label} is required")
            continue
        seen_ids: set[str] = set()
        for index, card in enumerate(cards):
            label = f"{status_label} #{index + 1}"
            if not isinstance(card, dict):
                blockers.append(f"{label} must be an object")
                continue
            identifier = card.get("id")
            if not _nonempty(identifier):
                blockers.append(f"{label} requires an id")
            elif identifier in seen_ids:
                blockers.append(f"{label} id must be unique")
            else:
                seen_ids.add(identifier)
            if card.get("status") != "APPROVED":
                blockers.append(f"{label} must be independently approved")
            if not _nonempty(card.get("reviewer_role")):
                blockers.append(f"{label} requires a reviewer role")
            if card.get("limitations_disclosed") is not True:
                blockers.append(f"{label} must disclose intended-use limits and known limitations")
            _verify_file_hash(
                root, card.get("path"), card.get("sha256"), label, blockers,
            )

    edge = payload.get("edge_acceptance")
    _require_approved_section(
        root, edge, "target-device",
        (
            ("profile_path", "profile_sha256", "profile"),
            ("benchmark_path", "benchmark_sha256", "benchmark report"),
            ("parity_report_path", "parity_report_sha256", "numerical-parity report"),
        ),
        blockers,
    )
    pilot = payload.get("field_pilot")
    _require_approved_section(
        root, pilot, "field-pilot",
        (("final_report_path", "final_report_sha256", "final report"),),
        blockers,
    )

    deployment = payload.get("deployment")
    if not isinstance(deployment, dict):
        blockers.append("deployment and operations evidence section is missing")
        deployment = {}
    for field in (
        "tls_termination_verified",
        "secrets_managed_externally",
        "role_access_reviewed",
        "backup_restore_tested",
        "health_check_passed",
        "incident_response_ready",
        "data_retention_approved",
    ):
        if deployment.get(field) is not True:
            blockers.append(f"deployment.{field} must be verified")
    for field in ("operational_owner_role", "hosting_environment", "retention_policy_id"):
        if not _nonempty(deployment.get(field)):
            blockers.append(f"deployment.{field} must be supplied")
    _verify_digest_evidence(
        root, deployment, "backup_restore_evidence_path", "backup_restore_evidence_sha256",
        "deployment backup/restore evidence", blockers,
    )
    _verify_digest_evidence(
        root, deployment, "health_check_evidence_path", "health_check_evidence_sha256",
        "deployment health-check evidence", blockers,
    )

    sign_offs = payload.get("sign_offs")
    if not isinstance(sign_offs, dict):
        blockers.append("release sign-offs section is missing")
        sign_offs = {}
    for role in ("technical_owner", "security_owner", "operations_owner"):
        item = sign_offs.get(role)
        if not isinstance(item, dict) or item.get("approved") is not True:
            blockers.append(f"release sign-off {role} is not approved")
        else:
            _verify_digest_evidence(
                root, item, "evidence_path", "evidence_sha256",
                f"release sign-off {role}", blockers,
            )

    try:
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        manifest_digest = hashlib.sha256(canonical).hexdigest()
    except (TypeError, ValueError):
        blockers.append("release manifest must contain JSON-compatible finite values")
        manifest_digest = None

    return {
        "schema_version": "wameed.release-validation.v1",
        "status": "READY_FOR_RELEASE" if not blockers else "BLOCKED",
        "release_version": version if isinstance(version, str) else None,
        "manifest_sha256": manifest_digest,
        "blockers": blockers,
        "warnings": warnings,
        "interpretation": (
            "READY_FOR_RELEASE means the declared evidence is present and internally consistent; "
            "it does not replace independent legal, security, safety, customer or regulatory approval."
            if not blockers else
            "Release is blocked. Resolve every blocker and re-run the validator against the exact candidate."
        ),
    }
