"""Optional inference backend adapters; accelerator runtimes are imported lazily."""
from __future__ import annotations

from pathlib import Path


class InferenceBackendError(RuntimeError):
    """Raised when an inference backend cannot load or execute its model."""


class OnnxRuntimeBackend:
    """Execute an ONNX artifact through explicitly selected ONNX Runtime providers."""

    def __init__(
        self,
        model_path: str | Path,
        *,
        providers: list[str] | None = None,
        input_name: str | None = None,
    ) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover
            raise ImportError("install the inference extra: pip install -e '.[inference]'") from exc
        self.session = ort.InferenceSession(
            str(Path(model_path).expanduser().resolve()),
            providers=providers or ["CPUExecutionProvider"],
        )
        inputs = self.session.get_inputs()
        if not inputs:
            raise InferenceBackendError("ONNX model declares no input tensors")
        if input_name is None:
            if len(inputs) != 1:
                raise InferenceBackendError("input_name is required for multi-input ONNX models")
            input_name = inputs[0].name
        if input_name not in {item.name for item in inputs}:
            raise InferenceBackendError(f"ONNX model has no input named {input_name!r}")
        self.input_name = input_name
        self.output_names = [item.name for item in self.session.get_outputs()]

    def run(self, inputs):
        import numpy as np

        array = np.asarray(inputs)
        if array.dtype != np.float32:
            array = array.astype(np.float32, copy=False)
        outputs = self.session.run(self.output_names, {self.input_name: array})
        return {name: value for name, value in zip(self.output_names, outputs)}


class TorchModuleBackend:
    """Run a PyTorch module in inference mode with optional CUDA synchronization."""

    def __init__(self, model, *, device: str = "cpu") -> None:
        try:
            import torch
        except ImportError as exc:  # pragma: no cover
            raise ImportError("PyTorch backend requires pip install -e '.[ml]'") from exc
        self.torch = torch
        self.device = torch.device(device)
        self.model = model.to(self.device).eval()

    def synchronize(self) -> None:
        if self.device.type == "cuda":
            self.torch.cuda.synchronize(self.device)

    def run(self, inputs):
        torch = self.torch
        tensor = inputs if isinstance(inputs, torch.Tensor) else torch.as_tensor(inputs)
        tensor = tensor.to(self.device)
        with torch.inference_mode():
            output = self.model(tensor)
        if isinstance(output, dict):
            return {
                str(name): value.detach().cpu().numpy() if hasattr(value, "detach") else value
                for name, value in output.items()
            }
        if isinstance(output, (tuple, list)):
            return {
                f"output_{index}": value.detach().cpu().numpy()
                if hasattr(value, "detach") else value
                for index, value in enumerate(output)
            }
        return {"output_0": output.detach().cpu().numpy()}
