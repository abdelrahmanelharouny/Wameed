#!/usr/bin/env python3
"""Validate Phase 5.1 ELPV run evidence and prepare it for domain-owner review."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.classification.acceptance import validate_phase5_artifacts  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPO / "model_artifacts/phase5/elpv")
    parser.add_argument("--split-manifest", type=Path, default=REPO / "data/manifests/elpv/split_manifest.json")
    args = parser.parse_args()
    report = validate_phase5_artifacts(args.output_dir, split_manifest=args.split_manifest)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "READY_FOR_DOMAIN_REVIEW" else 2


if __name__ == "__main__":
    raise SystemExit(main())
