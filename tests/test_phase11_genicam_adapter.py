from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from wameed.hardware import (
    CameraDisconnected,
    CameraError,
    GenICamCameraAdapter,
    UnsupportedPixelFormat,
)


class _FakeBuffer:
    def __init__(self, component):
        self.payload = SimpleNamespace(components=[component])
        self.released = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.released = True
        return False


class _FakeAcquirer:
    def __init__(self, component):
        self.buffer = _FakeBuffer(component)
        self.started = False
        self.stopped = False
        self.destroyed = False
        self.fetch_timeout = None
        self.start_error = None
        self.stop_error = None
        self.destroy_error = None
        self.remote_device = SimpleNamespace(node_map=SimpleNamespace(
            ExposureTime=SimpleNamespace(value=2500.0),
            Gain=SimpleNamespace(value=3.0),
        ))

    def start(self):
        self.started = True
        if self.start_error is not None:
            raise self.start_error

    def stop(self):
        self.stopped = True
        if self.stop_error is not None:
            raise self.stop_error

    def destroy(self):
        self.destroyed = True
        if self.destroy_error is not None:
            raise self.destroy_error

    def fetch(self, timeout=None):
        self.fetch_timeout = timeout
        return self.buffer


class _FakeHarvester:
    last_instance = None

    def __init__(self, component, serial="CAM-001"):
        self.component = component
        self.device_info_list = [SimpleNamespace(serial_number=serial)]
        self.added_files = []
        self.updated = False
        self.created_with = None
        self.acquirer = _FakeAcquirer(component)
        self.reset_called = False
        self.reset_error = None
        _FakeHarvester.last_instance = self

    def add_file(self, path):
        self.added_files.append(path)

    def update(self):
        self.updated = True

    def create(self, selector):
        self.created_with = selector
        return self.acquirer

    def reset(self):
        self.reset_called = True
        if self.reset_error is not None:
            raise self.reset_error


def _install_fake_harvester(
    monkeypatch,
    component,
    serial="CAM-001",
    *,
    fail_start=False,
    fail_stop=False,
    fail_destroy=False,
    fail_reset=False,
):
    class FakeFactory(_FakeHarvester):
        def __init__(self):
            super().__init__(component, serial=serial)
            if fail_start:
                self.acquirer.start_error = RuntimeError("simulated start failure")
            if fail_stop:
                self.acquirer.stop_error = RuntimeError("simulated stop failure")
            if fail_destroy:
                self.acquirer.destroy_error = RuntimeError("simulated destroy failure")
            if fail_reset:
                self.reset_error = RuntimeError("simulated reset failure")

    package = ModuleType("harvesters")
    core = ModuleType("harvesters.core")
    core.Harvester = FakeFactory
    package.core = core
    monkeypatch.setitem(sys.modules, "harvesters", package)
    monkeypatch.setitem(sys.modules, "harvesters.core", core)


def _component(pixel_format="Mono8", data=None, width=2, height=2):
    return SimpleNamespace(
        data_format=pixel_format,
        width=width,
        height=height,
        data=np.asarray(data if data is not None else [1, 2, 3, 4]),
    )


def test_genicam_adapter_selects_by_serial_and_reads_mono8(tmp_path, monkeypatch):
    cti = tmp_path / "vendor.cti"
    cti.write_bytes(b"fake-cti")
    _install_fake_harvester(monkeypatch, _component())

    adapter = GenICamCameraAdapter(cti, "CAM-001", timeout_ms=1200)
    adapter.open()
    frame = adapter.capture()

    fake = _FakeHarvester.last_instance
    assert fake.added_files == [str(cti.resolve())]
    assert fake.updated is True
    assert fake.created_with == {"serial_number": "CAM-001"}
    assert fake.acquirer.started is True
    assert fake.acquirer.fetch_timeout == pytest.approx(1.2)
    assert fake.acquirer.buffer.released is True
    assert np.asarray(frame.image).tolist() == [[1, 2], [3, 4]]
    assert frame.metadata.pixel_format == "Mono8"
    assert frame.metadata.bit_depth == 8
    assert frame.metadata.exposure_ms == pytest.approx(2.5)
    assert frame.metadata.gain == pytest.approx(3.0)

    adapter.close()
    assert fake.acquirer.stopped is True
    assert fake.acquirer.destroyed is True
    assert fake.reset_called is True
    assert adapter.is_connected() is False


def test_genicam_adapter_reads_mono16_without_downcasting(tmp_path, monkeypatch):
    cti = tmp_path / "vendor.cti"
    cti.write_bytes(b"fake-cti")
    values = [0, 1024, 32768, 65535]
    _install_fake_harvester(monkeypatch, _component("Mono16", values))

    adapter = GenICamCameraAdapter(cti, "CAM-001")
    adapter.open()
    frame = adapter.capture()

    assert frame.metadata.bit_depth == 16
    assert np.asarray(frame.image).astype(np.uint16).tolist() == [
        [0, 1024], [32768, 65535]
    ]
    adapter.close()


@pytest.mark.parametrize(
    ("pixel_format", "data"),
    [
        ("BayerRG8", [1, 2, 3, 4]),
        ("Mono8", [1, 2, 3, 4, 5]),
    ],
)
def test_genicam_adapter_rejects_unsupported_or_padded_pixel_data(
    tmp_path, monkeypatch, pixel_format, data
):
    cti = tmp_path / "vendor.cti"
    cti.write_bytes(b"fake-cti")
    _install_fake_harvester(monkeypatch, _component(pixel_format, data))

    adapter = GenICamCameraAdapter(cti, "CAM-001")
    adapter.open()
    with pytest.raises(UnsupportedPixelFormat):
        adapter.capture()
    assert _FakeHarvester.last_instance.acquirer.buffer.released is True
    adapter.close()


def test_genicam_adapter_fails_closed_when_serial_is_not_found(tmp_path, monkeypatch):
    cti = tmp_path / "vendor.cti"
    cti.write_bytes(b"fake-cti")
    _install_fake_harvester(monkeypatch, _component(), serial="OTHER-CAMERA")

    adapter = GenICamCameraAdapter(cti, "CAM-001")
    with pytest.raises(CameraDisconnected, match="found 0"):
        adapter.open()
    assert _FakeHarvester.last_instance.reset_called is True
    assert adapter.is_connected() is False



def test_genicam_adapter_cleans_up_acquirer_when_start_fails(tmp_path, monkeypatch):
    cti = tmp_path / "vendor.cti"
    cti.write_bytes(b"fake-cti")
    _install_fake_harvester(monkeypatch, _component(), fail_start=True)

    adapter = GenICamCameraAdapter(cti, "CAM-001")
    with pytest.raises(RuntimeError, match="simulated start failure"):
        adapter.open()

    fake = _FakeHarvester.last_instance
    assert fake.acquirer.started is True
    assert fake.acquirer.stopped is True
    assert fake.acquirer.destroyed is True
    assert fake.reset_called is True
    assert adapter.is_connected() is False


@pytest.mark.parametrize("failure", ["stop", "destroy", "reset"])
def test_genicam_adapter_attempts_all_close_steps_after_cleanup_failure(
    tmp_path, monkeypatch, failure
):
    cti = tmp_path / "vendor.cti"
    cti.write_bytes(b"fake-cti")
    _install_fake_harvester(
        monkeypatch,
        _component(),
        **{f"fail_{failure}": True},
    )

    adapter = GenICamCameraAdapter(cti, "CAM-001")
    adapter.open()
    fake = _FakeHarvester.last_instance

    with pytest.raises(CameraError, match="GenICam cleanup failed"):
        adapter.close()

    assert fake.acquirer.stopped is True
    assert fake.acquirer.destroyed is True
    assert fake.reset_called is True
    assert adapter.is_connected() is False
