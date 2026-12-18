#!/usr/bin/env python3
"""Generate the ELPV split manifest (DATA-004 / ML-007) and the perceptual
near-duplicate report (DATA-003).

ELPV has no per-image module identity (limitation L6), so physical grouping
is approximated as:
  1. perceptual near-duplicate clusters (same physical cell re-captured or
     lightly re-encoded; dHash Hamming <= threshold), unioned via near-dup
     grouping;
  2. individual samples otherwise.

Strata: (defect_probability, module_type) — severity-balanced partitions.
Deterministic seed (42). The manifest is validated for: full coverage, no
duplicate assignments, no group spanning splits, and identical-content
(SHA-256) leakage across splits.

Outputs (metadata only — safe to commit):
  data/manifests/elpv/near_duplicates.json
  data/manifests/elpv/split_manifest.json   (full, local; sha256 pinned in summary)
  data/manifests/elpv/split_summary.json    (aggregates + manifest fingerprint)

Usage: python scripts/data_audit/make_elpv_splits.py [root] [--threshold N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from wameed.common import write_json  # noqa: E402
from wameed.data.duplicates import find_near_duplicate_clusters  # noqa: E402
from wameed.data.loaders import ELPVDatasetAdapter  # noqa: E402
from wameed.data.splits import group_split, validate_split_manifest  # noqa: E402

SEED = 42
RATIOS = {"train": 0.7, "val": 0.15, "test": 0.15}
# Evidence-based near-duplicate policy (threshold sweep recorded in the
# manifest): 16x16 dHash (256-bit) at Hamming <= 4 keeps clusters small and
# overwhelmingly same-label. Loose settings (e.g., 8x8/64-bit <= 6) create
# false mega-clusters of structurally-similar cells (observed: one 1039-image
# cluster mixing every severity label) and are NOT used for governance.
DUP_MODE = "dhash"
DUP_SIZE = 16
DUP_THRESHOLD = 4


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=str(REPO / "data" / "raw" / "elpv"))
    parser.add_argument("--threshold", type=int, default=DUP_THRESHOLD,
                        help="max Hamming distance (of 256 bits) for near-duplicate linkage")
    parser.add_argument(
        "--output-dir", type=Path, default=REPO / "data" / "manifests" / "elpv",
        help="directory for generated split and duplicate manifests",
    )
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    out_dir = args.output_dir.expanduser().resolve()
    if not root.exists():
        print(f"ELPV raw copy not found at {root}", file=sys.stderr)
        return 1

    adapter = ELPVDatasetAdapter(root)
    samples = adapter.load()
    print(f"loaded {len(samples)} samples; hashing (dHash + SHA-256)...")

    # SHA-256 (streamed) for exact-leak validation
    from wameed.data.audit import sha256_file

    for s in samples:
        s.sha256 = sha256_file(s.image_path)

    dup_report = find_near_duplicate_clusters(
        [s.image_path for s in samples], threshold=args.threshold,
        mode=DUP_MODE, size=DUP_SIZE,
    )
    dup_report["threshold_sweep_note"] = (
        "Sweep on this dataset (256-bit dHash): th<=4 -> 4 clusters/10 images/1 mixed-label; "
        "th=8 -> 28/67/5; th=12 -> 86/221/20; th>=16 -> mega-clusters up to 745 images with "
        "mass label mixing. Governance uses th=4 (conservative true-duplicate criterion); "
        "looser similarity groups are recorded as analysis-only, never as split groups."
    )
    dup_report["governance_rule"] = (
        "Only clusters from this report (256-bit dHash, Hamming <= %d) share a split group. "
        "They are treated as candidate same-physical-source images." % args.threshold
    )
    dup_by_path = {p: gid for gid, paths in
                   ((f"nd_{i:04d}", cluster) for i, cluster in enumerate(dup_report["clusters_gt1"]))
                   for p in paths}
    for s in samples:
        s.metadata["dup_group"] = dup_by_path.get(s.image_path, s.sample_id)
        s.metadata["stratum"] = (
            f"prob_{s.native_labels['defect_probability']}_{s.native_labels['module_type']}"
        )

    manifest = group_split(
        samples,
        ratios=RATIOS,
        seed=SEED,
        group_key="dup_group",
        strata_key=lambda s: s.metadata["stratum"],
    )
    errors = validate_split_manifest(manifest, samples)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(
        out_dir / "near_duplicates.json",
        {**dup_report,
         "grouping_rule": "near-duplicate clusters share one split group (leakage rule)"},
        allow_nan=False,
    )
    split_manifest = {
        "dataset_id": "elpv",
        "generated_on": "2026-12-04",
        "seed": SEED,
        "ratios": RATIOS,
        "grouping_policy": (
            "Each sample is its own group unless it belongs to a perceptual "
            "near-duplicate cluster (16x16 dHash, 256-bit, Hamming <= %d); clusters share "
            "one group. ELPV has no module IDs (limitation L6) — documented in "
            "every experiment record." % args.threshold
        ),
        "stratification": "strata = (defect_probability, module_type)",
        "n_samples": manifest["n_samples"],
        "n_groups": manifest["n_groups"],
        "split_sizes": manifest["split_sizes"],
        "split_sample_ids": manifest["split_sample_ids"],
        "group_assignment": manifest["group_assignment"],
        "sample_to_group": manifest["sample_to_group"],
        "validation_errors": errors,
    }
    write_json(out_dir / "split_manifest.json", split_manifest, allow_nan=False)

    summary = {
        "n_samples": manifest["n_samples"],
        "n_groups": manifest["n_groups"],
        "split_sizes": manifest["split_sizes"],
        "near_dup_clusters_gt1": dup_report["n_clusters_gt1"],
        "near_dup_images_in_clusters": dup_report["n_images_in_multi_clusters"],
        "validation_errors": errors,
        "split_manifest_sha256": None,  # filled below
        "reproducibility": (
            "The full split_manifest.json is deterministic from (seed=42, ratios, "
            "near-duplicate clusters, sorted sample order). Re-run this script with "
            "the authorized local copy to regenerate it byte-identically; the "
            "sha256 below pins the exact artifact."
        ),
    }
    manifest_bytes = (out_dir / "split_manifest.json").read_bytes()
    import hashlib
    summary["split_manifest_sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    write_json(out_dir / "split_summary.json", summary, allow_nan=False)
    print(json.dumps(summary, indent=2))
    return 0 if not errors else 2


if __name__ == "__main__":
    sys.exit(main())
