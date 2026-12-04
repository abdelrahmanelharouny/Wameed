"""Hardware abstraction: camera adapters, mock-first acquisition strategy.

Electrical excitation/supply control is deliberately NOT part of this package
(safety boundary; see docs/hardware/safety_assessment.md).
"""

from .camera import (
    CameraAdapter,
    CameraDisconnected,
    CameraError,
    CameraState,
    CaptureFrame,
    FileImageSource,
    FrameMetadata,
    MockCamera,
    SourceExhausted,
)

__all__ = [
    "CameraAdapter",
    "CameraError",
    "CameraDisconnected",
    "CameraState",
    "CaptureFrame",
    "FrameMetadata",
    "MockCamera",
    "FileImageSource",
    "SourceExhausted",
]
