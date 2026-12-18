"""Crash-tolerant run journal and bounded, process-tree-aware subprocess execution."""
from __future__ import annotations

import hashlib
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Mapping, Sequence

from ..common import write_json


class RunStepError(RuntimeError):
    """Raised when a pipeline step exits unsuccessfully or exceeds its deadline."""


class RunManifestError(ValueError):
    """Raised when a run journal violates its state or path invariants."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_relative_path(value: str, field: str) -> None:
    path = PurePosixPath(str(value).replace("\\", "/"))
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise RunManifestError(f"{field} must be a safe path relative to the run directory")


def validate_run_manifest(manifest: dict) -> None:
    """Validate step identity, active-step consistency and artifact path confinement."""
    if not isinstance(manifest, dict):
        raise RunManifestError("run manifest must be an object")
    steps = manifest.get("steps", [])
    if not isinstance(steps, list):
        raise RunManifestError("run manifest steps must be a list")
    seen: set[str] = set()
    running: list[str] = []
    for index, record in enumerate(steps):
        if not isinstance(record, dict):
            raise RunManifestError(f"step {index} must be an object")
        name = record.get("step")
        if not isinstance(name, str) or not name.strip():
            raise RunManifestError(f"step {index} has no valid name")
        if name in seen:
            raise RunManifestError(f"duplicate step name: {name}")
        seen.add(name)
        status = record.get("status")
        if not isinstance(status, str) or not (
            status in {"RUNNING", "COMPLETE", "FAILED", "INTERRUPTED"}
            or status.startswith("SKIPPED")
        ):
            raise RunManifestError(f"step {name} has invalid status {status!r}")
        if status == "RUNNING":
            running.append(name)
        if record.get("log") is not None:
            _safe_relative_path(record["log"], f"step {name} log")
    current = manifest.get("current_step")
    overall = manifest.get("status")
    if current is not None:
        if not isinstance(current, str) or running != [current]:
            raise RunManifestError(
                "current_step must identify the only RUNNING step in the journal"
            )
    elif running:
        raise RunManifestError("a RUNNING step requires current_step to identify it")
    if overall != "RUNNING" and (current is not None or running):
        raise RunManifestError("terminal run status cannot contain an active step")
    for artifact in manifest.get("artifacts", []):
        if not isinstance(artifact, dict) or not isinstance(artifact.get("path"), str):
            raise RunManifestError("each artifact entry must contain a relative path")
        _safe_relative_path(artifact["path"], "artifact path")


def artifact_inventory(
    run_dir: str | Path,
    *,
    manifest_path: str | Path | None = None,
    max_hash_bytes: int = 64 * 1024 * 1024,
) -> list[dict]:
    """Inventory run artifacts without loading large model files into memory."""
    root = Path(run_dir).expanduser().resolve()
    manifest = Path(manifest_path).expanduser().resolve() if manifest_path else None
    if max_hash_bytes < 0:
        raise ValueError("max_hash_bytes cannot be negative")
    items = []
    if not root.is_dir():
        return items
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        resolved = path.resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            continue
        if manifest is not None and resolved == manifest:
            continue
        size = path.stat().st_size
        item = {"path": path.relative_to(root).as_posix(), "size_bytes": size}
        if size <= max_hash_bytes:
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            item["sha256"] = digest.hexdigest()
            item["digest_status"] = "HASHED"
        else:
            item["sha256"] = None
            item["digest_status"] = "SIZE_ONLY_HASH_LIMIT"
        items.append(item)
    return items


class RunJournal:
    """Atomically persist the run state after every legal state transition."""

    def __init__(
        self,
        manifest_path: str | Path,
        manifest: dict,
        run_dir: str | Path,
    ) -> None:
        self.manifest_path = Path(manifest_path).expanduser().resolve()
        self.manifest = manifest
        self.run_dir = Path(run_dir).expanduser().resolve()
        self.steps: list[dict] = self.manifest.setdefault("steps", [])

    def save(self) -> None:
        validate_run_manifest(self.manifest)
        write_json(self.manifest_path, self.manifest, allow_nan=False)

    def _assert_new_step(self, name: str) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("step name must be a non-empty string")
        if any(record.get("step") == name for record in self.steps):
            raise ValueError(f"duplicate step name: {name}")
        if self.manifest.get("current_step") is not None:
            raise ValueError("cannot start or record another step while one is RUNNING")
        if self.manifest.get("status", "RUNNING") != "RUNNING":
            raise ValueError("cannot modify a finalized run journal")

    def start_step(self, name: str, command: Sequence[str], log_path: str | Path) -> dict:
        self._assert_new_step(name)
        if not command:
            raise ValueError("step command cannot be empty")
        relative_log = Path(log_path).as_posix()
        _safe_relative_path(relative_log, "step log")
        record = {
            "step": name,
            "status": "RUNNING",
            "started_utc": utc_now(),
            "command": [str(part) for part in command],
            "log": relative_log,
        }
        self.steps.append(record)
        self.manifest["current_step"] = name
        self.save()
        return record

    def finish_step(
        self,
        record: dict,
        *,
        status: str,
        started_monotonic: float,
        return_code: int | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        if record not in self.steps or record.get("status") != "RUNNING":
            raise ValueError("finish_step requires an active journal-owned step")
        if self.manifest.get("current_step") != record.get("step"):
            raise ValueError("finish_step record does not match current_step")
        if status not in {"COMPLETE", "FAILED", "INTERRUPTED"}:
            raise ValueError("step terminal status must be COMPLETE, FAILED or INTERRUPTED")
        record["status"] = status
        record["ended_utc"] = utc_now()
        record["duration_seconds"] = round(
            max(0.0, time.monotonic() - started_monotonic), 6
        )
        if return_code is not None:
            record["return_code"] = int(return_code)
        if error_type is not None:
            record["error_type"] = error_type
        if error_message is not None:
            record["error_message"] = str(error_message)
        if timeout_seconds is not None:
            record["timeout_seconds"] = float(timeout_seconds)
        self.manifest["current_step"] = None
        self.save()

    def record_completed(self, name: str, **details) -> dict:
        self._assert_new_step(name)
        now = utc_now()
        record = {
            "step": name,
            "status": "COMPLETE",
            "started_utc": now,
            "ended_utc": now,
            "duration_seconds": 0.0,
            **details,
        }
        self.steps.append(record)
        self.save()
        return record

    def skip_step(self, name: str, *, status: str, reason: str, **details) -> dict:
        self._assert_new_step(name)
        if not isinstance(status, str) or not status.startswith("SKIPPED"):
            raise ValueError("skipped step status must start with SKIPPED")
        record = {
            "step": name,
            "status": status,
            "recorded_utc": utc_now(),
            "reason": reason,
            **details,
        }
        self.steps.append(record)
        self.save()
        return record

    def finalize(
        self,
        status: str,
        *,
        error: dict | None = None,
        include_artifacts: bool = True,
    ) -> None:
        if self.manifest.get("current_step") is not None:
            raise ValueError("cannot finalize while a step is RUNNING")
        if not isinstance(status, str) or not status.strip() or status == "RUNNING":
            raise ValueError("final run status must be a non-empty terminal status")
        self.manifest["status"] = status
        self.manifest["completed_utc"] = utc_now()
        self.manifest["current_step"] = None
        if error is not None:
            self.manifest["error"] = error
        if include_artifacts:
            self.manifest["artifacts"] = artifact_inventory(
                self.run_dir, manifest_path=self.manifest_path
            )
        self.save()


def _stop_process_tree(process: subprocess.Popen, *, force: bool) -> None:
    """Stop a child and every process in its isolated process group."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        command = ["taskkill", "/PID", str(process.pid), "/T"]
        if force:
            command.append("/F")
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
        except ProcessLookupError:
            pass


def _terminate_process_tree(process: subprocess.Popen, grace_seconds: float = 5.0) -> None:
    if process.poll() is not None:
        return
    _stop_process_tree(process, force=False)
    try:
        process.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        _stop_process_tree(process, force=True)
        process.wait()


def execute_step(
    name: str,
    command: Sequence[str],
    run_dir: str | Path,
    journal: RunJournal,
    *,
    timeout_seconds: float,
    cwd: str | Path,
    env: Mapping[str, str],
) -> dict:
    """Run one child process with streamed logs, a deadline and process-tree cleanup."""
    if not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")
    if not command:
        raise ValueError("command cannot be empty")

    root = Path(run_dir).expanduser().resolve()
    log_dir = root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{name}.log"
    try:
        log_relative = log_path.relative_to(root).as_posix()
    except ValueError as exc:
        raise ValueError("log path must remain inside the run directory") from exc

    started = time.monotonic()
    record = journal.start_step(name, command, log_relative)
    process: subprocess.Popen | None = None
    try:
        with log_path.open("w", encoding="utf-8", errors="replace") as log:
            log.write("COMMAND: " + repr([str(part) for part in command]) + "\n\n")
            log.flush()
            popen_options = (
                {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
                if os.name == "nt" else {"start_new_session": True}
            )
            process = subprocess.Popen(
                [str(part) for part in command],
                cwd=Path(cwd),
                env=dict(env),
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
                **popen_options,
            )
            try:
                return_code = process.wait(timeout=float(timeout_seconds))
            except subprocess.TimeoutExpired as exc:
                _terminate_process_tree(process)
                return_code = process.returncode
                message = f"step exceeded timeout of {timeout_seconds:.3f} seconds"
                log.write("\n\n" + message + "\n")
                log.flush()
                journal.finish_step(
                    record,
                    status="FAILED",
                    started_monotonic=started,
                    return_code=return_code,
                    error_type="StepTimeout",
                    error_message=message,
                    timeout_seconds=float(timeout_seconds),
                )
                raise RunStepError(
                    f"{name} timed out after {timeout_seconds:.3f} seconds"
                ) from exc
            except KeyboardInterrupt:
                _terminate_process_tree(process)
                journal.finish_step(
                    record,
                    status="INTERRUPTED",
                    started_monotonic=started,
                    return_code=process.returncode,
                    error_type="KeyboardInterrupt",
                    error_message="run interrupted by user",
                )
                raise

        if return_code == 0:
            journal.finish_step(
                record, status="COMPLETE", started_monotonic=started, return_code=0
            )
            return record

        journal.finish_step(
            record,
            status="FAILED",
            started_monotonic=started,
            return_code=return_code,
            error_type="SubprocessExit",
            error_message=f"child process exited with code {return_code}",
        )
        raise RunStepError(f"{name} failed with exit code {return_code}; see {log_path}")
    except KeyboardInterrupt:
        raise
    except RunStepError:
        raise
    except Exception as exc:
        if process is not None and process.poll() is None:
            _terminate_process_tree(process)
        if record.get("status") == "RUNNING":
            try:
                with log_path.open("a", encoding="utf-8", errors="replace") as log:
                    log.write(f"\n\nRunner error: {type(exc).__name__}: {exc}\n")
            except OSError:
                pass
            journal.finish_step(
                record,
                status="FAILED",
                started_monotonic=started,
                return_code=process.returncode if process is not None else None,
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
        raise RunStepError(f"{name} could not complete: {exc}") from exc
