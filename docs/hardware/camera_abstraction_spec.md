# Camera Abstraction Specification (implemented)

**Status:** implemented and tested (`src/wameed/hardware/camera.py`, `tests/test_camera.py` — 8 tests passing).
**Strategy:** Mock-First (decision D-004) — all Wameed software compiles against `CameraAdapter`, so no physical camera is needed for development/CI.

## Interface

```python
class CameraAdapter(ABC):
    source_id: str
    open() -> None
    close() -> None
    is_connected() -> bool
    capture() -> CaptureFrame      # raises CameraError subclasses on failure
```

- `CaptureFrame` = `PIL.Image` + `FrameMetadata`
- `FrameMetadata` = source_id, capture_id (UUID), timestamp_utc, width, height, pixel_format, bit_depth, exposure_ms, gain, native_path, extra dict — covers master §8.5 core fields; site/module/session context is added by the capture manager layer (Phase 11).

## Provided adapters

| Adapter | Purpose | Behavior |
| --- | --- | --- |
| `MockCamera` | CI/dev; synthetic EL-like 300×300 MONO8 frames with busbar/finger pattern | Deterministic per `seed`; optional `dark_region=(x0,y0,x1,y1)` injects a low-emission patch for downstream pipeline tests; `fail_after=N` simulates camera disconnect (state → ERROR, raises `CameraDisconnected`) |
| `FileImageSource` | File/Research Mode | Streams a list of image files through the *same* capture interface; metadata from actual file (size, mode, bit depth, native path); raises `SourceExhausted` when finished |

Errors: `CameraError` (base) → `CameraDisconnected`, `SourceExhausted`. Connection state machine: `DISCONNECTED → CONNECTED → (ERROR)`.

## Real vendor adapters (Phase 11, pending DEP-006)
Vendor SDK (USB3 Vision / GigE Vision) implements the same interface; must support: connection monitoring, reconnection, error propagation, exposure/gain control, trigger mode, metadata plausibility checks. The adapter layer is the ONLY place allowed to touch camera SDKs.

## Safety boundary
This package deliberately contains **no** excitation/electrical control surface (SAF-002). Supply control will be a separate safety-gated subsystem with hardware interlock + qualified-approval workflow — never reachable through camera code.

## Verified behaviors (tests)
mock determinism per seed; unique capture IDs; open/close state transitions; dark-region injection correctness; simulated disconnect; file streaming + exhaustion; missing-file error. See `tests/test_camera.py`.
