#!/usr/bin/env python3
"""Start the Wameed inspection API with explicit storage and configuration paths."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wameed.application.api import create_app  # noqa: E402

app = create_app(
    storage_dir=Path(os.environ.get("WAMEED_STORAGE_DIR", ROOT / "var" / "wameed")),
    config_root=Path(os.environ.get("WAMEED_CONFIG_ROOT", ROOT / "configs" / "imaging")),
)


if __name__ == "__main__":
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("Install the application extra: pip install -e '.[application]'") from exc
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
