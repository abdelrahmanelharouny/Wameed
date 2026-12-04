"""Perceptual near-duplicate detection tests (synthetic, no external deps)."""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from wameed.data.duplicates import (
    ahash,
    cluster_group_map,
    dhash,
    find_near_duplicate_clusters,
    hamming,
)


def _img(seed: int, size: int = 64) -> Image.Image:
    rng = np.random.default_rng(seed)
    arr = rng.integers(40, 220, size=(size, size), dtype=np.uint8)
    return Image.fromarray(arr, mode="L")


def test_identical_images_distance_zero():
    img = _img(1)
    assert hamming(dhash(img), dhash(img.copy())) == 0
    assert hamming(ahash(img), ahash(img.copy())) == 0


def test_light_noise_stays_within_threshold():
    base = np.asarray(_img(2), dtype=np.int16)
    noisy = np.clip(base + np.random.default_rng(0).integers(-6, 7, base.shape), 0, 255).astype(np.uint8)
    a = Image.fromarray(base.astype(np.uint8), mode="L")
    b = Image.fromarray(noisy, mode="L")
    assert hamming(dhash(a), dhash(b)) <= 6


def test_different_images_are_far():
    d = hamming(dhash(_img(3)), dhash(_img(4)))
    assert d > 12


def test_cluster_finds_modified_pair_and_separates_unrelated():
    base = np.asarray(_img(5), dtype=np.int16)
    near = np.clip(base + 4, 0, 255).astype(np.uint8)
    unrelated = _img(6)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        p1 = td / "a.png"
        Image.fromarray(base.astype(np.uint8), mode="L").save(p1)
        p2 = td / "b.png"
        Image.fromarray(near, mode="L").save(p2)
        p3 = td / "c.png"
        unrelated.save(p3)
        report = find_near_duplicate_clusters([p1, p2, p3], threshold=6, mode="dhash")
    assert report["n_images"] == 3
    assert report["n_clusters_gt1"] == 1
    cluster = report["clusters_gt1"][0]
    assert str(p1) in cluster and str(p2) in cluster
    assert str(p3) not in cluster


def test_cluster_group_map_shares_group():
    report = {"clusters_gt1": [["/x/a.png", "/x/b.png"]]}
    groups = cluster_group_map(report)
    assert groups["/x/a.png"] == groups["/x/b.png"]
