"""Group-aware splitting + leakage validation tests."""
from __future__ import annotations

import pytest

from wameed.data.loaders import Sample
from wameed.data.splits import group_split, validate_split_manifest


def mk_samples(groups, sha=None):
    out = []
    i = 0
    for g in groups:
        i += 1
        out.append(
            Sample(
                sample_id=f"s{i:03d}",
                source="test",
                image_path=None,
                native_labels={"label": "x"},
                metadata={"module_id": g},
                sha256=sha(i) if sha else None,
            )
        )
    return out


def test_groups_never_span_splits():
    samples = mk_samples(["modA"] * 5 + ["modB"] * 5 + ["modC"] * 5 + ["modD"] * 5 + ["modE"] * 4)
    manifest = group_split(samples, group_key="module_id", seed=7)
    errors = validate_split_manifest(manifest, samples)
    assert errors == []
    assert manifest["n_groups"] == 5
    # every group fully inside one split: group of a sample -> set of splits its samples appear in
    split_of = {
        sid: split
        for split, ids in manifest["split_sample_ids"].items()
        for sid in ids
    }
    groups_per_split: dict[str, set] = {}
    for s in samples:
        g = s.metadata["module_id"]
        assert manifest["group_assignment"][g] == split_of[s.sample_id]
        groups_per_split.setdefault(g, set()).add(split_of[s.sample_id])
    assert all(len(v) == 1 for v in groups_per_split.values())


def test_deterministic_same_seed():
    samples = mk_samples([f"m{i}" for i in range(30)])
    a = group_split(samples, seed=3)
    b = group_split(samples, seed=3)
    assert a["group_assignment"] == b["group_assignment"]
    c = group_split(samples, seed=4)
    assert a["group_assignment"] != c["group_assignment"]


def test_approximate_ratios():
    samples = mk_samples([f"m{i}" for i in range(100)])
    m = group_split(samples, seed=1)
    n = m["n_groups"]
    assert abs(m["split_sizes"]["train"] / n - 0.7) < 0.05
    assert abs(m["split_sizes"]["val"] / n - 0.15) < 0.05


def test_hash_duplicate_across_splits_is_flagged():
    samples = mk_samples(["A", "A", "B", "B"], sha=lambda i: "same_hash")
    manifest = group_split(samples, group_key="module_id", seed=42)
    errors = validate_split_manifest(manifest, samples)
    assert any("identical file content" in e for e in errors)


def test_unassigned_samples_flagged():
    samples = mk_samples(["A", "B"])
    manifest = group_split(samples, seed=0)
    manifest["split_sample_ids"]["train"] = manifest["split_sample_ids"]["train"][:-1]
    errors = validate_split_manifest(manifest, samples)
    assert any("unassigned samples" in e for e in errors)


def test_bad_ratios_raise():
    samples = mk_samples(["A"])
    with pytest.raises(ValueError):
        group_split(samples, ratios={"train": 0.5, "val": 0.2, "test": 0.2})



def test_validator_detects_a_group_split_across_partitions():
    samples = mk_samples(
        ["modA"] * 3 + ["modB"] * 3 + ["modC"] * 3
        + ["modD"] * 3 + ["modE"] * 3 + ["modF"] * 3
    )
    manifest = group_split(samples, group_key="module_id", seed=7)

    # Corrupt one member's assignment after generation. The validator must
    # detect the physical-source group crossing the train/validation/test seam.
    member = next(s.sample_id for s in samples if s.metadata["module_id"] == "modA")
    original_split = next(
        split for split, sample_ids in manifest["split_sample_ids"].items()
        if member in sample_ids
    )
    destination = next(
        split for split in manifest["split_sample_ids"] if split != original_split
    )
    manifest["split_sample_ids"][original_split].remove(member)
    manifest["split_sample_ids"][destination].append(member)

    errors = validate_split_manifest(manifest, samples)
    assert any("group modA spans multiple splits" in error for error in errors)


def test_legacy_grouped_manifest_without_sample_map_is_not_certified():
    samples = mk_samples(["modA", "modA", "modB", "modB"])
    manifest = group_split(samples, group_key="module_id", seed=7)
    manifest.pop("sample_to_group")

    errors = validate_split_manifest(manifest, samples)
    assert any("cannot be independently verified" in error for error in errors)



def test_validator_rejects_incomplete_sample_to_group_mapping():
    samples = mk_samples(["modA", "modA", "modB", "modB"])
    manifest = group_split(samples, group_key="module_id", seed=7)
    manifest["sample_to_group"].pop("s001")

    errors = validate_split_manifest(manifest, samples)
    assert any("sample_to_group is missing sample IDs" in error for error in errors)
