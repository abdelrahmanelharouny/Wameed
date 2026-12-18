from __future__ import annotations

import json
import threading
from pathlib import Path
import time

import pytest

from wameed.hardware.camera import CameraDisconnected, CameraState, MockCamera
from wameed.runtime import (
    BackpressureError,
    CaptureRuntime,
    RetryPolicy,
    RuntimeStateError,
)


def _status(root, capture_id):
    return json.loads((root / capture_id / "status.json").read_text(encoding="utf-8"))


def test_runtime_persists_capture_and_result(tmp_path):
    camera = MockCamera(seed=9)
    root = tmp_path / "runtime"
    runtime = CaptureRuntime(
        camera,
        lambda frame, folder: {
            "capture_id": frame.metadata.capture_id,
            "source_exists": (folder / "source.png").is_file(),
        },
        root,
        queue_capacity=2,
    )
    runtime.start()
    capture_id = runtime.capture_once()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    assert _status(root, capture_id)["status"] == "COMPLETE"
    result = json.loads((root / capture_id / "result.json").read_text(encoding="utf-8"))
    assert result["source_exists"] is True
    assert (root / capture_id / "capture.json").is_file()
    assert not camera.is_connected()


def test_reject_policy_retains_full_queue_capture(tmp_path):
    entered = threading.Event()
    release = threading.Event()

    def processor(frame, folder):
        entered.set()
        assert release.wait(timeout=5)
        return {"ok": True}

    root = tmp_path / "runtime"
    runtime = CaptureRuntime(
        MockCamera(seed=2), processor, root, queue_capacity=1, full_policy="reject"
    )
    runtime.start()
    first = runtime.capture_once()
    assert entered.wait(timeout=5)
    second = runtime.capture_once()
    with pytest.raises(BackpressureError) as caught:
        runtime.capture_once()
    rejected = caught.value.capture_id
    assert (root / rejected / "source.png").is_file()
    assert _status(root, rejected)["status"] == "BACKPRESSURE_REJECTED"
    release.set()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    assert _status(root, first)["status"] == "COMPLETE"
    assert _status(root, second)["status"] == "COMPLETE"
    assert "BACKPRESSURE_REJECTED" in (root / "events.jsonl").read_text()


def test_block_policy_timeout_is_distinct_and_source_is_retained(tmp_path):
    entered = threading.Event()
    release = threading.Event()

    def processor(frame, folder):
        entered.set()
        assert release.wait(timeout=5)
        return {"ok": True}

    root = tmp_path / "runtime"
    runtime = CaptureRuntime(
        MockCamera(seed=3), processor, root, queue_capacity=1, full_policy="block"
    )
    runtime.start()
    runtime.capture_once()
    assert entered.wait(timeout=5)
    runtime.capture_once()
    with pytest.raises(BackpressureError) as caught:
        runtime.capture_once(timeout=0.01)
    assert caught.value.status == "BACKPRESSURE_TIMEOUT"
    assert (root / caught.value.capture_id / "source.png").is_file()
    assert _status(root, caught.value.capture_id)["status"] == "BACKPRESSURE_TIMEOUT"
    release.set()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()


def test_block_policy_does_not_deadlock_worker_when_queue_is_full(tmp_path):
    first_started = threading.Event()
    third_put_entered = threading.Event()
    release_first = threading.Event()
    calls = 0

    def processor(frame, folder):
        nonlocal calls
        calls += 1
        if calls == 1:
            first_started.set()
            assert release_first.wait(timeout=5)
        return {"sequence": calls}

    root = tmp_path / "runtime"
    runtime = CaptureRuntime(
        MockCamera(seed=33), processor, root, queue_capacity=1, full_policy="block"
    )
    runtime.start()
    first = runtime.capture_once()
    assert first_started.wait(timeout=5)
    second = runtime.capture_once()
    original_put = runtime._queue.put

    def observed_put(item, *args, **kwargs):
        if item is not None:
            third_put_entered.set()
        return original_put(item, *args, **kwargs)

    runtime._queue.put = observed_put
    submitted = {}
    errors = []

    def submit_third():
        try:
            submitted["capture_id"] = runtime.capture_once(timeout=3)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=submit_third)
    thread.start()
    assert third_put_entered.wait(timeout=5)
    time.sleep(0.05)
    release_first.set()
    thread.join(timeout=5)
    assert not thread.is_alive(), "submission deadlocked while worker freed queue capacity"
    assert not errors
    third = submitted["capture_id"]
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    for capture_id in (first, second, third):
        assert _status(root, capture_id)["status"] == "COMPLETE"


def test_processor_retries_transient_failure_then_completes(tmp_path):
    attempts = 0

    def processor(frame, folder):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise TimeoutError("temporary processor timeout")
        return {"attempts": attempts}

    retry = RetryPolicy(
        max_attempts=3,
        initial_backoff_s=0.01,
        retryable_exceptions=(TimeoutError,),
    )
    runtime = CaptureRuntime(
        MockCamera(seed=4), processor, tmp_path / "runtime",
        processor_retry=retry, sleep_fn=lambda _: None,
    )
    runtime.start()
    capture_id = runtime.capture_once()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    status = _status(tmp_path / "runtime", capture_id)
    assert status["status"] == "COMPLETE"
    assert status["attempts"] == 2
    assert status["retry_count"] == 1


def test_processor_retry_exhaustion_is_terminal_and_recorded(tmp_path):
    retry = RetryPolicy(
        max_attempts=2,
        initial_backoff_s=0,
        retryable_exceptions=(TimeoutError,),
    )
    runtime = CaptureRuntime(
        MockCamera(seed=5),
        lambda frame, folder: (_ for _ in ()).throw(TimeoutError("persistent")),
        tmp_path / "runtime",
        processor_retry=retry,
    )
    runtime.start()
    capture_id = runtime.capture_once()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    assert _status(tmp_path / "runtime", capture_id)["status"] == "FAILED"
    error = json.loads(
        (tmp_path / "runtime" / capture_id / "error.json").read_text(encoding="utf-8")
    )
    assert error["error_type"] == "TimeoutError"
    assert error["attempts"] == 2


class _ReconnectOnceCamera(MockCamera):
    def __init__(self):
        super().__init__(seed=6)
        self.fail_once = True

    def capture(self):
        if self.fail_once:
            self.fail_once = False
            self._state = CameraState.ERROR
            raise CameraDisconnected("injected disconnect")
        return super().capture()


def test_capture_retries_camera_disconnect_and_reopens_adapter(tmp_path):
    camera = _ReconnectOnceCamera()
    policy = RetryPolicy(
        max_attempts=2,
        initial_backoff_s=0,
        retryable_exceptions=(CameraDisconnected,),
    )
    runtime = CaptureRuntime(
        camera,
        lambda frame, folder: {"pixel_format": frame.metadata.pixel_format},
        tmp_path / "runtime",
        capture_retry=policy,
    )
    runtime.start()
    capture_id = runtime.capture_once()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    assert _status(tmp_path / "runtime", capture_id)["status"] == "COMPLETE"
    assert not camera.is_connected()


def test_runtime_survives_status_event_log_write_failure(tmp_path, monkeypatch):
    runtime = CaptureRuntime(
        MockCamera(seed=7), lambda frame, folder: {"ok": True}, tmp_path / "runtime"
    )
    runtime.start()
    original_open = Path.open
    event_path = (tmp_path / "runtime" / "events.jsonl").resolve()

    def failing_event_open(path, *args, **kwargs):
        if path.resolve() == event_path:
            raise OSError("injected event-log disk failure")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", failing_event_open)
    capture_id = runtime.capture_once()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    assert _status(tmp_path / "runtime", capture_id)["status"] == "COMPLETE"
    assert runtime.snapshot()["event_error_count"] >= 1


def test_runtime_lifecycle_and_shutdown_contract(tmp_path):
    runtime = CaptureRuntime(MockCamera(), lambda frame, folder: {}, tmp_path / "runtime")
    with pytest.raises(RuntimeStateError, match="only be started once"):
        runtime.start()
        runtime.start()
    with pytest.raises(ValueError, match="non-draining"):
        runtime.stop(drain=False)


def test_runtime_rejects_capture_after_stop(tmp_path):
    runtime = CaptureRuntime(MockCamera(), lambda frame, folder: {}, tmp_path / "runtime")
    runtime.start()
    runtime.stop()
    with pytest.raises(RuntimeStateError, match="not accepting"):
        runtime.capture_once()
