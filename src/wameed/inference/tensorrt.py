"""TensorRT engine-build wrapper with explicit precision and calibration gates."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def build_tensorrt_engine(
    onnx_path: str | Path,
    output_path: str | Path,
    *,
    precision: str = "fp16",
    workspace_mb: int = 2048,
    calibration_cache: str | Path | None = None,
    timeout_seconds: float = 1800,
) -> dict:
    """Build through NVIDIA trtexec; this function does not claim target validation."""
    source = Path(onnx_path).expanduser().resolve()
    destination = Path(output_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if destination.exists():
        raise FileExistsError(destination)
    if precision not in {"fp32", "fp16", "int8"}:
        raise ValueError("precision must be fp32, fp16 or int8")
    if workspace_mb < 256 or timeout_seconds <= 0:
        raise ValueError("workspace_mb must be >=256 and timeout_seconds must be positive")
    executable = shutil.which("trtexec")
    if not executable:
        raise RuntimeError("trtexec was not found; install NVIDIA TensorRT on the target host")
    command = [executable, f"--onnx={source}", f"--saveEngine={destination}",
               f"--memPoolSize=workspace:{workspace_mb}"]
    if precision == "fp16":
        command.append("--fp16")
    elif precision == "int8":
        if calibration_cache is None:
            raise ValueError("INT8 TensorRT build requires an explicit calibration cache")
        cache = Path(calibration_cache).expanduser().resolve()
        if not cache.is_file() or cache.stat().st_size == 0:
            raise ValueError("INT8 calibration cache must exist and be non-empty")
        command.extend(["--int8", f"--calib={cache}"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    log_path = destination.with_suffix(destination.suffix + ".build.log")
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=float(timeout_seconds), check=False
        )
    except subprocess.TimeoutExpired as exc:
        log_path.write_text(
            str(exc.stdout or "") + "\nBUILD TIMEOUT\n" + str(exc.stderr or ""),
            encoding="utf-8",
        )
        destination.unlink(missing_ok=True)
        raise RuntimeError("TensorRT engine build timed out") from exc
    log_path.write_text(
        (result.stdout or "") + "\n" + (result.stderr or ""), encoding="utf-8"
    )
    if result.returncode != 0 or not destination.is_file() or destination.stat().st_size == 0:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"TensorRT engine build failed; inspect {log_path}")
    return {
        "schema_version": "wameed.tensorrt-build.v1",
        "engine_path": str(destination),
        "build_log": str(log_path),
        "precision": precision,
        "workspace_mb": workspace_mb,
        "command": command,
        "return_code": result.returncode,
        "target_device_validation": "NOT_PERFORMED",
    }
