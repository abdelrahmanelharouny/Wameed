#!/usr/bin/env python3
"""Validate the evidence manifest for a Wameed production release."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wameed.release.gates import evaluate_release_readiness  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", type=Path, required=True,
        help="Release evidence JSON manifest.",
    )
    parser.add_argument(
        "--repo-root", type=Path, default=ROOT,
        help="Repository root used to resolve and hash evidence files.",
    )
    parser.add_argument(
        "--expected-commit",
        help="Expected full source commit SHA (defaults to GITHUB_SHA or local git HEAD).",
    )
    parser.add_argument(
        "--output", type=Path,
        help="Optional path for the machine-readable JSON readiness report.",
    )
    parser.add_argument(
        "--report-only", action="store_true",
        help="Write/report BLOCKED status without returning a blocking exit code.",
    )
    args = parser.parse_args()

    try:
        payload = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        parser.error(f"cannot read release manifest: {exc}")

    result = evaluate_release_readiness(
        payload,
        args.repo_root,
        expected_commit=args.expected_commit or os.environ.get("GITHUB_SHA"),
    )
    serialized = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    print(serialized, end="")

    if args.output:
        output = args.output.expanduser()
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(output.name + ".tmp")
        temporary.write_text(serialized, encoding="utf-8")
        temporary.replace(output)

    if result["status"] == "READY_FOR_RELEASE" or args.report_only:
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
