"""Small, reproducible U-Net baseline for grayscale EL mask segmentation."""
from __future__ import annotations

import torch
from torch import nn
from torch.nn import functional as F


def _group_count(channels: int) -> int:
    groups = min(8, channels)
    while channels % groups:
        groups -= 1
    return groups


class ConvBlock(nn.Module):
    """Two convolutions with batch-size-independent GroupNorm."""

    def __init__(self, in_channels: int, out_channels: int) -> None:
        super().__init__()
        self.layers = nn.Sequential(
            nn.Conv2d(in_channels, out_channels, 3, padding=1, bias=False),
            nn.GroupNorm(_group_count(out_channels), out_channels),
            nn.GELU(),
            nn.Conv2d(out_channels, out_channels, 3, padding=1, bias=False),
            nn.GroupNorm(_group_count(out_channels), out_channels),
            nn.GELU(),
        )

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        return self.layers(value)


class UNet(nn.Module):
    """One-channel input and one-channel foreground-logit output U-Net."""

    def __init__(
        self,
        in_channels: int = 1,
        out_channels: int = 1,
        features: tuple[int, ...] = (32, 64, 128, 256),
    ) -> None:
        super().__init__()
        if in_channels < 1 or out_channels < 1 or not features:
            raise ValueError("channel counts and feature levels must be positive")
        if any(channel < 4 for channel in features):
            raise ValueError("each U-Net feature level must contain at least four channels")

        self.encoders = nn.ModuleList()
        previous = in_channels
        for channel in features:
            self.encoders.append(ConvBlock(previous, channel))
            previous = channel
        self.pool = nn.MaxPool2d(kernel_size=2, stride=2)
        self.bottleneck = ConvBlock(features[-1], features[-1] * 2)

        self.up_projections = nn.ModuleList()
        self.decoders = nn.ModuleList()
        decoder_channels = features[-1] * 2
        for channel in reversed(features):
            self.up_projections.append(nn.Conv2d(decoder_channels, channel, kernel_size=1))
            self.decoders.append(ConvBlock(channel * 2, channel))
            decoder_channels = channel
        self.output = nn.Conv2d(features[0], out_channels, kernel_size=1)

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        if value.ndim != 4:
            raise ValueError("U-Net input must have shape (batch, channels, height, width)")
        skips = []
        current = value
        for encoder in self.encoders:
            current = encoder(current)
            skips.append(current)
            current = self.pool(current)

        current = self.bottleneck(current)
        for projection, decoder, skip in zip(
            self.up_projections, self.decoders, reversed(skips)
        ):
            current = F.interpolate(
                current, size=skip.shape[-2:], mode="bilinear", align_corners=False
            )
            current = projection(current)
            current = decoder(torch.cat((skip, current), dim=1))
        return self.output(current)


def binary_segmentation_loss(
    logits: torch.Tensor,
    targets: torch.Tensor,
    *,
    dice_smoothing: float = 1.0,
) -> torch.Tensor:
    """BCE-with-logits plus per-image soft Dice loss."""
    if logits.shape != targets.shape:
        raise ValueError("logit and target shapes must match")
    if logits.ndim != 4 or logits.shape[1] != 1:
        raise ValueError("binary segmentation expects tensors shaped (N, 1, H, W)")
    if dice_smoothing <= 0:
        raise ValueError("dice_smoothing must be positive")
    targets = targets.to(dtype=logits.dtype)
    if not torch.isfinite(logits).all() or not torch.isfinite(targets).all():
        raise ValueError("segmentation logits and targets must be finite")
    if torch.any((targets < 0) | (targets > 1)):
        raise ValueError("segmentation targets must be in [0, 1]")

    bce = F.binary_cross_entropy_with_logits(logits, targets)
    probabilities = torch.sigmoid(logits)
    dimensions = (1, 2, 3)
    intersection = (probabilities * targets).sum(dim=dimensions)
    denominator = probabilities.sum(dim=dimensions) + targets.sum(dim=dimensions)
    dice = (2.0 * intersection + dice_smoothing) / (denominator + dice_smoothing)
    return bce + (1.0 - dice).mean()
