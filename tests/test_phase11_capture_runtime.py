from __future__ import annotations

import json
import threading

import pytest

from wameed.hardware.camera import MockCamera
from wameed.runtime import BackpressureError, CaptureRuntime, RuntimeStateError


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
        release.wait(timeout=5)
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


def test_processor_failure_is_persisted(tmp_path):
    runtime = CaptureRuntime(
        MockCamera(seed=4),
        lambda frame, folder: (_ for _ in ()).throw(RuntimeError("injected failure")),
        tmp_path / "runtime",
    )
    runtime.start()
    capture_id = runtime.capture_once()
    assert runtime.wait_until_idle(timeout=5)
    runtime.stop()
    assert _status(tmp_path / "runtime", capture_id)["status"] == "FAILED"
    error = json.loads(
        (tmp_path / "runtime" / capture_id / "error.json").read_text(encoding="utf-8")
    )
    assert error["message"] == "injected failure"


def test_runtime_rejects_invalid_lifecycle(tmp_path):
    runtime = CaptureRuntime(MockCamera(), lambda frame, folder: {}, tmp_path / "runtime")
    with pytest.raises(RuntimeStateError, match="only be started once"):
        runtime.start()
        runtime.start()
