# Data Directory Policy

All research datasets live **outside Git version control** (enforced by `.gitignore`).

Reasons:
1. Most dataset licenses (e.g., ELPV images: CC BY-NC-SA 4.0) do not permit redistribution.
2. Dataset sizes (hundreds of MB to GB) do not belong in git.

## Layout

| Path | Purpose | In git? |
| --- | --- | --- |
| `data/raw/` | Immutable copies obtained from official sources. Never modified after download. | No |
| `data/interim/` | Intermediate artifacts (extraction caches, temporary conversions). | No |
| `data/processed/` | Derived, validated samples (still not redistributable unless license allows). | No |
| `data/annotations/` | Working annotation files (native + derived). | No |
| `data/manifests/` | **Yes** — dataset manifests, split manifests, audit summaries (metadata only: counts, hashes of manifest/schema files, aggregate statistics — no image content). | Yes |

## Rules

1. Only aggregate metadata (counts, class distributions, file hashes of label files) may be committed under `data/manifests/`. Never commit images, masks, or bulk hash listings of dataset images. Per-image split assignment lists (e.g., the full ELPV `split_manifest.json`) stay local by the same rule; the committed `split_summary.json` pins its SHA-256 so the artifact is verifiable by re-running `scripts/data_audit/make_elpv_splits.py`.
2. Never modify anything under `data/raw/` after download; re-derive instead.
3. Record the provenance of every raw copy in `docs/datasets/dataset_registry.yaml`.
4. Before deleting any raw copy, confirm the official source is still accessible or a backup exists.
