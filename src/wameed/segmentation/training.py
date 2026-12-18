"""Reproducible U-Net training and held-out MSPS segmentation evaluation."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import random
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

from .metrics import binary_segmentation_metrics, select_validation_threshold
from .model import UNet, binary_segmentation_loss
from .segformer import SegFormerTiny
from .msps import MSPSMaskDataset


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _code_commit() -> str | None:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        ).stdout.strip()
    except Exception:
        return None


def _seed_everything(seed: int) -> None:
    import torch

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def _split_training_pool(
    dataset: MSPSMaskDataset,
    *,
    seed: int,
    validation_fraction: float,
) -> tuple[list[int], list[int]]:
    if not 0.05 <= validation_fraction <= 0.30:
        raise ValueError("validation_fraction must be between 0.05 and 0.30")
    rng = random.Random(seed)
    strata = {
        True: [index for index, pair in enumerate(dataset.pairs) if pair.has_defect],
        False: [index for index, pair in enumerate(dataset.pairs) if not pair.has_defect],
    }
    train_indices: list[int] = []
    validation_indices: list[int] = []
    for indices in strata.values():
        shuffled = indices.copy()
        rng.shuffle(shuffled)
        if len(shuffled) <= 1:
            train_indices.extend(shuffled)
            continue
        count = max(1, int(round(len(shuffled) * validation_fraction)))
        count = min(count, len(shuffled) - 1)
        validation_indices.extend(shuffled[:count])
        train_indices.extend(shuffled[count:])
    rng.shuffle(train_indices)
    rng.shuffle(validation_indices)
    if not train_indices or not validation_indices:
        raise ValueError("training/validation split produced an empty partition")
    return train_indices, validation_indices


def _loader(dataset, indices, *, batch_size: int, shuffle: bool, pin_memory: bool):
    from torch.utils.data import DataLoader, Subset

    return DataLoader(
        Subset(dataset, indices),
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=0,
        pin_memory=pin_memory,
    )


def _predict(model, loader, device):
    import torch

    model.eval()
    probabilities = []
    targets = []
    with torch.no_grad():
        for images, masks in loader:
            logits = model(images.to(device))
            probabilities.append(torch.sigmoid(logits).cpu().numpy()[:, 0])
            targets.append(masks.numpy()[:, 0])
    return np.concatenate(probabilities, axis=0), np.concatenate(targets, axis=0)


def _model_card(record: dict) -> str:
    return (
        f'# Model Card — Wameed Phase 7 {record["model"]["architecture"]}\n\n'
        "**Status:** research baseline; results are generated only by an executed local run.\n\n"
        "## Intended use\n\n"
        "Binary pixel-level localization of visible defect regions in MSPS "
        "monocrystalline EL cell crops. The output is a defect-region mask, not a "
        "fine-grained defect type, electrical connectivity diagnosis, or power estimate.\n\n"
        "## Data and annotation\n\n"
        "- Dataset: MSPS, 1,500 EL crops; official split 1,000 train / 500 test.\n"
        "- DOI: 10.5281/zenodo.21549573. Declared license: CC BY 4.0.\n"
        "- Targets: expert binary masks; nearest-neighbor resizing.\n"
        "- Validation: mask-presence-stratified subset from official train only.\n"
        "- No group-disjoint claim: module/capture-sequence IDs are not published.\n"
        "- Raw data, manifests and weights stay outside Git.\n\n"
        "## Protocol\n\n"
        f"- Architecture: {record['model']['architecture']} trained from random initialization.\n"
        "- Loss: BCE-with-logits plus soft Dice.\n"
        "- Checkpoint selection: validation macro-image Dice at threshold 0.5.\n"
        "- Operating threshold: selected on validation only after checkpoint freeze.\n"
        "- Official test: evaluated once after model and threshold freeze.\n\n"
        "## Held-out test metrics\n\n"
        + json.dumps(record["test"], indent=2, sort_keys=True)
        + "\n\n## Limitations\n\n"
        "- Single binary foreground class; this is not multi-class defect segmentation.\n"
        "- Mask boundaries are not electrical isolation boundaries or measured "
        "inactive-area ground truth.\n"
        "- No camera/module generalization, power-loss, or safety conclusion is established.\n"
    )


def run_phase7_msps_experiment(
    *,
    train_images: str | Path,
    train_masks: str | Path,
    test_images: str | Path,
    test_masks: str | Path,
    output_dir: str | Path = "model_artifacts/phase7/msps",
    seed: int = 42,
    validation_fraction: float = 0.15,
    image_size: int = 320,
    batch_size: int = 4,
    epochs: int = 20,
    learning_rate: float = 0.001,
    device: str = "auto",
    expected_train_count: int | None = 1000,
    expected_test_count: int | None = 500,
    architecture: str = "unet",
) -> dict:
    """Train on official MSPS train data and evaluate official test once."""
    if batch_size < 1 or epochs < 1 or learning_rate <= 0:
        raise ValueError("batch_size, epochs and learning_rate must be positive")
    if architecture not in {"unet", "segformer"}:
        raise ValueError("architecture must be either unet or segformer")
    import torch

    _seed_everything(seed)
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError("CUDA was requested but is not available")
    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))

    started = time.perf_counter()
    train_pool = MSPSMaskDataset(train_images, train_masks, image_size=image_size)
    test_set = MSPSMaskDataset(test_images, test_masks, image_size=image_size)
    if expected_train_count is not None and len(train_pool) != expected_train_count:
        raise ValueError(
            f"expected {expected_train_count} official training pairs, found {len(train_pool)}"
        )
    if expected_test_count is not None and len(test_set) != expected_test_count:
        raise ValueError(
            f"expected {expected_test_count} official test pairs, found {len(test_set)}"
        )
    train_ids = {pair.sample_id.casefold() for pair in train_pool.pairs}
    test_ids = {pair.sample_id.casefold() for pair in test_set.pairs}
    if train_ids & test_ids:
        raise ValueError(f"train/test sample IDs overlap: {sorted(train_ids & test_ids)[:8]}")
    train_hashes = {pair.image_sha256 for pair in train_pool.pairs}
    test_hashes = {pair.image_sha256 for pair in test_set.pairs}
    if train_hashes & test_hashes:
        raise ValueError("exact duplicate image content appears across official train/test")
    if not any(pair.has_defect for pair in train_pool.pairs):
        raise ValueError("official training pool contains no foreground annotations")
    if not any(pair.has_defect for pair in test_set.pairs):
        raise ValueError("official test pool contains no foreground annotations")

    train_indices, validation_indices = _split_training_pool(
        train_pool, seed=seed, validation_fraction=validation_fraction
    )
    pin_memory = device.startswith("cuda")
    train_loader = _loader(
        train_pool, train_indices, batch_size=batch_size, shuffle=True, pin_memory=pin_memory
    )
    validation_loader = _loader(
        train_pool, validation_indices, batch_size=batch_size, shuffle=False, pin_memory=pin_memory
    )
    test_loader = _loader(
        test_set, list(range(len(test_set))), batch_size=batch_size, shuffle=False,
        pin_memory=pin_memory,
    )

    model = (UNet(in_channels=1, out_channels=1) if architecture == "unet" else SegFormerTiny()).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="max", factor=0.5, patience=3
    )

    root = Path(output_dir).expanduser().resolve()
    run_id = datetime.now(timezone.utc).strftime("run_%Y%m%dT%H%M%S_%fZ")
    run_dir = root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)

    split_payload = {
        "schema_version": "wameed.msps-segmentation-split.v1",
        "dataset_id": "msps",
        "seed": seed,
        "validation_fraction": validation_fraction,
        "group_disjoint": False,
        "group_disjoint_reason": (
            "The public MSPS description does not provide source-module or capture-sequence IDs."
        ),
        "official_train_pool": train_pool.manifest_records,
        "train_sample_ids": [train_pool.pairs[index].sample_id for index in train_indices],
        "validation_sample_ids": [
            train_pool.pairs[index].sample_id for index in validation_indices
        ],
        "official_test": test_set.manifest_records,
        "split_policy": (
            "Retain official 1000/500 split; create mask-presence-stratified validation "
            "from official train only."
        ),
    }
    split_bytes = json.dumps(split_payload, indent=2, sort_keys=True).encode("utf-8")
    split_payload["manifest_sha256"] = hashlib.sha256(split_bytes).hexdigest()
    _write_json(run_dir / "split_manifest.json", split_payload)

    best_dice = -1.0
    best_epoch = 0
    best_state = None
    best_checkpoint_path = run_dir / "best_model.pth"
    history = []
    for epoch in range(1, epochs + 1):
        model.train()
        training_losses = []
        for images, masks in train_loader:
            images = images.to(device)
            masks = masks.to(device)
            logits = model(images)
            loss = binary_segmentation_loss(logits, masks)
            if not torch.isfinite(loss):
                raise RuntimeError(f"non-finite segmentation loss at epoch {epoch}")
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimizer.step()
            training_losses.append(float(loss.detach().cpu()))

        val_probabilities, val_targets = _predict(model, validation_loader, device)
        val_metrics = binary_segmentation_metrics(
            val_probabilities, val_targets, threshold=0.5
        )
        val_dice = float(val_metrics["macro_image_dice"])
        scheduler.step(val_dice)
        history.append({
            "epoch": epoch,
            "mean_training_loss": float(np.mean(training_losses)),
            "validation_macro_image_dice_at_0_5": val_dice,
            "validation_global_dice_at_0_5": float(val_metrics["dice"]),
            "validation_macro_image_iou_at_0_5": float(val_metrics["macro_image_iou"]),
            "learning_rate": float(optimizer.param_groups[0]["lr"]),
        })
        if val_dice > best_dice:
            best_dice = val_dice
            best_epoch = epoch
            best_state = {
                key: value.detach().cpu().clone()
                for key, value in model.state_dict().items()
            }
            temporary_checkpoint = best_checkpoint_path.with_suffix(".pth.tmp")
            torch.save({
                "state_dict": best_state,
                "architecture": "WameedUNet" if architecture == "unet" else "WameedSegFormerTiny",
                "seed": seed,
                "epoch": epoch,
                "validation_macro_image_dice_at_0_5": best_dice,
                "split_manifest_sha256": split_payload["manifest_sha256"],
            }, temporary_checkpoint)
            os.replace(temporary_checkpoint, best_checkpoint_path)

    if best_state is None:
        raise RuntimeError("Phase 7 training did not produce a validation checkpoint")
    model.load_state_dict(best_state)

    val_probabilities, val_targets = _predict(model, validation_loader, device)
    threshold_record = select_validation_threshold(val_probabilities, val_targets)
    selected_threshold = float(threshold_record["selected_threshold"])
    validation_metrics = binary_segmentation_metrics(
        val_probabilities, val_targets, threshold=selected_threshold
    )

    # Held-out test is evaluated only after checkpoint and threshold are frozen.
    test_probabilities, test_targets = _predict(model, test_loader, device)
    test_metrics = binary_segmentation_metrics(
        test_probabilities, test_targets, threshold=selected_threshold
    )
    prediction_root = run_dir / "test_predictions"
    prediction_root.mkdir(parents=True, exist_ok=True)
    prediction_records = []
    for pair, probabilities in zip(test_set.pairs, test_probabilities):
        binary = (probabilities >= selected_threshold).astype(np.uint8) * 255
        binary_image = Image.fromarray(binary, mode="L").resize(
            (pair.width, pair.height), Image.Resampling.NEAREST
        )
        filename = f"{pair.sample_id}.png"
        binary_image.save(prediction_root / filename)
        prediction_records.append({
            "sample_id": pair.sample_id,
            "prediction_mask": f"test_predictions/{filename}",
            "predicted_foreground_pixels_at_model_resolution": int(np.count_nonzero(binary)),
        })

    _write_json(run_dir / "test_predictions.json", {"predictions": prediction_records})
    _write_json(run_dir / "training_history.json", {"history": history})
    _write_json(run_dir / "threshold_selection.json", threshold_record)
    _write_json(run_dir / "validation_metrics.json", validation_metrics)
    _write_json(run_dir / "test_metrics.json", test_metrics)

    record = {
        "experiment_version": f"phase7.{architecture}.1.0",
        "code_commit": _code_commit(),
        "dataset": {
            "dataset_id": "msps",
            "doi": "10.5281/zenodo.21549573",
            "declared_license": "CC BY 4.0",
            "official_train_images": len(train_pool),
            "official_test_images": len(test_set),
            "train_images_after_validation_split": len(train_indices),
            "validation_images": len(validation_indices),
            "training_positive_images": sum(pair.has_defect for pair in train_pool.pairs),
            "test_positive_images": sum(pair.has_defect for pair in test_set.pairs),
            "image_size": image_size,
            "group_disjoint": False,
            "split_manifest_sha256": split_payload["manifest_sha256"],
        },
        "model": {
            "architecture": "Wameed U-Net" if architecture == "unet" else "Wameed SegFormerTiny (MiT-style)",
            "parameter_count": int(sum(parameter.numel() for parameter in model.parameters())),
            "initialization": "random; no pretrained weights",
            "input_channels": 1,
            "output_channels": 1,
            "output_semantics": "binary defect_region mask",
            "loss": "BCEWithLogits + soft Dice",
        },
        "training": {
            "seed": seed,
            "epochs_requested": epochs,
            "epochs_completed": len(history),
            "best_epoch": best_epoch,
            "batch_size": batch_size,
            "learning_rate": learning_rate,
            "optimizer": "AdamW",
            "device": device,
        },
        "selection": {
            "checkpoint_metric": "validation macro-image Dice at threshold 0.5",
            "threshold_metric": "validation macro-image Dice",
            "threshold": selected_threshold,
            "test_used_for_selection": False,
        },
        "validation": validation_metrics,
        "test": test_metrics,
        "artifacts": {
            "checkpoint": "best_model.pth",
            "split_manifest": "split_manifest.json",
            "threshold_selection": "threshold_selection.json",
            "test_predictions": "test_predictions.json",
            "prediction_masks_directory": "test_predictions/",
            "model_card": "MODEL_CARD.md",
        },
        "environment": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "numpy": np.__version__,
            "platform": platform.platform(),
        },
        "wall_clock_seconds": time.perf_counter() - started,
        "artifact_directory": str(run_dir),
    }
    _write_json(run_dir / "experiment_record.json", record)
    (run_dir / "MODEL_CARD.md").write_text(_model_card(record), encoding="utf-8")
    return record


def run_phase7_model_comparison(
    *,
    train_images: str | Path,
    train_masks: str | Path,
    test_images: str | Path,
    test_masks: str | Path,
    output_dir: str | Path,
    seed: int = 42,
    image_size: int = 320,
    batch_size: int = 4,
    epochs: int = 20,
    learning_rate: float = 0.001,
    device: str = "auto",
) -> dict:
    """Run U-Net and SegFormerTiny under identical frozen data-split rules."""
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    shared = {
        "train_images": train_images,
        "train_masks": train_masks,
        "test_images": test_images,
        "test_masks": test_masks,
        "seed": seed,
        "image_size": image_size,
        "batch_size": batch_size,
        "epochs": epochs,
        "learning_rate": learning_rate,
        "device": device,
        "expected_train_count": 1000,
        "expected_test_count": 500,
    }
    unet = run_phase7_msps_experiment(
        **shared, output_dir=root / "unet", architecture="unet"
    )
    segformer = run_phase7_msps_experiment(
        **shared, output_dir=root / "segformer", architecture="segformer"
    )
    unet_hash = unet["dataset"]["split_manifest_sha256"]
    segformer_hash = segformer["dataset"]["split_manifest_sha256"]
    if unet_hash != segformer_hash:
        raise RuntimeError("U-Net and SegFormer runs did not use identical split manifests")

    comparison = {
        "schema_version": "wameed.phase7-model-comparison.v1",
        "status": "COMPLETED" if (
            unet["selection"]["test_used_for_selection"] is False
            and segformer["selection"]["test_used_for_selection"] is False
        ) else "INVALID_SELECTION_PROTOCOL",
        "dataset_split_manifest_sha256": unet_hash,
        "shared_protocol": {
            "seed": seed,
            "image_size": image_size,
            "batch_size": batch_size,
            "epochs_requested": epochs,
            "validation_policy": "mask-presence-stratified split from official train only",
            "checkpoint_selection": "validation macro-image Dice at threshold 0.5",
            "operating_threshold": "selected independently on validation for each model",
            "official_test_used_for_selection": False,
            "group_disjoint": False,
            "group_disjoint_reason": (
                "The public MSPS data description does not expose specimen or acquisition-group IDs."
            ),
        },
        "models": {
            "unet": {
                "architecture": unet["model"]["architecture"],
                "parameter_count": unet["model"]["parameter_count"],
                "validation": unet["validation"],
                "test": unet["test"],
                "wall_clock_seconds": unet["wall_clock_seconds"],
                "artifact_directory": unet["artifact_directory"],
            },
            "segformer": {
                "architecture": segformer["model"]["architecture"],
                "parameter_count": segformer["model"]["parameter_count"],
                "validation": segformer["validation"],
                "test": segformer["test"],
                "wall_clock_seconds": segformer["wall_clock_seconds"],
                "artifact_directory": segformer["artifact_directory"],
            },
        },
        "test_metric_deltas_segformer_minus_unet": {
            key: float(segformer["test"][key] - unet["test"][key])
            for key in ("dice", "iou", "macro_image_dice", "macro_image_iou")
        },
        "interpretation_limit": (
            "The comparison is valid for the supplied MSPS split and training configuration. "
            "It is not an unseen-module or external-camera generalization result."
        ),
    }
    _write_json(root / "comparison.json", comparison)
    return {
        "comparison": comparison,
        "comparison_file": str(root / "comparison.json"),
        "unet": unet,
        "segformer": segformer,
    }
