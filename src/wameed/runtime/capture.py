"""Durable bounded capture queue with retries and lifecycle-safe shutdown."""
from __future__ import annotations

import json
import math
import os
import queue
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..hardware.camera import CameraAdapter, CameraDisconnected, CaptureFrame


class RuntimeStateError(RuntimeError):
    """Invalid runtime lifecycle operation."""


class BackpressureError(RuntimeError):
    """Queue rejected a capture after its source was durably retained."""

    def __init__(self, capture_id: str, source_path: Path, status: str):
        self.capture_id = capture_id
        self.source_path = source_path
        self.status = status
        super().__init__(f"capture {capture_id} persisted but not queued ({status}): {source_path}")


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded exponential retry policy; max_attempts includes the first try."""

    max_attempts: int = 3
    initial_backoff_s: float = 0.10
    multiplier: float = 2.0
    maximum_backoff_s: float = 2.0
    retryable_exceptions: tuple[type[BaseException], ...] = (TimeoutError, ConnectionError)

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        values = (self.initial_backoff_s, self.multiplier, self.maximum_backoff_s)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("retry timing values must be finite")
        if self.initial_backoff_s < 0 or self.maximum_backoff_s < 0 or self.multiplier < 1:
            raise ValueError("retry backoff values must be non-negative and multiplier >= 1")
        if not isinstance(self.retryable_exceptions, tuple) or any(
            not isinstance(item, type) or not issubclass(item, BaseException)
            for item in self.retryable_exceptions
        ):
            raise ValueError("retryable_exceptions must be a tuple of exception classes")

    def delay_before_attempt(self, next_attempt: int) -> float:
        if next_attempt < 2:
            return 0.0
        delay = self.initial_backoff_s * self.multiplier ** (next_attempt - 2)
        return min(delay, self.maximum_backoff_s)


@dataclass
class _Job:
    frame: CaptureFrame
    capture_dir: Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: object) -> None:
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

    Source PNG and metadata persistence precede queue admission. Submission
    reservations stay active through persistence and admission so shutdown
    cannot enqueue worker sentinels ahead of an in-flight capture.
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
        processor_retry: RetryPolicy | None = None,
        capture_retry: RetryPolicy | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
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
        self.processor_retry = processor_retry or RetryPolicy()
        self.capture_retry = capture_retry or RetryPolicy(
            retryable_exceptions=(CameraDisconnected,)
        )
        self._sleep = sleep_fn
        self._queue: queue.Queue[_Job | None] = queue.Queue(maxsize=queue_capacity)
        self._worker_count = worker_count
        self._workers: list[threading.Thread] = []
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._event_lock = threading.Lock()
        self._pending = 0
        self._active_submissions = 0
        self._started = False
        self._accepting = False
        self._stopping = False
        self._stopped = False
        self._event_errors: list[str] = []
        self._worker_errors: list[str] = []
        self._events = self.output_dir / "events.jsonl"

    def _event(self, capture_id: str | None, event: str, **details) -> None:
        record = {
            "timestamp_utc": _now(),
            "capture_id": capture_id,
            "event": event,
            **details,
        }
        try:
            with self._event_lock:
                with self._events.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(record, sort_keys=True, allow_nan=False) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
        except Exception as exc:
            with self._lock:
                self._event_errors.append(f"{type(exc).__name__}: {exc}")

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
                "capture_id": capture_id,
                "status": "ACQUIRED",
                "updated_utc": _now(),
            })
            self._event(capture_id, "ACQUIRED", source_id=frame.metadata.source_id)
        except Exception:
            if temporary.exists():
                temporary.unlink()
            raise
        return capture_dir

    def _status(self, capture_dir: Path, status: str, **details) -> bool:
        try:
            _write_json(capture_dir / "status.json", {
                "capture_id": capture_dir.name,
                "status": status,
                "updated_utc": _now(),
                **details,
            })
        except Exception as exc:
            with self._lock:
                self._worker_errors.append(
                    f"{capture_dir.name} status persistence: {type(exc).__name__}: {exc}"
                )
            self._event(capture_dir.name, "STATUS_PERSISTENCE_ERROR", error=str(exc))
            return False
        try:
            self._event(capture_dir.name, status, **details)
        except Exception as exc:
            with self._lock:
                self._worker_errors.append(
                    f"{capture_dir.name} event persistence: {type(exc).__name__}: {exc}"
                )
        return True

    def _reserve_submission(self) -> None:
        with self._condition:
            if not self._started or not self._accepting or self._stopped:
                raise RuntimeStateError("runtime is not accepting captures")
            self._active_submissions += 1

    def _release_submission(self) -> None:
        with self._condition:
            self._active_submissions -= 1
            self._condition.notify_all()

    def start(self) -> None:
        with self._condition:
            if self._started or self._stopping or self._stopped:
                raise RuntimeStateError("runtime can only be started once")
            self.adapter.open()
            if not self.adapter.is_connected():
                self.adapter.close()
                raise RuntimeStateError("camera adapter did not connect")
            try:
                for index in range(self._worker_count):
                    worker = threading.Thread(
                        target=self._work,
                        name=f"wameed-capture-{index}",
                        daemon=True,
                    )
                    worker.start()
                    self._workers.append(worker)
            except Exception:
                self.adapter.close()
                raise
            self._started = True
            self._accepting = True
        self._event(None, "RUNTIME_STARTED", workers=self._worker_count)

    def _admit_reserved_frame(self, frame: CaptureFrame, timeout: float | None) -> str:
        if timeout is not None and (not math.isfinite(timeout) or timeout < 0):
            raise ValueError("queue timeout must be finite and non-negative")
        capture_dir = self._persist(frame)
        job = _Job(frame, capture_dir)
        with self._condition:
            self._pending += 1
        try:
            # Never hold the lifecycle condition while waiting for queue space:
            # workers need that condition to finish the current job and admit
            # the next one, otherwise block mode can deadlock.
            if self.full_policy == "block":
                self._queue.put(job, block=True, timeout=timeout)
            else:
                self._queue.put_nowait(job)
        except queue.Full as exc:
            with self._condition:
                self._pending -= 1
                self._condition.notify_all()
            status = (
                "BACKPRESSURE_TIMEOUT" if self.full_policy == "block"
                else "BACKPRESSURE_REJECTED"
            )
            self._status(
                capture_dir,
                status,
                source_retained=True,
                queue_capacity=self._queue.maxsize,
                reason="processing queue remained full",
            )
            raise BackpressureError(
                capture_dir.name, capture_dir / "source.png", status
            ) from exc
        self._event(capture_dir.name, "QUEUED", queue_depth=self._queue.qsize())
        return capture_dir.name

    def submit_frame(self, frame: CaptureFrame, *, timeout: float | None = None) -> str:
        self._reserve_submission()
        try:
            return self._admit_reserved_frame(frame, timeout)
        finally:
            self._release_submission()

    def _reopen_adapter(self) -> None:
        try:
            self.adapter.close()
        finally:
            self.adapter.open()
        if not self.adapter.is_connected():
            raise CameraDisconnected("camera adapter did not reconnect")

    def _capture_with_retries(self) -> CaptureFrame:
        last_error: BaseException | None = None
        for attempt in range(1, self.capture_retry.max_attempts + 1):
            try:
                return self.adapter.capture()
            except self.capture_retry.retryable_exceptions as exc:
                last_error = exc
                if attempt >= self.capture_retry.max_attempts:
                    break
                delay = self.capture_retry.delay_before_attempt(attempt + 1)
                self._event(
                    None,
                    "CAMERA_CAPTURE_RETRY",
                    attempt=attempt,
                    next_attempt=attempt + 1,
                    delay_seconds=delay,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
                if delay:
                    self._sleep(delay)
                try:
                    self._reopen_adapter()
                except Exception as reconnect_exc:
                    last_error = reconnect_exc
                    self._event(
                        None,
                        "CAMERA_RECONNECT_FAILED",
                        attempt=attempt,
                        error_type=type(reconnect_exc).__name__,
                        error=str(reconnect_exc),
                    )
        if last_error is not None:
            raise last_error
        raise RuntimeStateError("capture retry loop ended without a frame or exception")

    def capture_once(self, *, timeout: float | None = None) -> str:
        self._reserve_submission()
        try:
            frame = self._capture_with_retries()
            return self._admit_reserved_frame(frame, timeout)
        finally:
            self._release_submission()

    @staticmethod
    def _json_result(value: object) -> object:
        if hasattr(value, "to_dict") and callable(value.to_dict):
            value = value.to_dict()
        elif hasattr(value, "__dataclass_fields__"):
            from dataclasses import asdict
            value = asdict(value)
        json.dumps(value, allow_nan=False)
        return value

    def _process_job(self, job: _Job) -> None:
        self._status(job.capture_dir, "PROCESSING", attempt=1)
        last_error: BaseException | None = None
        attempts = 0
        for attempt in range(1, self.processor_retry.max_attempts + 1):
            attempts = attempt
            try:
                result = self._json_result(self.processor(job.frame, job.capture_dir))
                _write_json(job.capture_dir / "result.json", result)
                self._status(
                    job.capture_dir,
                    "COMPLETE",
                    attempts=attempt,
                    retry_count=attempt - 1,
                )
                return
            except self.processor_retry.retryable_exceptions as exc:
                last_error = exc
                if attempt >= self.processor_retry.max_attempts:
                    break
                delay = self.processor_retry.delay_before_attempt(attempt + 1)
                self._status(
                    job.capture_dir,
                    "PROCESSOR_RETRYING",
                    attempt=attempt,
                    next_attempt=attempt + 1,
                    delay_seconds=delay,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
                if delay:
                    self._sleep(delay)
            except Exception as exc:
                last_error = exc
                break

        error = {
            "error_type": type(last_error).__name__ if last_error else "UnknownError",
            "message": str(last_error) if last_error else "processor did not return a result",
            "attempts": attempts,
            "retry_count": max(0, attempts - 1),
        }
        try:
            _write_json(job.capture_dir / "error.json", error)
        except Exception as exc:
            with self._lock:
                self._worker_errors.append(
                    f"{job.capture_dir.name} error persistence: {type(exc).__name__}: {exc}"
                )
        self._status(job.capture_dir, "FAILED", **error)

    def _work(self) -> None:
        while True:
            job = self._queue.get()
            try:
                if job is None:
                    return
                try:
                    self._process_job(job)
                except Exception as exc:
                    with self._lock:
                        self._worker_errors.append(
                            f"{job.capture_dir.name} worker: {type(exc).__name__}: {exc}"
                        )
                    self._status(
                        job.capture_dir,
                        "FAILED",
                        error_type=type(exc).__name__,
                        message=str(exc),
                    )
                finally:
                    with self._condition:
                        self._pending -= 1
                        self._condition.notify_all()
            finally:
                self._queue.task_done()

    def wait_until_idle(self, timeout: float | None = None) -> bool:
        with self._condition:
            return self._condition.wait_for(
                lambda: self._pending == 0 and self._active_submissions == 0,
                timeout=timeout,
            )

    def stop(self, *, drain: bool = True) -> None:
        if not drain:
            raise ValueError("non-draining shutdown is disabled")
        with self._condition:
            if not self._started or self._stopped:
                return
            if self._stopping:
                self._condition.wait_for(lambda: self._stopped)
                return
            self._stopping = True
            self._accepting = False
            self._condition.wait_for(lambda: self._active_submissions == 0)

        try:
            self._queue.join()
            for _ in self._workers:
                self._queue.put(None)
            self._queue.join()
            for worker in self._workers:
                worker.join()
        finally:
            try:
                self.adapter.close()
            finally:
                with self._condition:
                    self._stopped = True
                    self._stopping = False
                    self._condition.notify_all()
        self._event(
            None,
            "RUNTIME_STOPPED",
            pending_jobs=self._pending,
            event_errors=len(self._event_errors),
            worker_errors=len(self._worker_errors),
        )

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "started": self._started,
                "accepting": self._accepting,
                "stopping": self._stopping,
                "stopped": self._stopped,
                "pending_jobs": self._pending,
                "active_submissions": self._active_submissions,
                "queue_depth": self._queue.qsize(),
                "queue_capacity": self._queue.maxsize,
                "full_policy": self.full_policy,
                "event_error_count": len(self._event_errors),
                "worker_error_count": len(self._worker_errors),
                "worker_errors": list(self._worker_errors),
            }
