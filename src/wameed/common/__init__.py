"""Shared low-level helpers used across Wameed modules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_json(path: Path | str, payload: Any, allow_nan: bool = True) -> Path:
    """Write JSON atomically (tmp file + rename) and return the final path.

    ``allow_nan=False`` produces strict JSON (NaN/Infinity tokens impossible —
    used by processing reports). The tmp file is removed on any write failure,
    so an interrupted write can never leave a half-written target behind.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        tmp.write_text(json.dumps(payload, indent=2, sort_keys=False,
                                  allow_nan=allow_nan), encoding="utf-8")
        tmp.replace(p)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    return p


def read_json(path: Path | str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))
