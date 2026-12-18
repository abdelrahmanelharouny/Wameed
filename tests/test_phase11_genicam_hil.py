from __future__ import annotations

import os

import pytest

from wameed.hardware import GenICamCameraAdapter
from wameed.runtime import CaptureRuntime


def test_genicam_hardware_in_the_loop_capture(tmp_path):
    cti = os.environ.get("WAMEED_GENICAM_CTI")
    serial = os.environ.get("WAMEED_GENICAM_SERIAL")
    if not cti or not serial:
        pytest.skip("configure CTI and serial on a hardware-enabled runner")
    camera = GenICamCameraAdapter(cti, serial, timeout_ms=5000)
    runtime = CaptureRuntime(
        camera,
        lambda frame, folder: {
            "width": frame.metadata.width,
            "height": frame.metadata.height,
            "pixel_format": frame.metadata.pixel_format,
            "source_file": (folder / "source.png").is_file(),
        },
        tmp_path / "genicam-hil",
        queue_capacity=2,
    )
    runtime.start()
    try:
        capture_id = runtime.capture_once(timeout=5)
        assert runtime.wait_until_idle(timeout=30)
        assert runtime.snapshot()["worker_error_count"] == 0
        assert (tmp_path / "genicam-hil" / capture_id / "source.png").is_file()
    finally:
        runtime.stop()
