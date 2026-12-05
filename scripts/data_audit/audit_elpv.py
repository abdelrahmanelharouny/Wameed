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

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from wameed.data.audit import audit_directory          # noqa: E402
from wameed.data.loaders import ELPVDatasetAdapter     # noqa: E402


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "data" / "raw" / "elpv"
    if not root.exists():
        print(f"ELPV raw copy not found at {root}", file=sys.stderr)
        return 1

    report = audit_directory(root)
    adapter = ELPVDatasetAdapter(root)
    _samples = adapter.load()  # load-for-parity; manifest is the persisted output
    manifest = adapter.build_manifest()

    out_dir = REPO / "data" / "manifests" / "elpv"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "audit_report.json").write_text(json.dumps(report, indent=2))
    (out_dir / "class_distribution.json").write_text(json.dumps(manifest, indent=2))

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
    (REPO / "reports" / "elpv_audit_summary.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("n_files", "n_images", "n_corrupt_images", "n_exact_duplicate_files")}))
    print(json.dumps({k: manifest[k] for k in ("n_samples", "defect_probability_distribution", "module_type_distribution")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
