"""Reproducible Phase 5 HOG+SVM and one grayscale ResNet-18 baseline."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import random
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from skimage.feature import hog
from sklearn.metrics import f1_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from .data import SEVERITY_LEVELS, load_elpv_experiment_data, load_grayscale_images
from .metrics import calibrate_probabilities, evaluate_probabilities, fit_temperature, select_uncertainty_threshold, softmax

EXPERIMENT_VERSION = "phase5.0.0"
CLASS_NAMES = ["0.00", "0.33", "0.67", "1.00"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _code_commit() -> str | None:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=2
        ).stdout.strip()
    except Exception:
        return None


def set_reproducible_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        torch.use_deterministic_algorithms(True, warn_only=True)
        if hasattr(torch.backends, "cudnn"):
            torch.backends.cudnn.deterministic = True
            torch.backends.cudnn.benchmark = False
    except ImportError:
        pass


def extract_hog_matrix(images: np.ndarray, model_config: dict | None = None) -> np.ndarray:
    """Extract a deterministic HOG-only descriptor (no hidden LBP/intensity mix)."""
    config = model_config or {}
    orientations = int(config.get("orientations", 9))
    pixels_per_cell = tuple(config.get("pixels_per_cell", (8, 8)))
    cells_per_block = tuple(config.get("cells_per_block", (2, 2)))
    block_norm = str(config.get("block_norm", "L2-Hys"))
    batch = np.asarray(images, dtype=np.float32)
    if batch.ndim != 3 or len(batch) == 0:
        raise ValueError("HOG input must have shape (N, H, W) and contain at least one image")
    vectors = [
        hog(
            image,
            orientations=orientations,
            pixels_per_cell=pixels_per_cell,
            cells_per_block=cells_per_block,
            block_norm=block_norm,
            feature_vector=True,
        )
        for image in batch
    ]
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.ndim != 2 or not np.isfinite(matrix).all():
        raise ValueError("HOG feature matrix is invalid")
    return matrix


def _write_predictions(
    path: Path,
    records,
    probabilities: np.ndarray,
    threshold: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "sample_id", "split", "group_id", "actual_native_severity", "actual_ordinal_level",
            "predicted_ordinal_level", "expected_predicted_severity", "calibrated_class_confidence",
            "decision_status", *[f"p_level_{name}" for name in CLASS_NAMES],
        ])
        levels = np.asarray(SEVERITY_LEVELS, dtype=np.float64)
        for record, probs in zip(records, probabilities):
            pred = int(np.argmax(probs))
            confidence = float(np.max(probs))
            writer.writerow([
                record.sample_id, record.split, record.group_id, record.severity, record.target,
                pred, float(probs @ levels), confidence,
                "PREDICTED" if confidence >= threshold else "UNCERTAIN",
                *[float(value) for value in probs],
            ])


def _model_card(model_name: str, model_version: str, metrics: dict, provenance: dict, training: dict, latency: dict) -> str:
    return f"""# Model Card — {model_name}

**Version:** {model_version}\n\n**Purpose:** research baseline for cell-level ELPV severity ranking.\n\n**Status:** trained artifact generated locally; not distributed by this repository.

## Intended task and labels

ELPV provides a cell-level defect-probability/severity proxy with four ordered
levels (0, 1/3, 2/3, 1). It does **not** provide defect-type labels. The model
predicts the ELPV severity level and its expected ordinal score; it does not
identify cracks, broken fingers, busbars, electrically isolated areas, or any
other physical defect class.

## Data and split

- Dataset: ELPV, 2,624 cell images, 300×300 grayscale.
- Image license: CC BY-NC-SA 4.0. Research/non-commercial training only;
  commercial use and redistribution of trained artifacts require a separate
  rights review and any permissions required by the dataset owners.
- Split policy: {provenance['split_policy']}.
- Split unit: {provenance['split_unit']}.
- Split manifest SHA-256: `{provenance['split_manifest_sha256']}`.
- Label CSV SHA-256: `{provenance['labels_csv_sha256']}`.

## Architecture and training

- Model: {model_name}.
- Input: one-channel grayscale, {training['image_size']}×{training['image_size']} pixels.
- Seed: {training['seed']}.
- Augmentation: none. No geometric/intensity augmentation was enabled without
  a physical-validity review.
- Model selection: validation macro-F1 (tie-break: lower validation ordinal MAE).
- Confidence calibration: scalar temperature scaling fitted on validation
  only. `UNCERTAIN` threshold is also selected on validation only.

## Inference latency

Measured forward/descriptor + classifier latency (preprocessing includes HOG for HOG+SVM; excludes image decoding and disk I/O):

```json
{json.dumps(latency, indent=2, sort_keys=True)}
```

## Evaluation

Test metrics (one-time held-out evaluation):

```json
{json.dumps(metrics, indent=2, sort_keys=True)}
```

## Known limitations and prohibited claims

- ELPV has no per-image module identifier. The split is disjoint by the
  committed near-duplicate grouping rule, **not** a verified cross-module split.
- ELPV's labels are subjective/proxy severity annotations and are not direct
  measurements of defect morphology, electrical isolation, I–V behavior, or
  power loss.
- No generalization claim is made for unseen camera models, module technologies,
  capture protocols, or field conditions.
- Confidence is described as calibrated class confidence, not as a validated
  probability that a cell contains a specific physical defect.
- This model is not a safety instrument and must not be used to authorize
  electrical work, replace I–V testing, or estimate watts.
- OOD detection is not implemented; unsupported domains require human review.
"""


def _evaluate_and_save(
    *, model_key: str, raw_val_logits: np.ndarray, raw_test_logits: np.ndarray,
    y_val: np.ndarray, y_test: np.ndarray, val_records, test_records, output_dir: Path,
    image_size: int, seed: int, min_coverage: float,
    model_artifact: Path, provenance: dict, training_config: dict, inference_latency: dict,
) -> dict[str, Any]:
    temperature = fit_temperature(raw_val_logits, y_val)
    val_probabilities = calibrate_probabilities(raw_val_logits, temperature)
    threshold = select_uncertainty_threshold(val_probabilities.max(axis=1), min_coverage=min_coverage)
    test_probabilities = calibrate_probabilities(raw_test_logits, temperature)
    val_metrics = evaluate_probabilities(
        val_probabilities, y_val, threshold, temperature, min_coverage_target=min_coverage
    )
    test_metrics = evaluate_probabilities(
        test_probabilities, y_test, threshold, temperature, min_coverage_target=min_coverage
    )
    model_dir = output_dir / model_key
    model_dir.mkdir(parents=True, exist_ok=True)
    _write_predictions(model_dir / "test_predictions.csv", test_records, test_probabilities, threshold)
    def by_module_type(probabilities, targets, sample_records):
        result = {}
        module_types = sorted({record.module_type for record in sample_records})
        for module_type in module_types:
            indices = [i for i, record in enumerate(sample_records) if record.module_type == module_type]
            result[module_type] = evaluate_probabilities(
                probabilities[indices], np.asarray(targets)[indices], threshold, temperature,
                min_coverage_target=min_coverage,
            )
        return result

    actual = np.asarray(y_test, dtype=np.int64)
    predicted = test_probabilities.argmax(axis=1)
    confidence = test_probabilities.max(axis=1)
    error_rows = []
    per_actual_class = {str(i): {"support": 0, "errors": 0} for i in range(4)}
    for index, (record, truth, guess) in enumerate(zip(test_records, actual, predicted)):
        per_actual_class[str(int(truth))]["support"] += 1
        if int(truth) != int(guess):
            per_actual_class[str(int(truth))]["errors"] += 1
            error_rows.append({
                "sample_id": record.sample_id,
                "module_type": record.module_type,
                "actual_level": int(truth),
                "predicted_level": int(guess),
                "absolute_ordinal_error": int(abs(int(truth) - int(guess))),
                "expected_severity": float(test_probabilities[index] @ np.asarray(SEVERITY_LEVELS)),
                "class_confidence": float(confidence[index]),
            })
    error_rows.sort(key=lambda item: (-item["class_confidence"], -item["absolute_ordinal_error"]))
    error_payload = {
        "n_test_samples": int(len(actual)),
        "n_misclassified": int(len(error_rows)),
        "error_rate": float(len(error_rows) / len(actual)),
        "per_actual_class": per_actual_class,
        "highest_confidence_errors": error_rows[:50],
        "interpretation": "Confusions describe ELPV severity-level disagreement, not physical defect-type errors.",
    }
    _json_write(model_dir / "error_analysis.json", error_payload)
    metrics_payload = {
        "model": model_key,
        "validation": val_metrics,
        "test": test_metrics,
        "validation_by_module_type": by_module_type(val_probabilities, y_val, val_records),
        "test_by_module_type": by_module_type(test_probabilities, y_test, test_records),
        "inference_latency": inference_latency,
        "error_analysis": "error_analysis.json",
        "test_evaluation_policy": "single evaluation after all model selection and calibration choices were frozen on validation",
    }
    _json_write(model_dir / "evaluation.json", metrics_payload)
    card = _model_card(model_key, EXPERIMENT_VERSION, metrics_payload, provenance, training_config, inference_latency)
    (model_dir / "MODEL_CARD.md").write_text(card, encoding="utf-8")
    return {
        "model": model_key,
        "artifact_path": str(model_artifact),
        "artifact_sha256": _sha256(model_artifact),
        "validation_macro_f1": val_metrics["macro_f1"],
        "validation_ordinal_severity_mae": val_metrics["ordinal_severity_mae"],
        "test": test_metrics,
        "calibration": test_metrics["calibration"],
        "inference_latency": inference_latency,
    }


def _measure_hog_latency(estimator, image: np.ndarray, model_config: dict | None = None, repetitions: int = 30) -> dict[str, Any]:
    """Measure one-cell HOG descriptor + SVC probability inference (no disk I/O)."""
    single = np.asarray(image, dtype=np.float32)[None, :, :]
    for _ in range(3):
        vector = extract_hog_matrix(single, model_config)
        estimator.decision_function(vector)
    samples = []
    for _ in range(repetitions):
        started = time.perf_counter()
        vector = extract_hog_matrix(single, model_config)
        estimator.decision_function(vector)
        samples.append((time.perf_counter() - started) * 1000.0)
    return {
        "scope": "HOG descriptor + SVC probability inference; excludes image decode/resize and disk I/O",
        "batch_size": 1,
        "repetitions": repetitions,
        "p50_ms": float(np.percentile(samples, 50)),
        "p95_ms": float(np.percentile(samples, 95)),
        "device": "CPU",
    }


def _measure_resnet_latency(model, image: np.ndarray, device: str, repetitions: int = 30) -> dict[str, Any]:
    """Measure one-cell ResNet forward latency, separated from decode and resize."""
    import torch
    sample = torch.from_numpy(np.asarray(image, dtype=np.float32)[None, None, :, :]).to(device)
    model.eval()
    def synchronize():
        if str(device).startswith("cuda"):
            torch.cuda.synchronize()
    with torch.no_grad():
        for _ in range(5):
            model(sample)
        synchronize()
        samples = []
        for _ in range(repetitions):
            synchronize()
            started = time.perf_counter()
            model(sample)
            synchronize()
            samples.append((time.perf_counter() - started) * 1000.0)
    return {
        "scope": "ResNet18 forward pass; excludes image decode/resize and disk I/O",
        "batch_size": 1,
        "repetitions": repetitions,
        "p50_ms": float(np.percentile(samples, 50)),
        "p95_ms": float(np.percentile(samples, 95)),
        "device": str(device),
    }


def train_hog_svm(
    images: dict[str, np.ndarray], labels: dict[str, np.ndarray], records: dict,
    output_dir: Path, seed: int, min_coverage: float, training_config: dict,
    provenance: dict, model_config: dict | None = None,
) -> dict[str, Any]:
    from joblib import dump

    model_config = model_config or {}
    fit_started = time.perf_counter()
    x_train = extract_hog_matrix(images["train"], model_config)
    x_val = extract_hog_matrix(images["val"], model_config)
    x_test = extract_hog_matrix(images["test"], model_config)
    estimator = Pipeline([
        ("scale", StandardScaler()),
        ("svc", SVC(
            kernel=model_config.get("kernel", "rbf"),
            C=float(model_config.get("C", 10.0)),
            gamma=model_config.get("gamma", "scale"),
            class_weight=model_config.get("class_weight", "balanced"),
            decision_function_shape="ovr", random_state=seed,
        )),
    ])
    estimator.fit(x_train, labels["train"])
    svc_classes = estimator.named_steps["svc"].classes_.tolist()
    if svc_classes != [0, 1, 2, 3]:
        raise RuntimeError(f"SVC learned unexpected class order: {svc_classes}")
    # Use multiclass OVR decision scores; temperature scaling is fitted on
    # the held-out validation partition below, avoiding SVC's deprecated
    # probability=True path and keeping calibration provenance explicit.
    val_logits = np.asarray(estimator.decision_function(x_val), dtype=np.float64)
    test_logits = np.asarray(estimator.decision_function(x_test), dtype=np.float64)
    if val_logits.shape != (len(labels["val"]), 4) or test_logits.shape != (len(labels["test"]), 4):
        raise RuntimeError("SVC decision scores must follow the four-class OVR order")

    model_dir = output_dir / "hog_svm"
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact = model_dir / "model.joblib"
    dump(estimator, artifact, compress=3)
    latency = _measure_hog_latency(estimator, images["test"][0], model_config)
    training_seconds = time.perf_counter() - fit_started
    result = _evaluate_and_save(
        model_key="hog_svm", raw_val_logits=val_logits, raw_test_logits=test_logits,
        y_val=labels["val"], y_test=labels["test"], val_records=records["val"], test_records=records["test"],
        output_dir=output_dir, image_size=training_config["image_size"], seed=seed,
        min_coverage=min_coverage, model_artifact=artifact,
        provenance=provenance, training_config=training_config, inference_latency=latency,
    )
    result["training_seconds"] = training_seconds
    return result


def _torch_logits(model, images: np.ndarray, device: str, batch_size: int = 64) -> np.ndarray:
    import torch
    from torch.utils.data import DataLoader, TensorDataset
    tensor = torch.from_numpy(np.asarray(images, dtype=np.float32)[:, None, :, :])
    loader = DataLoader(TensorDataset(tensor), batch_size=batch_size, shuffle=False, num_workers=0)
    model.eval()
    outputs = []
    with torch.no_grad():
        for (batch,) in loader:
            outputs.append(model(batch.to(device)).detach().cpu().numpy())
    return np.concatenate(outputs, axis=0)


def train_resnet18(
    images: dict[str, np.ndarray], labels: dict[str, np.ndarray], records: dict,
    output_dir: Path, seed: int, min_coverage: float, training_config: dict,
    provenance: dict, device: str, model_config: dict | None = None,
) -> dict[str, Any]:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset
    from .models import ResNet18

    model_config = model_config or {}
    if (model_config.get("architecture", "ResNet18") != "ResNet18"
            or model_config.get("pretrained", False)
            or int(model_config.get("in_channels", 1)) != 1
            or int(model_config.get("num_classes", 4)) != 4):
        raise ValueError("Phase 5 supports only from-scratch one-channel, four-class ResNet18")
    set_reproducible_seed(seed)
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is not available")

    x_train = torch.from_numpy(images["train"][:, None, :, :].astype(np.float32))
    y_train = torch.from_numpy(labels["train"].astype(np.int64))
    generator = torch.Generator().manual_seed(seed)
    train_loader = DataLoader(
        TensorDataset(x_train, y_train), batch_size=training_config["batch_size"],
        shuffle=True, num_workers=0, generator=generator,
    )
    model = ResNet18(num_classes=4, in_channels=1).to(device)
    counts = np.bincount(labels["train"], minlength=4).astype(np.float32)
    if np.any(counts == 0):
        raise RuntimeError("training partition must contain all four ordinal levels")
    class_weights = len(labels["train"]) / (4.0 * counts)
    criterion = nn.CrossEntropyLoss(weight=torch.tensor(class_weights, dtype=torch.float32, device=device))
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=float(model_config.get("learning_rate", 1e-4)),
        weight_decay=float(model_config.get("weight_decay", 1e-4)),
    )
    scheduler_config = model_config.get("scheduler", {})
    scheduler = torch.optim.lr_scheduler.StepLR(
        optimizer, step_size=int(scheduler_config.get("step_size", 10)),
        gamma=float(scheduler_config.get("gamma", 0.2)),
    )

    model_dir = output_dir / "resnet18"
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact = model_dir / "best_model.pt"
    best_f1, best_ordinal_mae, best_epoch, best_state = -1.0, float("inf"), 0, None
    epochs_without_improvement = 0
    history: list[dict[str, float]] = []
    started = time.perf_counter()
    for epoch in range(1, training_config["epochs"] + 1):
        model.train()
        running_loss, seen = 0.0, 0
        for batch_images, batch_targets in train_loader:
            batch_images, batch_targets = batch_images.to(device), batch_targets.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(batch_images), batch_targets)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.detach().cpu()) * len(batch_targets)
            seen += len(batch_targets)
        scheduler.step()
        val_logits = _torch_logits(model, images["val"], device)
        val_pred = val_logits.argmax(axis=1)
        val_f1 = float(f1_score(labels["val"], val_pred, average="macro", zero_division=0))
        val_probabilities = softmax(val_logits)
        severity_levels = np.asarray(SEVERITY_LEVELS, dtype=np.float64)
        val_expected_severity = val_probabilities @ severity_levels
        val_actual_severity = severity_levels[labels["val"]]
        val_ordinal_mae = float(np.mean(np.abs(val_actual_severity - val_expected_severity)))
        history.append({
            "epoch": float(epoch), "train_loss": running_loss / max(seen, 1),
            "validation_macro_f1": val_f1,
            "validation_ordinal_severity_mae": val_ordinal_mae,
        })
        improved = (
            val_f1 > best_f1 + 1e-6
            or (abs(val_f1 - best_f1) <= 1e-6 and val_ordinal_mae < best_ordinal_mae - 1e-6)
        )
        if improved:
            best_f1, best_ordinal_mae, best_epoch = val_f1, val_ordinal_mae, epoch
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
            torch.save({
                "state_dict": best_state, "architecture": "ResNet18", "in_channels": 1,
                "num_classes": 4, "image_size": training_config["image_size"],
                "seed": seed, "best_epoch": best_epoch, "validation_macro_f1": best_f1,
                "validation_ordinal_severity_mae": best_ordinal_mae,
            }, artifact)
            epochs_without_improvement = 0
        else:
            epochs_without_improvement += 1
        if epochs_without_improvement >= training_config["patience"]:
            break
    training_seconds = time.perf_counter() - started
    if best_state is None:
        raise RuntimeError("ResNet18 training did not produce a best checkpoint")
    model.load_state_dict(best_state)
    val_logits = _torch_logits(model, images["val"], device)
    test_logits = _torch_logits(model, images["test"], device)
    latency = _measure_resnet_latency(model, images["test"][0], device)
    _json_write(model_dir / "training_history.json", {
        "history": history, "best_epoch": best_epoch,
        "best_validation_macro_f1": best_f1,
        "best_validation_ordinal_severity_mae": best_ordinal_mae,
        "epochs_completed": len(history),
        "training_seconds": training_seconds,
    })
    result = _evaluate_and_save(
        model_key="resnet18", raw_val_logits=val_logits, raw_test_logits=test_logits,
        y_val=labels["val"], y_test=labels["test"], val_records=records["val"], test_records=records["test"],
        output_dir=output_dir, image_size=training_config["image_size"], seed=seed,
        min_coverage=min_coverage, model_artifact=artifact,
        provenance=provenance, training_config=training_config, inference_latency=latency,
    )
    result.update({
        "best_epoch": best_epoch,
        "best_validation_ordinal_severity_mae": best_ordinal_mae,
        "epochs_completed": len(history),
        "training_seconds": training_seconds,
        "device": device,
    })
    return result


def run_phase5_experiment(
    *, elpv_root: str | Path, split_manifest: str | Path, split_summary: str | Path,
    class_distribution: str | Path | None, output_dir: str | Path,
    models: str = "both", seed: int = 42, image_size: int = 128,
    epochs: int = 30, batch_size: int = 32, patience: int = 6,
    min_coverage: float = 0.80, device: str = "auto",
    config_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run only HOG+SVM and/or the one ResNet-18 baseline, comparing on validation."""
    if models not in {"both", "hog_svm", "resnet18"}:
        raise ValueError("models must be one of: both, hog_svm, resnet18")
    set_reproducible_seed(seed)
    started = time.perf_counter()
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    config_payload = None
    config_sha256 = None
    if config_path is not None:
        config_file = Path(config_path).resolve()
        if not config_file.is_file():
            raise FileNotFoundError(f"Phase 5 config file not found: {config_file}")
        config_bytes = config_file.read_bytes()
        config_sha256 = hashlib.sha256(config_bytes).hexdigest()
        import yaml
        config_payload = yaml.safe_load(config_bytes)
    model_configs = (config_payload or {}).get("models", {})
    records, provenance = load_elpv_experiment_data(
        elpv_root, split_manifest, split_summary, class_distribution
    )
    images, labels = {}, {}
    for split_name, split_records in records.items():
        images[split_name] = load_grayscale_images(split_records, image_size)
        labels[split_name] = np.asarray([record.target for record in split_records], dtype=np.int64)
    training_config = {
        "image_size": int(image_size), "seed": int(seed), "batch_size": int(batch_size),
        "epochs": int(epochs), "patience": int(patience),
        "optimizer": "AdamW for ResNet18; hyperparameters in model_configs",
        "scheduler": "StepLR for ResNet18; hyperparameters in model_configs",
        "class_balance": "SVC balanced class_weight; weighted cross entropy for ResNet18",
        "augmentation": "none; transformations require physical-validity review",
        "selection_metric": "validation macro-F1; tie-break lower validation ordinal severity MAE",
        "calibration": "temperature scaling and UNCERTAIN threshold fitted on validation only",
        "model_configs": model_configs,
    }
    results = []
    if models in {"both", "hog_svm"}:
        results.append(train_hog_svm(
            images, labels, records, output, seed, min_coverage, training_config,
            provenance, model_configs.get("hog_svm"),
        ))
    if models in {"both", "resnet18"}:
        results.append(train_resnet18(
            images, labels, records, output, seed, min_coverage, training_config,
            provenance, device, model_configs.get("resnet18"),
        ))
    ranking = sorted(
        [{"model": item["model"], "validation_macro_f1": item["validation_macro_f1"],
          "validation_ordinal_severity_mae": item["validation_ordinal_severity_mae"]}
         for item in results],
        key=lambda item: (-item["validation_macro_f1"], item["validation_ordinal_severity_mae"]),
    )
    try:
        import sklearn
        sklearn_version = sklearn.__version__
    except Exception:
        sklearn_version = None
    try:
        import torch
        torch_version, cuda_version = torch.__version__, torch.version.cuda
        hardware = torch.cuda.get_device_name(0) if torch.cuda.is_available() else platform.processor() or platform.machine()
    except Exception:
        torch_version, cuda_version = None, None
        hardware = platform.processor() or platform.machine()
    run_record = {
        "experiment_version": EXPERIMENT_VERSION, "code_commit": _code_commit(),
        "config_file": str(Path(config_path).resolve()) if config_path is not None else None,
        "config_sha256": config_sha256, "resolved_config": config_payload,
        "dataset": provenance,
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "numpy": np.__version__, "scikit_learn": sklearn_version,
                        "torch": torch_version, "cuda": cuda_version, "hardware": hardware},
        "training": training_config,
        "evaluation": {
            "validation_role": "model selection, temperature calibration and UNCERTAIN threshold selection are fitted on validation only",
            "test_role": "single held-out evaluation after validation choices were frozen",
            "test_not_used_for_selection": True, "evaluation_script_version": EXPERIMENT_VERSION,
        },
        "models": results, "validation_only_ranking": ranking,
        "wall_clock_seconds": time.perf_counter() - started,
    }
    _json_write(output / "experiment_record.json", run_record)
    _json_write(output / "comparison.json", {
        "ranking_basis": "validation macro-F1; tie-break lower validation ordinal severity MAE",
        "test_metrics_are_not_used_for_model_selection": True,
        "models": [
            {"model": item["model"], "validation_macro_f1": item["validation_macro_f1"],
             "validation_ordinal_severity_mae": item["validation_ordinal_severity_mae"],
             "test_macro_f1": item["test"]["macro_f1"],
             "test_balanced_accuracy": item["test"]["balanced_accuracy"],
             "test_ordinal_severity_mae": item["test"]["ordinal_severity_mae"],
             "test_ece": item["test"]["ece_15_bins"],
             "test_brier": item["test"]["multiclass_brier_score"]}
            for item in results
        ],
        "preferred_model_by_validation_only": ranking[0]["model"] if ranking else None,
    })
    return run_record
