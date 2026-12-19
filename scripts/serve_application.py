#!/usr/bin/env python3
"""Start the Wameed inspection API with explicit deployment configuration."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from wameed.application.api import create_app  # noqa: E402


def _port_from_environment() -> int:
    raw = os.environ.get("WAMEED_PORT", "8000")
    try:
        port = int(raw)
    except ValueError as exc:
        raise SystemExit("WAMEED_PORT must be an integer between 1 and 65535") from exc
    if not 1 <= port <= 65535:
        raise SystemExit("WAMEED_PORT must be an integer between 1 and 65535")
    return port


def _host_from_environment() -> str:
    host = os.environ.get("WAMEED_BIND_HOST", "127.0.0.1").strip()
    if not host:
        raise SystemExit("WAMEED_BIND_HOST must not be empty")
    return host


app = create_app(
    storage_dir=Path(os.environ.get("WAMEED_STORAGE_DIR", ROOT / "var" / "wameed")),
    config_root=Path(os.environ.get("WAMEED_CONFIG_ROOT", ROOT / "configs" / "imaging")),
)


if __name__ == "__main__":
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("Install the application extra: pip install -e '.[application]'") from exc
    uvicorn.run(
        app,
        host=_host_from_environment(),
        port=_port_from_environment(),
        reload=False,
        proxy_headers=False,
        server_header=False,
    )
