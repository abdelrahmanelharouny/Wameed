"""Perceptual near-duplicate detection (DATA-003 second half).

Exact duplicates are caught by SHA-256 (``wameed.data.audit``). Near
duplicates — the same physical cell re-captured, re-cropped, or lightly
re-encoded — evade byte hashing. This module implements two classic
perceptual hashes computed with Pillow + numpy only (no external dependency):

- ``ahash``: mean-thresholded average hash
- ``dhash``: horizontal-gradient difference hash (default; more robust
  to brightness shifts than aHash)

Images whose hashes lie within a Hamming-distance threshold are linked
with union-find into clusters. Cluster membership feeds split governance:
images in one cluster share a split group so that near-identical cells cannot
straddle train/test partitions (leakage rule; master reference §10.5).

Policy note: per-image hash tables are NOT committed to git (data/README.md
rule 1). Cluster membership (paths only) and aggregate counts are safe and are
what the manifests record.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from PIL import Image

POPcount_LUT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def _to_gray(img: Image.Image) -> Image.Image:
    return img.convert("L")


def ahash(img: Image.Image, size: int = 8) -> int:
    """Average hash: mean-thresholded size x size grayscale thumbnail.

    ``size`` sets the thumbnail edge; hash length is ``size * size`` bits.
    Note: small thumbnails are dominated by coarse layout (e.g., busbar/finger
    grids in EL cells) — use larger sizes + tight thresholds when fine texture
    must separate structurally-similar but distinct cells.
    """
    small = np.asarray(
        _to_gray(img).resize((size, size), Image.Resampling.BILINEAR), dtype=np.float64
    )
    bits = small > small.mean()
    return _pack_bits(bits)


def dhash(img: Image.Image, size: int = 8) -> int:
    """Difference hash: horizontal gradient of a (size+1) x size thumbnail
    (``size * size`` bits). Larger ``size`` preserves texture detail."""
    small = np.asarray(
        _to_gray(img).resize((size + 1, size), Image.Resampling.BILINEAR), dtype=np.float64
    )
    bits = small[:, 1:] > small[:, :-1]
    return _pack_bits(bits)


def _pack_bits(bits: np.ndarray) -> int:
    flat = bits.flatten()
    value = 0
    for bit in flat:
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def hamming_matrix(hashes: Sequence[int], bits: int = 64) -> np.ndarray:
    """Pairwise Hamming distances for *64-bit* hashes (vectorized).

    Only suitable when every hash fits in 64 bits (``bits <= 64``). For wider
    hashes use ``_pairs_within_threshold`` (pure-int ``bit_count``).
    """
    arr = np.array([h & ((1 << bits) - 1) for h in hashes], dtype=np.uint64)
    n = len(arr)
    dist = np.zeros((n, n), dtype=np.uint8)
    for bit in range(bits):
        bit_set = ((arr >> np.uint64(bit)) & np.uint64(1)).astype(bool)
        diff = bit_set[:, None] != bit_set[None, :]
        dist += diff.astype(np.uint8)
    return dist


def _pairs_within_threshold(hashes: Sequence[int], threshold: int) -> list[tuple[int, int]]:
    """All (i, j) pairs with Hamming distance <= threshold (any hash width)."""
    n = len(hashes)
    pairs: list[tuple[int, int]] = []
    for i in range(n):
        hi = hashes[i]
        for j in range(i + 1, n):
            if (hi ^ hashes[j]).bit_count() <= threshold:
                pairs.append((i, j))
    return pairs


def find_near_duplicate_clusters(
    paths: Iterable[Path | str],
    threshold: int = 4,
    mode: str = "dhash",
    size: int = 16,
) -> dict:
    """Compute perceptual hashes for every image and cluster near-duplicates.

    Returns a JSON-serializable report: aggregate counts + cluster membership
    (paths only; no hash values, per data-commit policy). ``mode`` selects
    ``dhash`` (default) or ``ahash``; ``size`` sets the thumbnail edge, so the
    hash length is ``size * size`` bits and ``threshold`` is the maximum
    Hamming distance on those bits under which two images are linked.

    Threshold policy (evidence-based, see make_elpv_splits.py sweep): tight
    thresholds keep clusters small and mostly same-label; loose thresholds
    merge structurally-similar-but-distinct cells into false mega-clusters
    (observed: one 1039-image cluster mixing all severity labels on ELPV with
    8x8/64-bit at distance <= 6). Prefer small thumbnails ONLY with very tight
    thresholds; prefer larger thumbnails for texture discrimination.
    """
    hash_fn = {"dhash": dhash, "ahash": ahash}[mode]
    paths = [Path(p) for p in paths]
    hashes: list[int] = []
    for p in paths:
        with Image.open(p) as img:
            hashes.append(hash_fn(img, size=size))

    n = len(paths)
    pair_idx = _pairs_within_threshold(hashes, threshold)

    # union-find
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j in pair_idx:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    clusters: dict[int, list[str]] = {}
    for idx in range(n):
        clusters.setdefault(find(idx), []).append(str(paths[idx]))
    grouped = sorted(
        (sorted(members) for members in clusters.values()), key=len, reverse=True
    )
    multi = [c for c in grouped if len(c) > 1]
    return {
        "mode": mode,
        "threshold": threshold,
        "hash_size": size,
        "hash_bits": size * size,
        "n_images": n,
        "n_pairs_within_threshold": len(pair_idx),
        "n_clusters": len(grouped),
        "n_clusters_gt1": len(multi),
        "n_images_in_multi_clusters": sum(len(c) for c in multi),
        "singleton_clusters": len(grouped) - len(multi),
        "clusters_gt1": multi,
        "policy_note": "Per-image hash values are intentionally not recorded (data commit policy).",
    }


def cluster_group_map(report: dict) -> dict[str, str]:
    """Map every image path in a near-duplicate report to its cluster id.

    Singletons map to their own path (each is its own group). Multi-image
    clusters map to a shared id ``nd_<rank>`` so a splitter can treat them as
    one physical group.
    """
    group: dict[str, str] = {}
    for rank, cluster in enumerate(report.get("clusters_gt1", [])):
        gid = f"nd_{rank:04d}"
        for path in cluster:
            group[path] = gid
    return group
