"""Durable bounded capture queue with explicit backpressure and persistence."""
from __future__ import annotations

import json
import os
import queue
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..hardware.camera import CameraAdapter, CaptureFrame


class RuntimeStateError(RuntimeError):
    """Invalid runtime lifecycle operation."""


class BackpressureError(RuntimeError):
    """Queue rejected a capture after its source was durably retained."""

    def __init__(self, capture_id: str, source_path: Path):
        self.capture_id = capture_id
        self.source_path = source_path
        super().__init__(f"capture {capture_id} persisted but not queued: {source_path}")


@dataclass
class _Job:
    frame: CaptureFrame
    capture_dir: Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _safe_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("capture_id must use only letters, digits, underscore or hyphen")
    return value


class CaptureRuntime:
    """Run camera frames through a bounded worker queue.

    Processor signature: processor(frame, capture_dir) -> JSON-compatible result.
    Source images and metadata are written before a job is admitted to the queue.
    """

    def __init__(
        self,
        adapter: CameraAdapter,
        processor: Callable[[CaptureFrame, Path], object],
        output_dir: str | Path,
        *,
        queue_capacity: int = 8,
        worker_count: int = 1,
        full_policy: str = "block",
    ) -> None:
        if queue_capacity < 1 or worker_count < 1:
            raise ValueError("queue_capacity and worker_count must be positive")
        if full_policy not in {"block", "reject"}:
            raise ValueError("full_policy must be block or reject")
        self.adapter = adapter
        self.processor = processor
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.full_policy = full_policy
        self._queue: queue.Queue[_Job | None] = queue.Queue(maxsize=queue_capacity)
        self._worker_count = worker_count
        self._workers: list[threading.Thread] = []
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._event_lock = threading.Lock()
        self._pending = 0
        self._started = False
        self._accepting = False
        self._stopped = False
        self._events = self.output_dir / "events.jsonl"

    def _event(self, capture_id: str | None, event: str, **details) -> None:
        record = {
            "timestamp_utc": _now(),
            "capture_id": capture_id,
            "event": event,
            **details,
        }
        with self._event_lock:
            with self._events.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")
                stream.flush()
                os.fsync(stream.fileno())

    def _persist(self, frame: CaptureFrame) -> Path:
        capture_id = _safe_id(frame.metadata.capture_id)
        capture_dir = self.output_dir / capture_id
        capture_dir.mkdir(parents=False, exist_ok=False)
        temporary = capture_dir / "source.tmp"
        try:
            frame.image.save(temporary, format="PNG")
            os.replace(temporary, capture_dir / "source.png")
            _write_json(capture_dir / "capture.json", frame.metadata.to_dict())
            _write_json(capture_dir / "status.json", {
                "capture_id": capture_id, "status": "ACQUIRED", "updated_utc": _now()
            })
            self._event(capture_id, "ACQUIRED", source_id=frame.metadata.source_id)
        except Exception:
            if temporary.exists():
                temporary.unlink()
            raise
        return capture_dir

    def _status(self, capture_dir: Path, status: str, **details) -> None:
        _write_json(capture_dir / "status.json", {
            "capture_id": capture_dir.name,
            "status": status,
            "updated_utc": _now(),
            **details,
        })
        self._event(capture_dir.name, status, **details)

    def start(self) -> None:
        with self._lock:
            if self._started or self._stopped:
                raise RuntimeStateError("runtime can only be started once")
            self.adapter.open()
            if not self.adapter.is_connected():
                self.adapter.close()
                raise RuntimeStateError("camera adapter did not connect")
            self._started = True
            self._accepting = True
            for index in range(self._worker_count):
                worker = threading.Thread(
                    target=self._work,
                    name=f"wameed-capture-{index}",
                    daemon=True,
                )
                worker.start()
                self._workers.append(worker)
        self._event(None, "RUNTIME_STARTED", workers=self._worker_count)

    def submit_frame(self, frame: CaptureFrame, *, timeout: float | None = None) -> str:
        with self._lock:
            if not self._started or not self._accepting or self._stopped:
                raise RuntimeStateError("runtime is not accepting captures")
        capture_dir = self._persist(frame)
        job = _Job(frame, capture_dir)
        with self._condition:
            self._pending += 1
            try:
                if self.full_policy == "block":
                    self._queue.put(job, block=True, timeout=timeout)
                else:
                    self._queue.put_nowait(job)
            except queue.Full as exc:
                self._pending -= 1
                self._condition.notify_all()
                self._status(
                    capture_dir,
                    "BACKPRESSURE_REJECTED",
                    source_retained=True,
                    reason="processing queue is full",
                )
                raise BackpressureError(capture_dir.name, capture_dir / "source.png") from exc
        self._event(capture_dir.name, "QUEUED", queue_depth=self._queue.qsize())
        return capture_dir.name

    def capture_once(self, *, timeout: float | None = None) -> str:
        with self._lock:
            if not self._started or not self._accepting or self._stopped:
                raise RuntimeStateError("runtime is not accepting captures")
        return self.submit_frame(self.adapter.capture(), timeout=timeout)

    @staticmethod
    def _json_result(value: object) -> object:
        if hasattr(value, "to_dict") and callable(value.to_dict):
            value = value.to_dict()
        elif hasattr(value, "__dataclass_fields__"):
            from dataclasses import asdict
            value = asdict(value)
        json.dumps(value, allow_nan=False)
        return value

    def _work(self) -> None:
        while True:
            job = self._queue.get()
            try:
                if job is None:
                    return
                self._status(job.capture_dir, "PROCESSING")
                try:
                    result = self._json_result(self.processor(job.frame, job.capture_dir))
                    _write_json(job.capture_dir / "result.json", result)
                    self._status(job.capture_dir, "COMPLETE")
                except Exception as exc:
                    error = {"error_type": type(exc).__name__, "message": str(exc)}
                    _write_json(job.capture_dir / "error.json", error)
                    self._status(job.capture_dir, "FAILED", **error)
                finally:
                    with self._condition:
                        self._pending -= 1
                        self._condition.notify_all()
            finally:
                self._queue.task_done()

    def wait_until_idle(self, timeout: float | None = None) -> bool:
        with self._condition:
            return self._condition.wait_for(lambda: self._pending == 0, timeout=timeout)

    def stop(self, *, drain: bool = True) -> None:
        with self._lock:
            if not self._started or self._stopped:
                return
            self._accepting = False
        if not drain:
            raise ValueError("non-draining shutdown is disabled")
        self._queue.join()
        for _ in self._workers:
            self._queue.put(None)
        self._queue.join()
        for worker in self._workers:
            worker.join()
        self.adapter.close()
        with self._lock:
            self._stopped = True
        self._event(None, "RUNTIME_STOPPED", pending_jobs=self._pending)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "started": self._started,
                "accepting": self._accepting,
                "stopped": self._stopped,
                "pending_jobs": self._pending,
                "queue_depth": self._queue.qsize(),
                "queue_capacity": self._queue.maxsize,
                "full_policy": self.full_policy,
            }
