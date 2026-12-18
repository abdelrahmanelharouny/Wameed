"""Inspection orchestration that persists source bytes before running CV."""
from __future__ import annotations

import hashlib
import os
import uuid
from pathlib import Path
from typing import Any

from ..imaging import ImagingPipeline, load_image
from .store import InspectionStore


class InspectionService:
    """Run images through a named, repository-controlled imaging configuration."""

    ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}

    def __init__(
        self,
        store: InspectionStore,
        *,
        config_root: str | Path,
        max_upload_bytes: int = 20 * 1024 * 1024,
    ):
        self.store = store
        self.config_root = Path(config_root).expanduser().resolve()
        self.max_upload_bytes = max_upload_bytes
        if max_upload_bytes < 1024:
            raise ValueError("max_upload_bytes must be at least 1024")
        if not self.config_root.is_dir():
            raise FileNotFoundError(self.config_root)
        self._configs = {
            path.stem: path.resolve()
            for path in self.config_root.glob("*.yaml")
            if path.is_file()
        }
        if not self._configs:
            raise ValueError("no imaging pipeline YAML configurations were found")

    @property
    def available_configs(self) -> list[str]:
        return sorted(self._configs)

    def receive_upload(
        self,
        *,
        filename: str,
        content: bytes,
        config_id: str,
        actor: str,
        role: str,
    ) -> str:
        if not isinstance(content, bytes) or not content:
            raise ValueError("uploaded image is empty")
        if len(content) > self.max_upload_bytes:
            raise ValueError(f"uploaded image exceeds {self.max_upload_bytes} bytes")
        if config_id not in self._configs:
            raise ValueError(f"unknown imaging config: {config_id}")
        safe_filename = Path(filename or "upload.png").name
        suffix = Path(safe_filename).suffix.lower()
        if suffix not in self.ALLOWED_SUFFIXES:
            raise ValueError(f"unsupported image extension: {suffix or '(none)'}")

        inspection_id = uuid.uuid4().hex
        relative_path = Path("images") / f"{inspection_id}{suffix}"
        destination = self.store.root / relative_path
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        digest = hashlib.sha256(content).hexdigest()
        self.store.create_inspection(
            inspection_id=inspection_id,
            source_filename=safe_filename,
            source_path=relative_path.as_posix(),
            source_sha256=digest,
            config_id=config_id,
            actor=actor,
            role=role,
        )
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(content)
            os.replace(temporary, destination)
        except Exception as exc:
            temporary.unlink(missing_ok=True)
            self.store.update_inspection(
                inspection_id, status="FAILED", actor=actor, role=role,
                error=f"source persistence failed: {type(exc).__name__}: {exc}",
            )
            raise
        return inspection_id

    def process(self, inspection_id: str, *, actor: str, role: str) -> dict:
        record = self.store.update_inspection(
            inspection_id, status="PROCESSING", actor=actor, role=role
        )
        try:
            source = load_image(self.store.image_path(inspection_id), image_id=inspection_id)
            config = self._configs[record["config_id"]]
            pipeline = ImagingPipeline(config)
            report = pipeline.run(source)
            payload: dict[str, Any] = report.to_dict()
            state = str(payload.get("status", "failed")).lower()
            status = {
                "complete": "COMPLETE",
                "partial": "PARTIAL",
                "failed": "FAILED",
            }.get(state, "FAILED")
            self.store.update_inspection(
                inspection_id, status=status, actor=actor, role=role, report=payload
            )
        except Exception as exc:
            self.store.update_inspection(
                inspection_id, status="FAILED", actor=actor, role=role,
                error=f"{type(exc).__name__}: {exc}",
            )
        return self.store.get_inspection(inspection_id)

    def attach_artifact(
        self,
        *,
        inspection_id: str,
        kind: str,
        filename: str,
        content: bytes,
        content_type: str,
        actor: str,
        role: str,
    ) -> dict:
        allowed_kinds = {"overlay", "mask", "electrical_evidence", "attachment"}
        if kind not in allowed_kinds:
            raise ValueError(f"unsupported artifact kind: {kind}")
        if not content or len(content) > self.max_upload_bytes:
            raise ValueError("artifact is empty or exceeds upload size limit")
        safe_filename = Path(filename or "artifact.bin").name
        suffix = Path(safe_filename).suffix.lower()[:12]
        artifact_id = uuid.uuid4().hex
        relative = Path("artifacts") / inspection_id / f"{artifact_id}{suffix}"
        destination = self.store.root / relative
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            temporary.write_bytes(content)
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        digest = hashlib.sha256(content).hexdigest()
        try:
            return self.store.add_artifact(
                artifact_id=artifact_id, inspection_id=inspection_id, kind=kind,
                file_path=relative.as_posix(), filename=safe_filename,
                content_type=content_type or "application/octet-stream", sha256=digest,
                actor=actor, role=role,
            )
        except Exception:
            destination.unlink(missing_ok=True)
            raise
