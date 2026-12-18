"""ONNX static quantization requiring an explicit, reproducible calibration corpus."""
from __future__ import annotations

from pathlib import Path


def quantize_onnx_static(
    model_path: str | Path,
    output_path: str | Path,
    calibration_batches,
    *,
    input_name: str,
    calibration_method: str = "minmax",
) -> dict:
    """Produce an INT8 QDQ model using caller-supplied representative float32 batches.

    Calibration data is consumed in-memory and is never silently downloaded or
    inferred from training/test folders. The caller is responsible for proving
    that the calibration partition is representative and leakage-free.
    """
    try:
        import numpy as np
        from onnxruntime.quantization import (
            CalibrationDataReader,
            CalibrationMethod,
            QuantFormat,
            QuantType,
            quantize_static,
        )
    except ImportError as exc:  # pragma: no cover
        raise ImportError("static ONNX quantization requires ONNX Runtime") from exc
    source = Path(model_path).expanduser().resolve()
    destination = Path(output_path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if destination.exists():
        raise FileExistsError(destination)
    methods = {
        "minmax": CalibrationMethod.MinMax,
        "entropy": CalibrationMethod.Entropy,
        "percentile": CalibrationMethod.Percentile,
    }
    if calibration_method not in methods:
        raise ValueError(f"unsupported calibration method: {calibration_method}")
    batches = []
    for index, batch in enumerate(calibration_batches):
        array = np.asarray(batch, dtype=np.float32)
        if array.ndim < 2 or not array.size or not np.isfinite(array).all():
            raise ValueError(f"calibration batch {index} is empty, invalid or non-finite")
        batches.append(array)
    if not batches:
        raise ValueError("at least one representative calibration batch is required")

    class Reader(CalibrationDataReader):
        def __init__(self, data):
            self.data = iter(data)

        def get_next(self):
            try:
                return {input_name: next(self.data)}
            except StopIteration:
                return None

    destination.parent.mkdir(parents=True, exist_ok=True)
    quantize_static(
        str(source),
        str(destination),
        Reader(batches),
        quant_format=QuantFormat.QDQ,
        activation_type=QuantType.QInt8,
        weight_type=QuantType.QInt8,
        calibrate_method=methods[calibration_method],
        per_channel=True,
    )
    if not destination.is_file() or destination.stat().st_size == 0:
        destination.unlink(missing_ok=True)
        raise RuntimeError("ONNX Runtime did not produce a non-empty quantized model")
    return {
        "schema_version": "wameed.onnx-quantization.v1",
        "source_model": str(source),
        "quantized_model": str(destination),
        "format": "QDQ",
        "activation_type": "QInt8",
        "weight_type": "QInt8",
        "calibration_method": calibration_method,
        "calibration_batch_count": len(batches),
        "calibration_sample_count": int(sum(batch.shape[0] for batch in batches)),
        "calibration_provenance_required": True,
        "claim_limit": "Quantization output is not accepted until parity and target-device latency are measured.",
    }
