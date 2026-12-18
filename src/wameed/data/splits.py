"""Group-aware, leakage-checked dataset splitting (DATA-004 / master §10.5-10.6).

Rules implemented:
- Samples sharing a physical source (module / cell / damage sequence) share a
  group; a group is never split across partitions.
- Deterministic given ``seed``; every decision is recorded in the manifest.
- Validation detects: unassigned/duplicated sample ids, groups spanning
  multiple splits, and exact-duplicate (hash) leakage across splits.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Callable, Iterable

from .loaders.base import Sample

SplitName = str  # "train" | "val" | "test"
DEFAULT_RATIOS = {"train": 0.7, "val": 0.15, "test": 0.15}


def group_split(
    samples: Iterable[Sample],
    ratios: dict[str, float] | None = None,
    seed: int = 42,
    group_key: Callable[[Sample], str] | str | None = None,
    strata_key: Callable[[Sample], str] | None = None,
) -> dict:
    """Assign every sample to one split; return manifest dict.

    ``group_key`` resolves the physical-source group of a sample (string key or
    callable). ``strata_key`` optionally balances group allocation across a
    stratum (e.g., class label) by round-robin between strata buckets.
    """
    ratios = dict(ratios or DEFAULT_RATIOS)
    total = sum(ratios.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"ratios must sum to 1.0, got {total}")

    samples = list(samples)
    if not samples:
        raise ValueError("no samples to split")
    sample_ids = [s.sample_id for s in samples]
    if len(set(sample_ids)) != len(sample_ids):
        raise ValueError("sample_id values must be unique before splitting")

    def resolve_group(s: Sample) -> str:
        if group_key is None:
            return s.sample_id  # no identity info: each sample is its own group
        if isinstance(group_key, str):
            return str(s.metadata.get(group_key, s.sample_id))
        return str(group_key(s))

    groups: dict[str, list[Sample]] = defaultdict(list)
    sample_to_group: dict[str, str] = {}
    strata_of_group: dict[str, str] = {}
    for s in samples:
        g = resolve_group(s)
        groups[g].append(s)
        sample_to_group[s.sample_id] = g
        if strata_key is not None and g not in strata_of_group:
            strata_of_group[g] = strata_key(groups[g][0])

    rng = random.Random(seed)
    group_ids = sorted(groups)  # sort first => determinism independent of dict order
    by_stratum: dict[str, list[str]] = defaultdict(list)
    for g in group_ids:
        by_stratum[strata_of_group.get(g, "")].append(g)
    ordered: list[str] = []
    # interleave strata round-robin, then shuffle within the whole pass per stratum
    for k in sorted(by_stratum):
        rng.shuffle(by_stratum[k])
    idx = 0
    while len(ordered) < len(group_ids):
        progressed = False
        for k in sorted(by_stratum):
            if idx < len(by_stratum[k]):
                ordered.append(by_stratum[k][idx])
                progressed = True
        if not progressed:
            break
        idx += 1

    sizes = {name: int(round(r * len(group_ids))) for name, r in ratios.items()}
    assigned: dict[str, str] = {}
    pos = 0
    names = list(ratios)
    for i, name in enumerate(names):
        count = sizes[name]
        if i == len(names) - 1:  # last split absorbs rounding remainder
            count = len(group_ids) - pos
        for g in ordered[pos: pos + count]:
            assigned[g] = name
        pos += count

    split_samples: dict[str, list[str]] = {name: [] for name in names}
    for g, split in assigned.items():
        for s in groups[g]:
            split_samples[split].append(s.sample_id)

    return {
        "seed": seed,
        "ratios": ratios,
        "n_samples": len(samples),
        "n_groups": len(group_ids),
        "group_sizes": {g: len(groups[g]) for g in sorted(groups)},
        # group_assignment is group_id -> split; sample_to_group is the
        # independent sample_id -> group_id mapping used by the validator.
        "group_assignment": dict(sorted(assigned.items())),
        "sample_to_group": dict(sorted(sample_to_group.items())),
        "split_sample_ids": {k: sorted(v) for k, v in split_samples.items()},
        "split_sizes": {k: len(v) for k, v in split_samples.items()},
        "stratified": strata_key is not None,
    }


def validate_split_manifest(manifest: dict, samples: Iterable[Sample]) -> list[str]:
    """Check a split manifest for leakage and coverage. Returns error list."""
    errors: list[str] = []
    sample_list = list(samples)
    ids = {s.sample_id for s in sample_list}
    sha_of: dict[str, str | None] = {s.sample_id: s.sha256 for s in sample_list}
    group_assignment = manifest.get("group_assignment", {})
    if not isinstance(group_assignment, dict):
        errors.append("group_assignment must be a group_id -> split mapping")
        group_assignment = {}
    sample_to_group = manifest.get("sample_to_group")
    if not isinstance(sample_to_group, dict):
        errors.append(
            "group integrity cannot be independently verified: "
            "manifest is missing the sample_id -> group_id mapping"
        )
        sample_to_group = {}
    else:
        missing_group_map = ids - set(sample_to_group)
        extra_group_map = set(sample_to_group) - ids
        if missing_group_map:
            errors.append(
                f"sample_to_group is missing sample IDs: {sorted(missing_group_map)[:10]}"
            )
        if extra_group_map:
            errors.append(
                f"sample_to_group references unknown sample IDs: {sorted(extra_group_map)[:10]}"
            )

    assigned: list[str] = []
    for split, split_ids in manifest["split_sample_ids"].items():
        assigned.extend(split_ids)
        for sid in split_ids:
            if sid not in ids:
                errors.append(f"manifest references unknown sample: {sid}")
    dupes = {sid for sid in assigned if assigned.count(sid) > 1}
    if dupes:
        errors.append(f"samples assigned to multiple splits: {sorted(dupes)[:10]}")
    missing = ids - set(assigned)
    if missing:
        errors.append(f"unassigned samples: {sorted(missing)[:10]}")

    # group integrity
    split_of_sample: dict[str, str] = {}
    for split, split_ids in manifest["split_sample_ids"].items():
        for sid in split_ids:
            split_of_sample[sid] = split
    group_to_splits: dict[str, set[str]] = defaultdict(set)
    for sid in assigned:
        group_id = sample_to_group.get(sid)
        if group_id is not None:
            group_to_splits[str(group_id)].add(split_of_sample[sid])
    for group_id, splits in sorted(group_to_splits.items()):
        if len(splits) > 1:
            errors.append(f"group {group_id} spans multiple splits: {sorted(splits)}")
        declared_split = group_assignment.get(group_id)
        if declared_split is None:
            errors.append(f"group_assignment is missing group: {group_id}")
        elif len(splits) == 1 and declared_split != next(iter(splits)):
            errors.append(
                f"group_assignment mismatch for {group_id}: "
                f"declared {declared_split}, actual {next(iter(splits))}"
            )

    # exact-duplicate leakage across splits (only when hashes are available)
    hash_to_splits: dict[str, set[str]] = defaultdict(set)
    for sid in assigned:
        h = sha_of.get(sid)
        if h:
            hash_to_splits[h].add(split_of_sample[sid])
    for h, splits in sorted(hash_to_splits.items()):
        if len(splits) > 1:
            errors.append(f"identical file content (sha256 {h[:12]}...) present in multiple splits: {sorted(splits)}")
    return errors
