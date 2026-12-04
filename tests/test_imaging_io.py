"""Stage 0 input validation tests (io.py)."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from wameed.imaging.io import (
    ImageValidationError,
    load_image,
    to_grayscale_u8,
    validate_array,
)


@pytest.fixture
def cell_png(tmp_path):
    p = tmp_path / "cell.png"
    rng = np.random.default_rng(0)
    Image.fromarray(rng.integers(120, 200, (64, 64), dtype=np.uint8)).save(p)
    return p


def test_load_image_ok_provenance(cell_png):
    v = load_image(cell_png)
    assert v.provenance.width == 64 and v.provenance.height == 64
    assert v.provenance.source_type == "file"
    assert len(v.provenance.sha256) == 64
    assert v.provenance.format == "PNG"
    assert v.image.shape == (64, 64)


def test_load_unsupported_suffix(tmp_path):
    p = tmp_path / "doc.txt"
    p.write_text("hello")
    with pytest.raises(ImageValidationError, match="unsupported file type"):
        load_image(p)


def test_load_corrupt_file(tmp_path):
    p = tmp_path / "corrupt.png"
    p.write_bytes(b"\x89PNG\r\n broken bytes")
    with pytest.raises(ImageValidationError, match="corrupt"):
        load_image(p)


def test_load_missing_file(tmp_path):
    with pytest.raises(ImageValidationError, match="not found"):
        load_image(tmp_path / "ghost.png")


def test_too_small_rejected(tmp_path):
    p = tmp_path / "tiny.png"
    Image.new("L", (4, 4), 0).save(p)
    with pytest.raises(ImageValidationError, match="too small"):
        load_image(p)


def test_validate_array_dtype_rules():
    with pytest.raises(ImageValidationError):
        validate_array(np.zeros((16, 16), dtype=np.float32), "bad")
    v = validate_array(np.zeros((16, 16), dtype=np.uint8), "ok")
    assert v.provenance.bit_depth == 8
    v16 = validate_array(np.zeros((16, 16), dtype=np.uint16), "ok16")
    assert v16.provenance.bit_depth == 16


def test_original_is_immutable_copy(cell_png):
    v = load_image(cell_png)
    snapshot = v.image.copy()
    v.image[0, 0] = 0
    # load_image returns a fresh copy; mutating the holder must not corrupt a second load
    v2 = load_image(cell_png)
    assert (v2.image == snapshot).all()


def test_grayscale_conversions():
    rgb = np.zeros((10, 10, 3), dtype=np.uint8)
    rgb[..., 0] = 255
    gray = to_grayscale_u8(rgb)
    assert gray.shape == (10, 10)
    assert 70 < gray.mean() < 90  # 0.299 * 255
    # 16-bit with real range: max-preserving scale maps 0..65535 -> 0..255
    ramp = np.tile(np.linspace(0, 65535, 10, dtype=np.uint16), (10, 1))
    g16 = to_grayscale_u8(ramp)
    assert g16.dtype == np.uint8
    assert g16.min() == 0 and g16.max() == 255
