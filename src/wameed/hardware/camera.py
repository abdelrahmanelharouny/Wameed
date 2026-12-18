"""Camera acquisition abstraction (Phase 2 software-side implementation).

Implements the Mock-First strategy (decision D-004): all Wameed software is
built against the ``CameraAdapter`` interface so that no real camera is
required for early development and CI. Real vendor adapters (GenICam/USB3
Vision/GigE Vision SDKs) plug in later behind the same interface.

Safety note: this abstraction intentionally exposes NO electrical control.
Excitation supply control is a separate, safety-gated subsystem and must never
be reachable through camera code (SAF-002).
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable

from PIL import Image


class CameraError(RuntimeError):
    """Base error for acquisition failures."""


class CameraDisconnected(CameraError):
    pass


class SourceExhausted(CameraError):
    """File input stream has no more images."""


class CameraState(Enum):
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"
    ERROR = "error"


@dataclass
class FrameMetadata:
    source_id: str
    capture_id: str
    timestamp_utc: str
    width: int
    height: int
    pixel_format: str
    bit_depth: int
    exposure_ms: float | None = None
    gain: float | None = None
    native_path: str | None = None   # set for file-based sources
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "capture_id": self.capture_id,
            "timestamp_utc": self.timestamp_utc,
            "width": self.width,
            "height": self.height,
            "pixel_format": self.pixel_format,
            "bit_depth": self.bit_depth,
            "exposure_ms": self.exposure_ms,
            "gain": self.gain,
            "native_path": self.native_path,
            "extra": dict(self.extra),
        }


@dataclass
class CaptureFrame:
    image: Image.Image
    metadata: FrameMetadata


class CameraAdapter(ABC):
    """Interface every acquisition source must implement."""

    source_id: str = "unset"

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    def capture(self) -> CaptureFrame:
        """Return one frame. Raises CameraError subclasses on failure."""


class MockCamera(CameraAdapter):
    """Deterministic synthetic EL-like frame generator for CI and development.

    Produces grayscale frames with a horizontal busbar/finger pattern; optional
    ``dark_region`` injects a low-emission rectangle (simulating an inactive
    area candidate) for downstream pipeline testing.

    ``fail_after`` simulates a camera disconnect: after N successful captures
    ``capture()`` raises ``CameraDisconnected`` and the state becomes ERROR.
    """

    source_id = "mock_camera"

    def __init__(self, width: int = 300, height: int = 300, seed: int | None = None,
                 dark_region: tuple[int, int, int, int] | None = None,
                 fail_after: int | None = None):
        self.width = width
        self.height = height
        self.seed = seed
        self.dark_region = dark_region
        self.fail_after = fail_after
        self._captures_done = 0
        self._state = CameraState.DISCONNECTED

    def open(self) -> None:
        self._state = CameraState.CONNECTED
        self._captures_done = 0

    def close(self) -> None:
        self._state = CameraState.DISCONNECTED

    def is_connected(self) -> bool:
        return self._state == CameraState.CONNECTED

    def capture(self) -> CaptureFrame:
        if not self.is_connected():
            raise CameraDisconnected(f"{self.source_id} is not open")
        if self.fail_after is not None and self._captures_done >= self.fail_after:
            self._state = CameraState.ERROR
            raise CameraDisconnected("simulated camera disconnect")
        image = self._render()
        self._captures_done += 1
        meta = FrameMetadata(
            source_id=self.source_id,
            capture_id=str(uuid.uuid4()),
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            width=self.width,
            height=self.height,
            pixel_format="MONO8",
            bit_depth=8,
            exposure_ms=100.0,
            gain=1.0,
            extra={"synthetic": True, "capture_index": self._captures_done},
        )
        return CaptureFrame(image=image, metadata=meta)

    def _render(self) -> Image.Image:
        import random as _random

        rng = _random.Random(self.seed)
        pixels = bytearray()
        base = 140
        for y in range(self.height):
            for x in range(self.width):
                v = base + ((y * 7) % 3) * 6 + rng.randint(-2, 2)
                # fingers every 40 px: bright lines; busbars every 100 px: brighter
                if x % 100 == 50:
                    v = 210
                elif x % 40 == 20:
                    v = 185
                pixels.append(max(0, min(255, v)))
        img = Image.frombytes("L", (self.width, self.height), bytes(pixels))
        if self.dark_region is not None:
            from PIL import ImageDraw

            black = Image.new("L", (self.width, self.height), 0)
            dd = ImageDraw.Draw(black)
            dd.rectangle(self.dark_region, fill=255)
            img = Image.composite(Image.new("L", img.size, 25), img, black)
        return img


class FileImageSource(CameraAdapter):
    """Streams existing image files as captures (File / Research Mode).

    Uses the official 'capture' interface so downstream code is identical for
    file mode and camera mode. Raises ``SourceExhausted`` when list is empty.
    """

    def __init__(self, paths: list[Path | str], source_id: str = "file_input"):
        self.paths = [Path(p) for p in paths]
        for p in self.paths:
            if not p.exists():
                raise FileNotFoundError(p)
        self.source_id = source_id
        self._index = 0
        self._state = CameraState.DISCONNECTED

    def open(self) -> None:
        self._state = CameraState.CONNECTED

    def close(self) -> None:
        self._state = CameraState.DISCONNECTED

    def is_connected(self) -> bool:
        return self._state == CameraState.CONNECTED

    def capture(self) -> CaptureFrame:
        if not self.is_connected():
            raise CameraDisconnected(f"{self.source_id} is not open")
        if self._index >= len(self.paths):
            raise SourceExhausted("no more input images")
        path = self.paths[self._index]
        with Image.open(path) as img:
            img.load()
            image = img.copy()
        self._index += 1
        bit_depth = int(getattr(image, "bits", 8) or 8)
        meta = FrameMetadata(
            source_id=self.source_id,
            capture_id=str(uuid.uuid4()),
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            width=image.width,
            height=image.height,
            pixel_format=image.mode,
            bit_depth=bit_depth,
            native_path=str(path),
            extra={"file_index": self._index},
        )
        return CaptureFrame(image=image, metadata=meta)




class UnsupportedPixelFormat(CameraError):
    """Camera format cannot be represented without losing pixel information."""


class GenICamCameraAdapter(CameraAdapter):
    """Generic GenICam adapter implemented through the optional Harvester package.

    Install the genicam extra and provide the vendor CTI producer path and a
    stable device serial number. Only unpacked Mono8 and Mono16 are accepted;
    packed and Bayer formats are rejected rather than silently reinterpreted.
    """

    def __init__(
        self,
        cti_path: str | Path,
        serial_number: str,
        *,
        timeout_ms: int = 5000,
    ) -> None:
        self.cti_path = Path(cti_path).expanduser().resolve()
        self.serial_number = str(serial_number).strip()
        if not self.serial_number:
            raise ValueError("GenICam serial_number is required")
        if timeout_ms < 1:
            raise ValueError("timeout_ms must be positive")
        self.timeout_ms = timeout_ms
        self.source_id = f"genicam:{self.serial_number}"
        self._harvester = None
        self._ia = None
        self._state = CameraState.DISCONNECTED

    def open(self) -> None:
        if self._state == CameraState.CONNECTED:
            return
        if not self.cti_path.is_file():
            raise FileNotFoundError(f"GenICam CTI producer not found: {self.cti_path}")
        try:
            from harvesters.core import Harvester
        except ImportError as exc:
            raise ImportError(
                "GenICam support requires pip install -e '.[genicam]'"
            ) from exc

        harvester = Harvester()
        image_acquirer = None
        try:
            harvester.add_file(str(self.cti_path))
            harvester.update()
            devices = list(harvester.device_info_list)
            matches = [
                item for item in devices
                if str(getattr(item, "serial_number", "")) == self.serial_number
            ]
            if len(matches) != 1:
                raise CameraDisconnected(
                    f"expected one GenICam device with serial {self.serial_number!r}; "
                    f"found {len(matches)}"
                )
            image_acquirer = harvester.create({"serial_number": self.serial_number})
            image_acquirer.start()
        except Exception:
            # start() can fail after partially acquiring device resources. Attempt
            # every cleanup operation, but preserve the original open failure.
            if image_acquirer is not None:
                try:
                    image_acquirer.stop()
                except Exception:
                    pass
                try:
                    image_acquirer.destroy()
                except Exception:
                    pass
            try:
                harvester.reset()
            except Exception:
                pass
            self._state = CameraState.ERROR
            raise
        self._harvester = harvester
        self._ia = image_acquirer
        self._state = CameraState.CONNECTED

    def close(self) -> None:
        image_acquirer, harvester = self._ia, self._harvester
        self._ia = None
        self._harvester = None
        self._state = CameraState.DISCONNECTED

        cleanup_errors: list[tuple[str, Exception]] = []
        if image_acquirer is not None:
            for operation in ("stop", "destroy"):
                try:
                    getattr(image_acquirer, operation)()
                except Exception as exc:
                    cleanup_errors.append((operation, exc))
        if harvester is not None:
            try:
                harvester.reset()
            except Exception as exc:
                cleanup_errors.append(("harvester.reset", exc))

        if cleanup_errors:
            details = "; ".join(
                f"{operation}: {type(error).__name__}: {error}"
                for operation, error in cleanup_errors
            )
            raise CameraError(f"GenICam cleanup failed: {details}") from cleanup_errors[0][1]

    def is_connected(self) -> bool:
        return self._state == CameraState.CONNECTED and self._ia is not None

    @staticmethod
    def _node_value(node_map, name: str) -> float | None:
        try:
            import math

            node = getattr(node_map, name)
            value = float(node.value)
            return value if math.isfinite(value) else None
        except Exception:
            return None

    def capture(self) -> CaptureFrame:
        if not self.is_connected():
            raise CameraDisconnected(f"{self.source_id} is not connected")
        try:
            with self._ia.fetch(timeout=self.timeout_ms / 1000.0) as buffer:
                components = buffer.payload.components
                if len(components) != 1:
                    raise UnsupportedPixelFormat(
                        f"expected one GenICam image component, found {len(components)}"
                    )
                component = components[0]
                pixel_format = str(
                    getattr(component, "data_format", "")
                    or getattr(component, "pixel_format", "")
                )
                width = int(component.width)
                height = int(component.height)
                if width < 1 or height < 1:
                    raise CameraError("GenICam returned invalid frame dimensions")
                import numpy as np

                raw = np.asarray(component.data)
                if raw.size != height * width:
                    raise UnsupportedPixelFormat(
                        "GenICam component contains padding or packed pixels; "
                        "a padding-aware unpacker is required for this camera mode"
                    )
                if pixel_format in {"Mono8", "MONO8"}:
                    array = raw.astype(np.uint8, copy=False).reshape(height, width).copy()
                    image = Image.fromarray(array)
                    bit_depth = 8
                elif pixel_format in {"Mono16", "MONO16"}:
                    array = raw.astype(np.uint16, copy=False).reshape(height, width).copy()
                    image = Image.fromarray(array)
                    bit_depth = 16
                else:
                    raise UnsupportedPixelFormat(
                        f"unsupported GenICam pixel format {pixel_format!r}; "
                        "supported formats are unpacked Mono8 and Mono16"
                    )
                node_map = self._ia.remote_device.node_map
                exposure_us = self._node_value(node_map, "ExposureTime")
                gain = self._node_value(node_map, "Gain")
                metadata = FrameMetadata(
                    source_id=self.source_id,
                    capture_id=str(uuid.uuid4()),
                    timestamp_utc=datetime.now(timezone.utc).isoformat(),
                    width=width,
                    height=height,
                    pixel_format=pixel_format,
                    bit_depth=bit_depth,
                    exposure_ms=exposure_us / 1000.0 if exposure_us is not None else None,
                    gain=gain,
                    extra={
                        "transport": "GenICam",
                        "serial_number": self.serial_number,
                        "cti_path": str(self.cti_path),
                    },
                )
                return CaptureFrame(image=image, metadata=metadata)
        except UnsupportedPixelFormat:
            raise
        except Exception as exc:
            self._state = CameraState.ERROR
            raise CameraDisconnected(f"GenICam acquisition failed: {exc}") from exc

def register_state_listener(adapter: CameraAdapter, callback: Callable[[CameraState], None]) -> None:
    """Minimal future hook for connection monitoring (camera disconnect events).

    Current adapters keep state internally; this helper documents the intended
    event contract without introducing an event-bus dependency yet.
    """
    callback(CameraState.DISCONNECTED if not adapter.is_connected() else CameraState.CONNECTED)
