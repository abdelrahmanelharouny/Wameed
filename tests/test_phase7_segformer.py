from __future__ import annotations

import pytest


def test_segformer_tiny_forward_preserves_grayscale_mask_shape():
    torch = pytest.importorskip("torch")
    from wameed.segmentation.segformer import SegFormerTiny

    model = SegFormerTiny()
    sample = torch.rand(2, 1, 64, 64)
    result = model(sample)
    assert result.shape == (2, 1, 64, 64)
    assert torch.isfinite(result).all()


def test_segformer_tiny_rejects_non_grayscale_input():
    torch = pytest.importorskip("torch")
    from wameed.segmentation.segformer import SegFormerTiny

    model = SegFormerTiny()
    with pytest.raises(ValueError, match="grayscale input"):
        model(torch.rand(1, 3, 64, 64))


def test_phase7_comparison_runs_both_models_with_identical_split(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    import wameed.segmentation.training as training

    calls = []

    def fake_experiment(**kwargs):
        architecture = kwargs["architecture"]
        calls.append(kwargs)
        metrics = {
            "dice": 0.8 if architecture == "unet" else 0.82,
            "iou": 0.7 if architecture == "unet" else 0.72,
            "macro_image_dice": 0.79 if architecture == "unet" else 0.81,
            "macro_image_iou": 0.69 if architecture == "unet" else 0.71,
        }
        return {
            "dataset": {"split_manifest_sha256": "same-split-hash"},
            "selection": {"test_used_for_selection": False},
            "model": {
                "architecture": architecture,
                "parameter_count": 123 if architecture == "unet" else 456,
            },
            "validation": metrics,
            "test": metrics,
            "wall_clock_seconds": 1.0,
            "artifact_directory": str(tmp_path / architecture),
        }

    monkeypatch.setattr(training, "run_phase7_msps_experiment", fake_experiment)
    result = training.run_phase7_model_comparison(
        train_images=tmp_path / "train-images",
        train_masks=tmp_path / "train-masks",
        test_images=tmp_path / "test-images",
        test_masks=tmp_path / "test-masks",
        output_dir=tmp_path / "comparison",
        epochs=1,
    )
    assert [call["architecture"] for call in calls] == ["unet", "segformer"]
    assert result["comparison"]["dataset_split_manifest_sha256"] == "same-split-hash"
    assert result["comparison"]["test_metric_deltas_segformer_minus_unet"]["dice"] == pytest.approx(0.02)
    assert result["comparison"]["shared_protocol"]["official_test_used_for_selection"] is False
    assert (tmp_path / "comparison" / "comparison.json").is_file()
