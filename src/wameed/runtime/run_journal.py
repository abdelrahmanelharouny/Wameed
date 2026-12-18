"""Crash-tolerant run journal and bounded subprocess execution."""
from __future__ import annotations

import hashlib
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping, Sequence

from ..common import write_json


class RunStepError(RuntimeError):
    """Raised when a pipeline step exits unsuccessfully or exceeds its deadline."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    """Atomically persist the run state after every state transition."""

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
        write_json(self.manifest_path, self.manifest, allow_nan=False)

    def start_step(self, name: str, command: Sequence[str], log_path: str | Path) -> dict:
        record = {
            "step": name,
            "status": "RUNNING",
            "started_utc": utc_now(),
            "command": [str(part) for part in command],
            "log": Path(log_path).as_posix(),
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
        if not status.startswith("SKIPPED"):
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
    """Run one child process with streamed logs, a deadline and durable status."""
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
            process = subprocess.Popen(
                [str(part) for part in command],
                cwd=Path(cwd),
                env=dict(env),
                stdout=log,
                stderr=subprocess.STDOUT,
                text=True,
            )
            try:
                return_code = process.wait(timeout=float(timeout_seconds))
            except subprocess.TimeoutExpired as exc:
                process.kill()
                return_code = process.wait()
                message = f"step exceeded timeout of {timeout_seconds:.3f} seconds"
                log.write("\n\n" + message + "\n")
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
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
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
            process.kill()
            process.wait()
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
