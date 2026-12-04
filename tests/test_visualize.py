"""Visualization utilities tests."""
from __future__ import annotations

import pytest
from PIL import Image

from wameed.data.visualize import class_distribution_chart, draw_box, overlay_mask, sample_grid


def test_overlay_mask_highlights_nonzero():
    img = Image.new("L", (20, 20), 200)
    mask = Image.new("L", (20, 20), 0)
    for x in range(5, 10):
        for y in range(5, 10):
            mask.putpixel((x, y), 255)
    out = overlay_mask(img, mask)
    assert out.size == img.size
    inside = out.getpixel((7, 7))
    outside = out.getpixel((1, 1))
    assert inside != outside  # tinted region differs


def test_overlay_size_mismatch_raises():
    with pytest.raises(ValueError):
        overlay_mask(Image.new("L", (8, 8)), Image.new("L", (9, 9)))


def test_draw_box_with_label():
    img = Image.new("L", (40, 40), 0)
    out = draw_box(img, (2, 2, 30, 30), label="B01")
    assert out.size == img.size
    assert out.getpixel((2, 2)) != (0, 0, 0)  # border drawn


def test_distribution_chart():
    chart = class_distribution_chart({"B01": 12, "C04": 3, "background": 50})
    assert chart.size == (640, 320)
    empty = class_distribution_chart({})
    assert empty is not None


def test_sample_grid():
    imgs = [Image.new("L", (32, 32), v) for v in (10, 20, 30)]
    sheet = sample_grid(imgs, cols=2, cell=32)
    assert sheet.size == (64, 64)
    with pytest.raises(ValueError):
        sample_grid([])
