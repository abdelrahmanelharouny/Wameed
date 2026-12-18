#!/usr/bin/env python3
"""Audit the local SUPSI PV_EL_HDR_BW_Test_DB copy (official Mendeley download).

Performs:
  1. file-integrity audit of the extracted dataset tree (wameed.data.audit)
  2. measurement-set manifest via the SUPSI adapter (counts, per-cell sets,
     degradation distribution, power-loss protocol stats)
  3. CSV <-> images cross-check (EL file names vs images/EL, BW/HDR siblings)

Outputs (metadata only — safe to commit):
  data/manifests/supsi_pv_el_hdr_bw/audit_report.json
  data/manifests/supsi_pv_el_hdr_bw/dataset_manifest.json
  reports/supsi_audit_summary.md

Usage: python scripts/data_audit/audit_supsi.py [root]
Default root: data/raw/supsi/PV_EL_HDR_BW_Test_DB
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from wameed.data.audit import audit_directory, sha256_file  # noqa: E402
from wameed.data.loaders import SUPSIDatasetAdapter  # noqa: E402


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        REPO / "data" / "raw" / "supsi" / "PV_EL_HDR_BW_Test_DB"
    )
    if not root.exists():
        print(f"SUPSI dataset root not found at {root}", file=sys.stderr)
        return 1

    report = audit_directory(root)
    adapter = SUPSIDatasetAdapter(root)
    _samples = adapter.load()  # load-for-parity; manifest is the persisted output
    manifest = adapter.build_manifest()

    # archive provenance (zip hash) if the archive is still alongside
    zip_path = root.parent / "PV_EL_HDR_BW_TestDB_v1.zip"
    zip_sha = sha256_file(zip_path) if zip_path.exists() else None

    out_dir = REPO / "data" / "manifests" / "supsi_pv_el_hdr_bw"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "audit_report.json").write_text(json.dumps(report, indent=2))
    manifest["archive_zip_sha256"] = zip_sha
    (out_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2))

    md = [
        "# SUPSI PV_EL_HDR_BW_Test_DB — Local Audit Summary",
        "",
        f"- Audit date: 2026-12-04 (UTC) — local copy `{root}`",
        "- Source: official Mendeley 'download all' zip (DOI 10.17632/pxyzzkbs4b.1); CC BY 4.0",
        f"- Archive SHA-256: `{(zip_sha or 'n/a')}`",
        f"- Files: **{report['n_files']}**; images: **{report['n_images']}**; corrupt: **{report['n_corrupt_images']}**",
        f"- Exact duplicate files: **{report['n_exact_duplicate_files']}**",
        f"- Dimensions: {report['image_dimensions']}; bit depths: {report['image_bit_depths']}",
        f"- Measurement sets loaded by adapter: **{manifest['n_sets']}**",
        f"- Sets per cell: `{manifest['sets_per_cell']}`",
        f"- Degradation levels: `{manifest['degradation_level_distribution']}`",
        f"- Power-output-loss (protocol) stats: `{manifest['power_output_loss_pct_protocol_stats']}`",
        f"- Missing sibling images: `{manifest['missing_sibling_images']}`",
        "",
        f"**Physical-specimen rule (L5):** {manifest['physical_specimen_warning']}",
        "",
        f"**Power-label semantics:** {manifest['power_label_semantics']}",
        "",
        "Per-project policy, full per-image hash tables are NOT committed.",
    ]
    (REPO / "reports" / "supsi_audit_summary.md").write_text("\n".join(md), encoding="utf-8")

    print(json.dumps({k: report[k] for k in ("n_files", "n_images", "n_corrupt_images", "n_exact_duplicate_files")}))
    print(json.dumps({k: manifest[k] for k in ("n_sets", "sets_per_cell", "degradation_level_distribution",
                                               "power_output_loss_pct_protocol_stats")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
