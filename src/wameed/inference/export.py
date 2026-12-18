"""Explicit PyTorch-to-ONNX export with checksummed artifact provenance."""
from __future__ import annotations

from pathlib import Path

from .artifacts import write_artifact_manifest


def export_torch_to_onnx(
    model,
    output_dir: str | Path,
    *,
    model_id: str,
    task: str,
    architecture: str,
    input_shape: tuple[int, ...],
    input_name: str = "image",
    output_names: tuple[str, ...] = ("output",),
    opset_version: int = 17,
    source_checkpoint: str | Path | None = None,
    preprocessing: dict | None = None,
    postprocessing: dict | None = None,
    labels: list[str] | None = None,
    provenance: dict | None = None,
) -> dict:
    """Export a model supplied by the caller; no checkpoint or dataset is guessed."""
    try:
        import torch
        import onnx
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "ONNX export requires pip install -e '.[onnx-export]'"
        ) from exc
    if len(input_shape) < 2 or any(
        not isinstance(size, int) or isinstance(size, bool) or size <= 0
        for size in input_shape
    ):
        raise ValueError("input_shape must contain positive integer dimensions")
    if not output_names or any(not str(name).strip() for name in output_names):
        raise ValueError("output_names must contain at least one non-empty name")
    if opset_version < 13:
        raise ValueError("opset_version must be >= 13 for the Wameed export contract")
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = root / f"{model_id}.onnx"
    temporary = root / f"{model_id}.tmp.onnx"
    if destination.exists() or temporary.exists():
        raise FileExistsError(destination)
    model.eval()
    try:
        model_device = next(model.parameters()).device
    except StopIteration:
        model_device = torch.device("cpu")
    dummy = torch.zeros(input_shape, dtype=torch.float32, device=model_device)
    dynamic_axes = {input_name: {0: "batch"}}
    dynamic_axes.update({name: {0: "batch"} for name in output_names})
    try:
        torch.onnx.export(
            model,
            dummy,
            str(temporary),
            export_params=True,
            opset_version=opset_version,
            do_constant_folding=True,
            input_names=[input_name],
            output_names=list(output_names),
            dynamic_axes=dynamic_axes,
        )
        graph = onnx.load(str(temporary))
        onnx.checker.check_model(graph)
        temporary.replace(destination)
    except Exception:
        if temporary.exists():
            temporary.unlink()
        raise
    source_digest = None
    if source_checkpoint is not None:
        from .artifacts import sha256_file

        source_path = Path(source_checkpoint).expanduser().resolve()
        if not source_path.is_file():
            destination.unlink(missing_ok=True)
            raise FileNotFoundError(source_path)
        source_digest = sha256_file(source_path)
    details = {
        "exporter": "torch.onnx.export",
        "torch_version": torch.__version__,
        "onnx_version": onnx.__version__,
        "opset_version": opset_version,
        "source_checkpoint": str(Path(source_checkpoint).resolve()) if source_checkpoint else None,
        "source_checkpoint_sha256": source_digest,
    }
    if provenance:
        details.update(provenance)
    manifest_path = write_artifact_manifest(
        root,
        model_id=model_id,
        task=task,
        architecture=architecture,
        model_format="onnx",
        model_file=destination.name,
        input_spec={"shape": list(input_shape), "dtype": "float32", "name": input_name},
        preprocessing=preprocessing,
        postprocessing=postprocessing,
        labels=labels,
        provenance=details,
        runtime={"opset_version": opset_version},
    )
    return {"model_path": str(destination), "manifest_path": str(manifest_path)}
