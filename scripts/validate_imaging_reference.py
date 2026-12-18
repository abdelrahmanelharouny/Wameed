#!/usr/bin/env python3
"""Validate real annotated cell/module captures against declared acceptance criteria."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wameed.imaging.reference_validation import (  # noqa: E402
    ReferenceValidationError,
    validate_imaging_reference_set,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="annotated real-camera reference manifest")
    parser.add_argument("--output", type=Path, required=True, help="validation report JSON")
    args = parser.parse_args()
    try:
        report = validate_imaging_reference_set(args.manifest)
    except ReferenceValidationError as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix(args.output.suffix + ".tmp")
    temp.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8")
    temp.replace(args.output)
    print(json.dumps({
        "status": report["status"],
        "accepted": report["accepted"],
        "reference_set_id": report["reference_set_id"],
        "camera_profile_id": report["camera_profile_id"],
        "sample_count": report["sample_count"],
        "acceptance_failures": report["acceptance_failures"],
        "output": str(args.output),
    }, indent=2))
    return 0 if report["accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
