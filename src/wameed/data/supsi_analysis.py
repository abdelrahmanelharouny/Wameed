"""Strict descriptive analysis for the two-specimen SUPSI proof-of-concept."""
from __future__ import annotations

import math
from pathlib import Path

from .loaders.supsi import SUPSIDatasetAdapter


def build_supsi_poc_report(dataset_root: str | Path) -> dict:
    """Summarize the dataset's native protocol-specific measurements.

    This is descriptive data validation only. It deliberately does not train
    or cross-validate a predictive power model because the 84 rows represent
    sequential damage states on only two physical cells.
    """
    manifest = SUPSIDatasetAdapter(dataset_root).build_manifest()
    sets_per_cell = manifest["sets_per_cell"]
    power_stats = manifest["power_output_loss_pct_protocol_stats"]
    light_stats = manifest["p_alo_light_mw_stats"]
    if manifest["n_sets"] != 84:
        raise ValueError(f"expected 84 SUPSI measurement sets, found {manifest['n_sets']}")
    if len(sets_per_cell) != 2:
        raise ValueError(
            "SUPSI proof-of-concept expects the two documented physical cells; "
            f"found {len(sets_per_cell)}: {sorted(sets_per_cell)}"
        )
    if manifest["missing_sibling_images"] != {"bw": 0, "hdr": 0}:
        raise ValueError(
            "SUPSI EL/BW/HDR triplets are incomplete: "
            f"{manifest['missing_sibling_images']}"
        )
    if not power_stats or not light_stats:
        raise ValueError("SUPSI measured power columns contain no usable numeric values")
    for label, stats in (("power-output-loss", power_stats), ("P_alo_light", light_stats)):
        for key in ("min", "max", "mean"):
            value = stats.get(key)
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"SUPSI {label} statistic {key} is missing or non-finite")

    return {
        "schema_version": "wameed.supsi-power-poc.v1",
        "status": "DESCRIPTIVE_PROTOCOL_SPECIFIC_POC",
        "dataset_id": manifest["dataset_id"],
        "measurement_csv": manifest["measurement_csv"],
        "measurement_csv_sha256": manifest["measurement_csv_sha256"],
        "measurement_sets": manifest["n_sets"],
        "physical_specimens": len(sets_per_cell),
        "sets_per_cell": sets_per_cell,
        "degradation_level_distribution": manifest["degradation_level_distribution"],
        "power_output_loss_pct_protocol_stats": power_stats,
        "p_alo_light_mw_stats": light_stats,
        "distinct_v_el_values": manifest["distinct_V_EL_values"],
        "missing_sibling_images": manifest["missing_sibling_images"],
        "measurement_protocol": (
            "P_alo_light and Power_output_loss [%] [V*I] are native measured values "
            "under the dataset's halogen-lamp protocol; not automatically MPP or "
            "general electrical power loss."
        ),
        "analysis_scope": (
            "descriptive within-dataset protocol-specific characterization only"
        ),
        "model_fit_performed": False,
        "cross_validation_performed": False,
        "independent_specimen_validation": False,
        "generalization_claim_allowed": False,
        "physical_specimen_warning": manifest["physical_specimen_warning"],
        "interpretation_limit": (
            "84 sequential damage states come from only two physical cells and are "
            "not 84 independent specimens. Do not train/evaluate a generalizable "
            "visual-to-power model or split individual states randomly."
        ),
    }
