#!/usr/bin/env python3
"""Evaluate held-out classification prediction evidence under the Phase 14 contract."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from wameed.validation.metrics import MetricsContractError, evaluate_prediction_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        payload = json.loads(args.predictions.read_text(encoding="utf-8"))
        result = evaluate_prediction_manifest(payload)
    except (OSError, json.JSONDecodeError, MetricsContractError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": "complete",
        "model_id": result["model_id"],
        "test_samples": result["test"]["sample_count"],
        "accuracy": result["test"]["accuracy"],
        "output": str(args.output),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
