#!/usr/bin/env python3
"""Run the Wameed audit pipeline on the local ELPV copy (official PyPI wheel).

Outputs (metadata only — safe to commit):
  data/manifests/elpv/audit_report.json      full audit report
  data/manifests/elpv/class_distribution.json label distributions
  reports/elpv_audit_summary.md              human-readable summary

Usage:
  python scripts/data_audit/audit_elpv.py [root]

Default root: data/raw/elpv (obtained via: pip install elpv-dataset, then copy
elpv_dataset/data/ -> data/raw/elpv/). See docs/datasets/download_access.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from wameed.common import write_json  # noqa: E402
from wameed.data.audit import audit_directory          # noqa: E402
from wameed.data.loaders import ELPVDatasetAdapter     # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=REPO / "data" / "raw" / "elpv")
    parser.add_argument(
        "--output-dir", type=Path, default=REPO / "data" / "manifests" / "elpv"
    )
    parser.add_argument(
        "--summary-output", type=Path, default=REPO / "reports" / "elpv_audit_summary.md"
    )
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    out_dir = args.output_dir.expanduser().resolve()
    summary_output = args.summary_output.expanduser().resolve()
    if not root.exists():
        print(f"ELPV raw copy not found at {root}", file=sys.stderr)
        return 1

    report = audit_directory(root)
    adapter = ELPVDatasetAdapter(root)
    _samples = adapter.load()  # load-for-parity; manifest is the persisted output
    manifest = adapter.build_manifest()

    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "audit_report.json", report, allow_nan=False)
    write_json(out_dir / "class_distribution.json", manifest, allow_nan=False)

    md = [
        "# ELPV Local Audit Summary",
        "",
        f"- Audit date: 2026-12-04 (UTC) — local copy `{root}`",
        "- Source: official `elpv-dataset` PyPI wheel (see registry)",
        f"- Files: **{report['n_files']}**; images: **{report['n_images']}**; corrupt: **{report['n_corrupt_images']}**",
        f"- Exact duplicate files: **{report['n_exact_duplicate_files']}**",
        f"- Dimensions: {report['image_dimensions']}; bit depths: {report['image_bit_depths']}",
        f"- Samples loaded by adapter: **{manifest['n_samples']}**",
        f"- Defect-probability distribution: `{manifest['defect_probability_distribution']}`",
        f"- Module-type distribution: `{manifest['module_type_distribution']}`",
        f"- labels.csv SHA-256: `{manifest['labels_csv_sha256'][:16]}...`",
        "",
        "Per-project policy, full per-image hash tables are NOT committed.",
    ]
    summary_output.parent.mkdir(parents=True, exist_ok=True)
    summary_output.write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("n_files", "n_images", "n_corrupt_images", "n_exact_duplicate_files")}))
    print(json.dumps({k: manifest[k] for k in ("n_samples", "defect_probability_distribution", "module_type_distribution")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
