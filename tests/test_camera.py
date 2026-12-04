"""Camera abstraction tests: mock determinism, failure simulation, file mode."""
from __future__ import annotations

import pytest
from PIL import Image

from wameed.hardware.camera import (
    CameraDisconnected,
    FileImageSource,
    MockCamera,
    SourceExhausted,
)


def test_mock_camera_requires_open():
    cam = MockCamera()
    with pytest.raises(CameraDisconnected):
        cam.capture()


def test_mock_camera_deterministic_frames():
    a, b = MockCamera(seed=9), MockCamera(seed=9)
    a.open(), b.open()
    fa, fb = a.capture(), b.capture()
    assert list(fa.image.getdata()) == list(fb.image.getdata())
    assert fa.metadata.width == 300 and fa.metadata.height == 300
    assert fa.metadata.pixel_format == "MONO8"


def test_capture_ids_unique_and_state_transitions():
    cam = MockCamera(seed=1)
    cam.open()
    assert cam.is_connected()
    ids = {cam.capture().metadata.capture_id for _ in range(5)}
    assert len(ids) == 5
    cam.close()
    assert not cam.is_connected()


def test_dark_region_is_dark():
    cam = MockCamera(seed=2, dark_region=(50, 50, 150, 150))
    cam.open()
    frame = cam.capture()
    px = frame.image.getpixel((100, 100))
    assert px <= 40  # inside injected low-emission region


def test_fail_after_simulates_disconnect():
    cam = MockCamera(seed=3, fail_after=2)
    cam.open()
    cam.capture()
    cam.capture()
    with pytest.raises(CameraDisconnected, match="disconnect"):
        cam.capture()
    assert not cam.is_connected()


def test_file_source_streams_and_exhausts(tmp_path):
    p1 = tmp_path / "one.png"
    p2 = tmp_path / "two.png"
    Image.new("L", (10, 10), 7).save(p1)
    Image.new("L", (12, 14), 9).save(p2)
    src = FileImageSource([p1, p2])
    src.open()
    f1, f2 = src.capture(), src.capture()
    assert (f1.metadata.width, f1.metadata.height) == (10, 10)
    assert f2.metadata.native_path == str(p2)
    with pytest.raises(SourceExhausted):
        src.capture()


def test_file_source_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        FileImageSource([tmp_path / "ghost.png"])
