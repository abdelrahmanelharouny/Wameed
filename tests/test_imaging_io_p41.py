"""Phase 4.1 image-integrity tests (Workstream 3, P41-008/009/010).

Scientific-integrity regressions: the historical per-image observed-max
normalization of uint16 data manufactured false comparability between
captures; conversions are now deterministic, policy-driven and recorded.
"""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image

from wameed.imaging.io import (
    ImageValidationError,
    IntensityPolicy,
    convert_to_grayscale,
    load_image,
    validate_array,
)


# ------------------------------------------------- P41-008 uint16 determinism
def test_uint16_conversion_deterministic_full_scale():
    ramp = np.tile(np.linspace(0, 65535, 64, dtype=np.uint16), (64, 1))
    g1, rec1 = convert_to_grayscale(ramp)
    g2, rec2 = convert_to_grayscale(ramp)
    assert np.array_equal(g1, g2)
    assert g1.min() == 0 and g1.max() == 255
    assert rec1["lossy"] is True
    assert rec1["policy"]["method"] == "fixed_range_linear"
    assert rec1["policy"]["white_level"] is None  # resolved to native full scale


def test_no_observed_max_normalization_comparability_preserved():
    """THE regression: two captures of the same scene at different signal
    levels must convert DIFFERENTLY — the old observed-max scaling mapped both
    to identical 0..255 outputs, manufacturing comparability."""
    full = np.full((64, 64), 65535, dtype=np.uint16)
    full[:32] = 65535
    full[32:] = 32768
    dim = full // 2  # same scene, half the signal level
    g_full, _ = convert_to_grayscale(full)
    g_dim, _ = convert_to_grayscale(dim)
    assert g_full.max() == 255
    assert g_dim.max() != g_full.max()          # NOT artificially comparable
    assert abs(int(g_dim[32:, 0].mean()) - int(g_full[32:, 0].mean()) // 2) <= 2


def test_black_level_correction_recorded():
    img = np.full((32, 32), 40000, dtype=np.uint16)
    img[0, 0] = 1000   # pedestal / dark current
    img[0, 1] = 2000
    pol = IntensityPolicy(black_level=1500, white_level=65535)
    g, rec = convert_to_grayscale(img, pol)
    assert g[0, 0] == 0                      # below black level -> clipped to 0
    assert rec["clipped_low_pixels"] >= 1
    assert rec["policy"]["black_level"] == 1500
    expected = (int(img[0, 1]) - 1500) * 255 / (65535 - 1500)
    assert abs(expected - int(g[0, 1])) < 1.0


def test_white_level_clipping_and_saturation_preserved():
    img = np.full((32, 32), 30000, dtype=np.uint16)
    img[:4] = 70000 % 65536                  # 4464: below window
    img[28:] = 65535                         # saturated pixels
    pol = IntensityPolicy(white_level=60000)  # explicit camera white level
    g, rec = convert_to_grayscale(img, pol)
    assert g[28:].min() == 255               # saturated -> white
    assert rec["clipped_high_pixels"] == 32 * 4
    assert rec["native_at_white_level_pixels"] == 32 * 4  # saturation COUNT preserved
    assert "clipped" in " ".join(rec["notes"])


def test_native_arrays_preserved_input_not_mutated():
    img = np.tile(np.linspace(0, 65535, 32, dtype=np.uint16), (32, 1)).copy()
    snapshot = img.copy()
    convert_to_grayscale(img)
    assert np.array_equal(img, snapshot)


# -------------------------------------------------- P41-009 RGB/RGBA handling
def test_rgb_channel_order_respected():
    red = np.zeros((16, 16, 3), dtype=np.uint8)
    red[..., 0] = 255
    green = np.zeros((16, 16, 3), dtype=np.uint8)
    green[..., 1] = 255
    g_red, _ = convert_to_grayscale(red)
    g_green, _ = convert_to_grayscale(green)
    assert abs(g_red.mean() - 0.299 * 255) < 1.5     # R weight on channel 0
    assert abs(g_green.mean() - 0.587 * 255) < 1.5   # G weight on channel 1
    assert g_red.mean() != g_green.mean()


def test_rgba_alpha_dropped_and_recorded():
    rgb = np.zeros((16, 16, 3), dtype=np.uint8)
    rgb[..., 1] = 200
    rgba = np.dstack([rgb, np.zeros((16, 16), dtype=np.uint8)])  # alpha = 0
    g_rgb, rec_rgb = convert_to_grayscale(rgb)
    g_rgba, rec_rgba = convert_to_grayscale(rgba)
    assert np.array_equal(g_rgb, g_rgba)     # alpha ignored by explicit policy
    assert rec_rgba["alpha_dropped"] is True
    assert rec_rgb["alpha_dropped"] is False


def test_uint16_rgb_deterministic_not_image_dependent():
    hi = np.zeros((16, 16, 3), dtype=np.uint16)
    hi[..., 0] = 65535
    lo = hi // 2
    g_hi, rec_hi = convert_to_grayscale(hi)
    g_lo, _ = convert_to_grayscale(lo)
    assert g_hi.max() == round(0.299 * 255)
    assert g_lo.max() != g_hi.max()
    assert rec_hi["lossy"] is True


def test_unsupported_layouts_rejected_loudly():
    with pytest.raises(ImageValidationError, match="unsupported grayscale dtype"):
        convert_to_grayscale(np.zeros((16, 16), dtype=np.int32))
    with pytest.raises(ImageValidationError, match="unsupported multichannel dtype"):
        convert_to_grayscale(np.zeros((16, 16, 3), dtype=np.float32))
    with pytest.raises(ImageValidationError, match="5-channel"):
        convert_to_grayscale(np.zeros((16, 16, 5), dtype=np.uint8))
    with pytest.raises(ImageValidationError, match="rank"):
        convert_to_grayscale(np.zeros((4, 4, 4, 4), dtype=np.uint8))


def test_invalid_policy_window_rejected():
    img = np.zeros((16, 16), dtype=np.uint16)
    with pytest.raises(ImageValidationError, match="invalid intensity window"):
        convert_to_grayscale(img, IntensityPolicy(white_level=0))
    with pytest.raises(ImageValidationError, match="invalid intensity window"):
        convert_to_grayscale(img, IntensityPolicy(black_level=-5.0))
    with pytest.raises(ImageValidationError, match="invalid intensity window"):
        convert_to_grayscale(img, IntensityPolicy(white_level=100000))  # > full scale
    with pytest.raises(ImageValidationError, match="unknown intensity policy"):
        convert_to_grayscale(img, IntensityPolicy(method="histogram_eq_v9"))


def test_constant_image_deterministic():
    img = np.full((32, 32), 40000, dtype=np.uint16)
    g, _ = convert_to_grayscale(img)
    assert g.min() == g.max()
    assert g[0, 0] == np.rint(40000 * 255 / 65535)


# --------------------------------------------------- P41-010 bit-depth semantics
def test_bit_depth_semantics_decomposed():
    v8g = validate_array(np.zeros((16, 16), dtype=np.uint8), "a")
    assert v8g.provenance.bits_per_channel == 8
    assert v8g.provenance.n_channels == 1
    assert v8g.provenance.total_nominal_depth == 8
    assert v8g.provenance.bit_depth == 8          # legacy = total

    v16g = validate_array(np.zeros((16, 16), dtype=np.uint16), "b")
    assert v16g.provenance.bits_per_channel == 16
    assert v16g.provenance.total_nominal_depth == 16

    v8rgb = validate_array(np.zeros((16, 16, 3), dtype=np.uint8), "c")
    assert v8rgb.provenance.bits_per_channel == 8
    assert v8rgb.provenance.n_channels == 3
    assert v8rgb.provenance.total_nominal_depth == 24
    assert v8rgb.provenance.bit_depth == 24

    v16rgb = validate_array(np.zeros((16, 16, 3), dtype=np.uint16), "d")
    assert v16rgb.provenance.bits_per_channel == 16   # per channel, not total
    assert v16rgb.provenance.n_channels == 3
    assert v16rgb.provenance.total_nominal_depth == 48
    assert v16rgb.provenance.bit_depth == 48

    v8rgba = validate_array(np.zeros((16, 16, 4), dtype=np.uint8), "e")
    assert v8rgba.provenance.total_nominal_depth == 32
    assert v8rgba.provenance.native_dtype == "uint8"
    assert v8rgba.provenance.native_range == [0, 255] or \
        list(v8rgba.provenance.native_range) == [0, 255]


def test_native_16bit_file_load_preserves_dtype(tmp_path):
    p = tmp_path / "native16.png"
    arr = np.tile(np.linspace(100, 60000, 64, dtype=np.uint16), (64, 1))
    # Let Pillow infer the native 16-bit grayscale mode from the uint16 array;
    # passing an explicit mode is rejected by newer Pillow releases.
    Image.fromarray(arr).save(p)
    v = load_image(p)
    assert v.provenance.native_dtype == "uint16"
    assert v.provenance.bits_per_channel == 16
    assert v.provenance.channel_order == "gray-16"
    assert v.image.dtype == np.uint16
    g, rec = convert_to_grayscale(v.image)
    assert rec["native_dtype"] == "uint16" and rec["lossy"] is True


def test_pipeline_records_conversion_record(tmp_path):
    from wameed.imaging import ImagingPipeline

    img = np.tile(np.linspace(0, 65535, 64, dtype=np.uint16), (64, 1))
    cfg = {"pipeline": {"mode": "cell_level", "stages": ["validate", "quality"]},
           "params": {"quality": {}}}
    rep = ImagingPipeline(cfg).run(validate_array(img, "u16cell"))
    conv = rep.provenance["grayscale_conversion"]
    assert conv["native_dtype"] == "uint16"
    assert conv["lossy"] is True
    assert conv["policy"]["method"] == "fixed_range_linear"
    assert "observed-max" in " ".join(conv["notes"])



def test_palette_png_is_decoded_before_grayscale_conversion(tmp_path):
    palette = Image.new("P", (16, 16))
    palette_values = [0, 0, 0, 255, 0, 0] + [0] * (768 - 6)
    palette.putpalette(palette_values)
    palette.putdata([1] * (16 * 16))
    path = tmp_path / "palette.png"
    palette.save(path)

    loaded = load_image(path)
    assert loaded.provenance.native_mode == "P"
    assert loaded.image.ndim == 3
    assert loaded.provenance.extra["palette_decoded"] is True
    assert loaded.image[0, 0].tolist() == [255, 0, 0]
    assert loaded.provenance.bit_depth == 24
    assert loaded.provenance.total_nominal_depth == 24
    assert loaded.provenance.extra["source_bit_depth"] == 8

    gray, _ = convert_to_grayscale(loaded.image)
    assert gray.mean() == pytest.approx(0.299 * 255, abs=1.5)


def test_validate_array_rejects_unsupported_channel_counts():
    with pytest.raises(ImageValidationError, match="unsupported channel count 2"):
        validate_array(np.zeros((16, 16, 2), dtype=np.uint8), "two-channel")
