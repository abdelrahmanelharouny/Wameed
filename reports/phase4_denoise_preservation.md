# Phase 4 Experiment — Denoising vs Thin-Crack Preservation

- Date: 2026-12-04 · images: 24 synthetic cells · seed 7
- Gate: transformations must not distort crack geometry (master Phase 4).
- Metrics: `contrast_ratio` (crack-vs-background contrast after/before), `dark_pixel_retention`.
- Verdict policy: PRESERVING (cr≥0.85 & ret≥0.80) / DEGRADING (cr≥0.50 & ret≥0.50) / ERASING (below).

| Op | contrast_ratio (mean/min) | retention (mean/min) | verdicts | overall |
| --- | --- | --- | --- | --- |
| `normalize_minmax` | 1.498 / 1.498 | 1.000 / 1.000 | P:24 D:0 E:0 | **PRESERVING** |
| `unsharp_mask` | 1.355 / 1.339 | 1.000 / 1.000 | P:24 D:0 E:0 | **PRESERVING** |
| `clahe_strong` | 1.036 / 1.014 | 1.000 / 1.000 | P:24 D:0 E:0 | **PRESERVING** |
| `clahe` | 1.022 / 1.014 | 1.000 / 1.000 | P:24 D:0 E:0 | **PRESERVING** |
| `fast_nlm` | 0.997 / 0.995 | 1.000 / 1.000 | P:24 D:0 E:0 | **PRESERVING** |
| `bilateral` | 0.995 / 0.994 | 1.000 / 1.000 | P:24 D:0 E:0 | **PRESERVING** |
| `clip_percentiles` | 0.416 / 0.353 | 0.138 / 0.000 | P:0 D:0 E:24 | **ERASING** |
| `gaussian_blur` | 0.391 / 0.355 | 0.877 / 0.809 | P:0 D:0 E:24 | **ERASING** |
| `gaussian_blur_k5` | 0.285 / 0.251 | 0.769 / 0.706 | P:0 D:0 E:24 | **ERASING** |
| `median_blur` | 0.019 / 0.001 | 0.098 / 0.038 | P:0 D:0 E:24 | **ERASING** |
| `median_blur_k5` | 0.011 / 0.000 | 0.040 / 0.013 | P:0 D:0 E:24 | **ERASING** |

## Reading
- Gaussian/median blur with larger kernels ERASE 1-px cracks — they must never run before
  crack-sensitive analysis (consistent with master §12.2 "limited denoising that does not erase thin cracks").
- CLAHE and percentile-class contrast ops preserve or amplify crack contrast (normalization, not smoothing).
- Bilateral/NLM preserve crack structure at these settings; NLM is also the slowest (see benchmark).

Synthetic cracks are idealized (1-px, high contrast). Real micro-cracks are weaker; verdicts transfer only as relative ordering, not absolute thresholds.
