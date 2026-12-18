"""Small SegFormer-style MiT encoder with an all-MLP multi-scale decoder."""
from __future__ import annotations

import torch
from torch import nn
from torch.nn import functional as F


def _groups(channels: int) -> int:
    value = min(8, channels)
    while channels % value:
        value -= 1
    return value


class OverlapPatchEmbedding(nn.Module):
    def __init__(self, in_channels: int, out_channels: int, kernel: int, stride: int):
        super().__init__()
        self.projection = nn.Conv2d(
            in_channels, out_channels, kernel_size=kernel, stride=stride,
            padding=kernel // 2, bias=False,
        )
        self.norm = nn.LayerNorm(out_channels)

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        feature = self.projection(image)
        return self.norm(feature.flatten(2).transpose(1, 2)).transpose(1, 2).reshape(
            feature.shape[0], feature.shape[1], feature.shape[2], feature.shape[3]
        )


class EfficientSelfAttention(nn.Module):
    def __init__(self, dim: int, heads: int, reduction: int):
        super().__init__()
        if dim % heads:
            raise ValueError("attention dimension must be divisible by head count")
        self.dim = dim
        self.heads = heads
        self.head_dim = dim // heads
        self.scale = self.head_dim ** -0.5
        self.query = nn.Linear(dim, dim)
        self.key_value = nn.Linear(dim, dim * 2)
        self.reduction = reduction
        if reduction > 1:
            self.spatial_reduction = nn.Conv2d(
                dim, dim, kernel_size=reduction, stride=reduction, bias=False
            )
            self.reduction_norm = nn.LayerNorm(dim)
        self.output = nn.Linear(dim, dim)

    def forward(self, tokens: torch.Tensor, height: int, width: int) -> torch.Tensor:
        batch, count, channels = tokens.shape
        query = self.query(tokens).reshape(
            batch, count, self.heads, self.head_dim
        ).permute(0, 2, 1, 3)
        if self.reduction > 1:
            feature = tokens.transpose(1, 2).reshape(batch, channels, height, width)
            reduced = self.spatial_reduction(feature)
            key_value_tokens = self.reduction_norm(
                reduced.flatten(2).transpose(1, 2)
            )
        else:
            key_value_tokens = tokens
        key_value = self.key_value(key_value_tokens).reshape(
            batch, -1, 2, self.heads, self.head_dim
        ).permute(2, 0, 3, 1, 4)
        key, value = key_value[0], key_value[1]
        attention = torch.matmul(query, key.transpose(-2, -1)) * self.scale
        attended = torch.matmul(attention.softmax(dim=-1), value)
        attended = attended.transpose(1, 2).reshape(batch, count, channels)
        return self.output(attended)


class MixFeedForward(nn.Module):
    def __init__(self, dim: int, expansion: int = 4):
        super().__init__()
        hidden = dim * expansion
        self.expand = nn.Linear(dim, hidden)
        self.depthwise = nn.Conv2d(
            hidden, hidden, kernel_size=3, padding=1, groups=hidden
        )
        self.activation = nn.GELU()
        self.project = nn.Linear(hidden, dim)

    def forward(self, tokens: torch.Tensor, height: int, width: int) -> torch.Tensor:
        batch, count, _ = tokens.shape
        value = self.expand(tokens).transpose(1, 2).reshape(
            batch, -1, height, width
        )
        value = self.activation(self.depthwise(value))
        value = value.flatten(2).transpose(1, 2)
        return self.project(value)


class MiTBlock(nn.Module):
    def __init__(self, dim: int, heads: int, reduction: int, dropout: float = 0.0):
        super().__init__()
        self.norm_attention = nn.LayerNorm(dim)
        self.attention = EfficientSelfAttention(dim, heads, reduction)
        self.norm_ffn = nn.LayerNorm(dim)
        self.feed_forward = MixFeedForward(dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, feature: torch.Tensor) -> torch.Tensor:
        batch, channels, height, width = feature.shape
        tokens = feature.flatten(2).transpose(1, 2)
        tokens = tokens + self.dropout(
            self.attention(self.norm_attention(tokens), height, width)
        )
        tokens = tokens + self.dropout(
            self.feed_forward(self.norm_ffn(tokens), height, width)
        )
        return tokens.transpose(1, 2).reshape(batch, channels, height, width)


class MiTStage(nn.Module):
    def __init__(
        self, in_channels: int, dim: int, heads: int, reduction: int,
        depth: int, kernel: int, stride: int,
    ):
        super().__init__()
        self.embedding = OverlapPatchEmbedding(in_channels, dim, kernel, stride)
        self.blocks = nn.Sequential(*[
            MiTBlock(dim, heads, reduction) for _ in range(depth)
        ])

    def forward(self, value: torch.Tensor) -> torch.Tensor:
        return self.blocks(self.embedding(value))


class SegFormerTiny(nn.Module):
    """Train-from-scratch SegFormer-style model for one-channel EL segmentation.

    It follows the key MiT/SegFormer structure (overlapping patch embeddings,
    reduced K/V attention, Mix-FFN, and multi-scale MLP feature fusion) but is a
    compact project-specific variant, not an official pretrained MiT-B0 model.
    """

    def __init__(
        self,
        *,
        in_channels: int = 1,
        out_channels: int = 1,
        dims: tuple[int, int, int, int] = (32, 64, 160, 256),
        decoder_dim: int = 64,
    ) -> None:
        super().__init__()
        if in_channels < 1 or out_channels < 1 or decoder_dim < 8:
            raise ValueError("channel counts must be positive and decoder_dim >= 8")
        if len(dims) != 4 or any(value < 8 for value in dims):
            raise ValueError("SegFormerTiny requires four feature dimensions >= 8")
        heads = (1, 2, 5, 8)
        if any(dim % head for dim, head in zip(dims, heads)):
            raise ValueError("feature dimensions must be divisible by their attention heads")
        self.stages = nn.ModuleList([
            MiTStage(in_channels, dims[0], heads[0], 8, 1, 7, 4),
            MiTStage(dims[0], dims[1], heads[1], 4, 1, 3, 2),
            MiTStage(dims[1], dims[2], heads[2], 2, 1, 3, 2),
            MiTStage(dims[2], dims[3], heads[3], 1, 1, 3, 2),
        ])
        self.projections = nn.ModuleList([
            nn.Sequential(
                nn.Conv2d(dim, decoder_dim, kernel_size=1, bias=False),
                nn.GroupNorm(_groups(decoder_dim), decoder_dim),
                nn.GELU(),
            )
            for dim in dims
        ])
        self.decoder = nn.Sequential(
            nn.Conv2d(decoder_dim * 4, decoder_dim, kernel_size=1, bias=False),
            nn.GroupNorm(_groups(decoder_dim), decoder_dim),
            nn.GELU(),
            nn.Dropout2d(0.1),
            nn.Conv2d(decoder_dim, out_channels, kernel_size=1),
        )

    def forward(self, image: torch.Tensor) -> torch.Tensor:
        if image.ndim != 4 or image.shape[1] != 1:
            raise ValueError("SegFormerTiny expects (batch, 1, height, width) grayscale input")
        original_size = image.shape[-2:]
        features = []
        value = image
        for stage in self.stages:
            value = stage(value)
            features.append(value)
        target_size = features[0].shape[-2:]
        projected = []
        for projection, feature in zip(self.projections, features):
            mapped = projection(feature)
            projected.append(
                F.interpolate(
                    mapped, size=target_size, mode="bilinear", align_corners=False
                ) if mapped.shape[-2:] != target_size else mapped
            )
        logits = self.decoder(torch.cat(projected, dim=1))
        return F.interpolate(
            logits, size=original_size, mode="bilinear", align_corners=False
        )
