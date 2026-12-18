"""Checksummed model-artifact manifests with path confinement."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from ..common import write_json

ARTIFACT_SCHEMA_VERSION = "wameed.inference-artifact.v1"
_ALLOWED_TASKS = {"classification", "detection", "segmentation"}
_ALLOWED_FORMATS = {"pytorch_state_dict", "onnx", "tensorrt_engine"}


class InferenceArtifactError(ValueError):
    """Raised for incomplete, unsafe or corrupted inference artifacts."""


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_file(root: Path, value: str) -> Path:
    relative = PurePosixPath(str(value).replace("\\", "/"))
    if relative.is_absolute() or not relative.parts or any(
        part in {"", ".", ".."} for part in relative.parts
    ):
        raise InferenceArtifactError("artifact file path must stay inside its artifact directory")
    unresolved = root / Path(*relative.parts)
    if unresolved.is_symlink():
        raise InferenceArtifactError("symbolic links are not accepted as model artifacts")
    resolved = unresolved.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise InferenceArtifactError("artifact file path escapes its artifact directory") from exc
    if not resolved.is_file():
        raise InferenceArtifactError(
            f"artifact file does not exist or is not a regular file: {value}"
        )
    return resolved


def write_artifact_manifest(
    artifact_dir: str | Path,
    *,
    model_id: str,
    task: str,
    architecture: str,
    model_format: str,
    model_file: str,
    input_spec: dict,
    preprocessing: dict | None = None,
    postprocessing: dict | None = None,
    labels: list[str] | None = None,
    provenance: dict | None = None,
    runtime: dict | None = None,
    extra: dict | None = None,
) -> Path:
    """Create a manifest only after hashing the artifact actually on disk."""
    root = Path(artifact_dir).expanduser().resolve()
    if not root.is_dir():
        raise InferenceArtifactError("artifact directory must already exist")
    if not isinstance(model_id, str) or not model_id.strip():
        raise InferenceArtifactError("model_id is required")
    if not isinstance(architecture, str) or not architecture.strip():
        raise InferenceArtifactError("architecture is required")
    if task not in _ALLOWED_TASKS:
        raise InferenceArtifactError(f"unsupported task: {task}")
    if model_format not in _ALLOWED_FORMATS:
        raise InferenceArtifactError(f"unsupported model format: {model_format}")
    if not isinstance(input_spec, dict):
        raise InferenceArtifactError("input_spec must be an object")
    shape = input_spec.get("shape")
    if not isinstance(shape, list) or not shape or any(
        not isinstance(dim, int) or isinstance(dim, bool) or dim <= 0 for dim in shape
    ):
        raise InferenceArtifactError("input_spec.shape must contain positive integer dimensions")
    dtype = input_spec.get("dtype")
    if not isinstance(dtype, str) or not dtype.strip():
        raise InferenceArtifactError("input_spec.dtype is required")
    model_path = _relative_file(root, model_file)
    payload = {
        "schema_version": ARTIFACT_SCHEMA_VERSION,
        "model_id": model_id,
        "task": task,
        "architecture": architecture,
        "format": model_format,
        "model": {
            "file": Path(model_file).as_posix(),
            "size_bytes": model_path.stat().st_size,
            "sha256": sha256_file(model_path),
        },
        "input_spec": input_spec,
        "preprocessing": preprocessing or {},
        "postprocessing": postprocessing or {},
        "labels": labels or [],
        "provenance": provenance or {},
        "runtime": runtime or {},
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "extra": extra or {},
    }
    target = root / "artifact_manifest.json"
    write_json(target, payload, allow_nan=False)
    return target


def load_artifact_manifest(
    manifest_path: str | Path,
    *,
    verify_checksum: bool = True,
) -> dict:
    """Load and validate a manifest and, by default, verify the model file digest."""
    path = Path(manifest_path).expanduser().resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InferenceArtifactError(f"cannot read artifact manifest: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != ARTIFACT_SCHEMA_VERSION:
        raise InferenceArtifactError("unsupported inference artifact manifest schema")
    required = ("model_id", "task", "architecture", "format", "model", "input_spec")
    missing = [key for key in required if key not in payload]
    if missing:
        raise InferenceArtifactError(f"artifact manifest is missing fields: {missing}")
    if payload["task"] not in _ALLOWED_TASKS or payload["format"] not in _ALLOWED_FORMATS:
        raise InferenceArtifactError("artifact task or format is unsupported")
    model = payload["model"]
    if not isinstance(model, dict) or not isinstance(model.get("sha256"), str):
        raise InferenceArtifactError("artifact model checksum is missing")
    artifact_file = _relative_file(path.parent, model.get("file", ""))
    if verify_checksum:
        actual = sha256_file(artifact_file)
        if actual != model["sha256"]:
            raise InferenceArtifactError("model artifact SHA-256 mismatch")
    return payload
