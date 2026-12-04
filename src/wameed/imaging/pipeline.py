"""Configurable imaging pipeline (master §12 stages 0–2 + Phase 5 feature prep).

Modes (master §12.3 last rule, enforced):
- ``cell_level``  — for pre-corrected dataset cells (ELPV, SUPSI): Stage 0
  validation + quality gate (+ optional enhancement + features). Rectification
  is NEVER applied here.
- ``full_module`` — for full-module images: validation + quality + optional
  enhancement + boundary detection + homography rectification + grid
  detection + cell extraction + busbar/finger detection + per-cell features.

Every stage is recorded into a ``ProcessingReport``; failures of later stages
degrade the report (warnings) instead of aborting the whole run, so partial
evidence is still traceable. Thresholds come from config; the pipeline pins
the config snapshot + threshold_source into the report (NFR-007).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import yaml

from .enhance import apply_op, crack_preservation
from .features import extract_features
from .geometry import detect_module_boundary, rectify
from .grid import detect_cell_grid, extract_cells
from .io import ImageValidationError, ValidatedImage, load_image, to_grayscale_u8
from .quality import assess_quality
from .report import ProcessingReport, StageRecord, timed_stage
from .structures import detect_metallization

VALID_MODES = {"cell_level", "full_module"}
DEFAULT_STAGES = {
    "cell_level": ["validate", "quality", "enhance", "features"],
    "full_module": ["validate", "quality", "rectify", "grid",
                    "structures", "cell_features"],
}


def _crop_interior(patch: np.ndarray, frac: float) -> np.ndarray:
    """Crop ``frac`` from each side (removes boundary-edge artifacts)."""
    if frac <= 0:
        return patch
    h, w = patch.shape[:2]
    dx, dy = int(w * frac), int(h * frac)
    return patch[dy:h - dy, dx:w - dx]


def load_pipeline_config(path: Path | str) -> dict:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if "pipeline" not in raw or "mode" not in raw.get("pipeline", {}):
        raise ValueError("pipeline config must contain pipeline.mode")
    mode = raw["pipeline"]["mode"]
    if mode not in VALID_MODES:
        raise ValueError(f"invalid pipeline.mode '{mode}' (valid: {sorted(VALID_MODES)})")
    raw.setdefault("pipeline", {})
    raw["pipeline"].setdefault("stages", DEFAULT_STAGES[mode])
    raw.setdefault("params", {})
    raw["params"].setdefault("quality", {})
    return raw


class ImagingPipeline:
    """Run the configured stage chain on one validated image."""

    def __init__(self, config: dict | str | Path):
        if isinstance(config, (str, Path)):
            config = load_pipeline_config(config)
        self.config = config
        self.mode = config["pipeline"]["mode"]
        self.stages: list[str] = list(config["pipeline"]["stages"])
        unknown = set(self.stages) - {
            "validate", "quality", "enhance", "rectify", "grid",
            "structures", "features", "cell_features",
        }
        if unknown:
            raise ValueError(f"unknown stages in config: {sorted(unknown)}")
        if "rectify" in self.stages or "grid" in self.stages:
            if self.mode != "full_module":
                raise ValueError("rectification/grid stages require pipeline.mode=full_module "
                                 "(pre-corrected cell images must never be re-rectified)")

    # ------------------------------------------------------------------ run
    def run(self, image: ValidatedImage) -> ProcessingReport:
        t_start = time.perf_counter()
        report = ProcessingReport(
            image_id=image.provenance.image_id,
            provenance=image.provenance.to_dict(),
            config_snapshot={"pipeline": self.config["pipeline"], "params": self.config.get("params", {})},
            started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )

        gray = to_grayscale_u8(image.image)
        current: np.ndarray = gray  # working copy; original stays in ``image.image``

        quality_params = dict(self.config.get("params", {}).get("quality", {}))
        enhance_params = dict(self.config.get("params", {}).get("enhance", {}))
        grid_params = dict(self.config.get("params", {}).get("grid", {}))
        features_params = dict(self.config.get("params", {}).get("features", {}))
        crack_params = dict(self.config.get("params", {}).get("crack_check", {}))

        for stage in self.stages:
            if stage == "validate":
                with timed_stage(report, "validate", {}) as rec:
                    rec.outputs = {"rules": "strict open, dims>=8, bit_depth>=8, supported suffix",
                                   "passed": True}
            elif stage == "quality":
                with timed_stage(report, "quality", {"threshold_source_note": "config or placeholder defaults"}) as rec:
                    q = assess_quality(gray, quality_params,
                                       threshold_source=quality_params.get(
                                           "threshold_source", "config_file_or_placeholder"))
                    rec.outputs = q.to_dict()
                    report.quality = q.to_dict()
                    if q.status in ("RETAKE", "UNSUPPORTED_INPUT"):
                        report.warnings.append(f"quality gate: {q.status} — {'; '.join(q.reasons)}")
            elif stage == "enhance":
                ops = enhance_params.get("ops", [])
                if not ops:
                    with timed_stage(report, "enhance", {"ops": []}) as rec:
                        rec.status = "skipped"
                        rec.notes = ["no ops configured — source preserved"]
                else:
                    self._run_enhance(report, gray, enhance_params, crack_params)
            elif stage == "rectify":
                current = self._run_rectify(report, gray, grid_params)
            elif stage == "grid":
                self._run_grid(report, current if current is not None else gray, grid_params)
            elif stage == "structures":
                self._run_structures(report, current if current is not None else gray)
            elif stage == "features":
                self._run_features(report, gray, features_params)
            elif stage == "cell_features":
                self._run_cell_features(report, current, features_params)

        report.total_duration_ms = round((time.perf_counter() - t_start) * 1000, 3)
        return report

    # ------------------------------------------------------------- stages
    def _run_enhance(self, report: ProcessingReport, gray: np.ndarray,
                     enhance_params: dict, crack_params: dict) -> None:
        ops = enhance_params.get("ops", [])
        with timed_stage(report, "enhance", {"ops": ops}) as rec:
            outputs: list[dict] = []
            work = gray
            for op in ops:
                name = op["op"] if isinstance(op, dict) else str(op)
                params = op.get("params", {}) if isinstance(op, dict) else {}
                out, orec = apply_op(name, work, **params)
                entry = dict(orec)
                if crack_params.get("synthetic_crack_mask") is not None:
                    entry["crack_preservation"] = crack_preservation(
                        work, out, crack_params["synthetic_crack_mask"])
                outputs.append(entry)
                work = out
            rec.outputs = {"ops": outputs, "final_changed_pixels_ratio":
                           round(float((work != gray).mean()), 4)}

    def _run_rectify(self, report: ProcessingReport, gray: np.ndarray, grid_params: dict) -> np.ndarray:
        size = grid_params.get("rectified_size", [800, 600])
        with timed_stage(report, "rectify", {"output_size": size}) as rec:
            boundary = detect_module_boundary(gray)
            rec.outputs = {"boundary": {k: (v.tolist() if isinstance(v, np.ndarray) else v)
                                        for k, v in boundary.items()}}
            if not boundary["found"]:
                report.warnings.append("module boundary not detected — rectification uses image frame (recorded)")
            corners = boundary["corners"]
            result = rectify(gray, corners, (int(size[0]), int(size[1])))
            rec.outputs["homography_max_error_px"] = result["homography"]["max_reprojection_error_px"]
            rec.outputs["fallback_used"] = boundary.get("fallback_used", False)
            return result["image"]

    def _run_grid(self, report: ProcessingReport, rectified: np.ndarray, grid_params: dict) -> None:
        with timed_stage(report, "grid", {k: grid_params.get(k) for k in
                                          ("expected_rows", "expected_cols", "min_cell_size_px")}) as rec:
            grid = detect_cell_grid(
                rectified,
                expected_rows=grid_params.get("expected_rows"),
                expected_cols=grid_params.get("expected_cols"),
                min_cell_size_px=int(grid_params.get("min_cell_size_px", 40)),
            )
            cells = extract_cells(rectified, grid) if grid["found"] else []
            rec.outputs = {k: grid[k] for k in ("found", "rows", "cols", "verification",
                                                "reasons", "col_valley_lines", "row_valley_lines")}
            report.cells = cells
            if not grid["found"]:
                report.warnings.append("cell grid not found: " + "; ".join(grid["reasons"]))
            elif grid_params.get("expected_rows") and not grid["verification"]["count_match"]:
                report.warnings.append("cell grid count mismatch: " + "; ".join(grid["reasons"]))

    def _run_structures(self, report: ProcessingReport, rectified_or_cell: np.ndarray) -> None:
        with timed_stage(report, "structures", {}) as rec:
            # per-cell detection when cells were extracted; crop the patch
            # interior so the cell-boundary edge (bright cell vs dark gap)
            # does not dominate the top-hat response.
            params = dict(self.config.get("params", {}).get("structures", {}))
            interior_frac = float(params.get("interior_margin_frac", 0.06))
            if report.cells:
                per_cell = []
                for cell in report.cells:
                    x0, y0, x1, y1 = cell["bbox_rectified"]
                    patch = rectified_or_cell[y0:y1, x0:x1]
                    patch = _crop_interior(patch, interior_frac)
                    res = detect_metallization(patch,
                                               min_busbar_width_px=params.get("min_busbar_width_px"),
                                               tophat_kernel_px=int(params.get("tophat_kernel_px", 11)))
                    per_cell.append({"cell_id": cell["cell_id"], **res})
                rec.outputs = {"mode": "per_cell", "interior_margin_frac": interior_frac,
                               "cells": per_cell}
                report.structures = {"mode": "per_cell", "cells": per_cell}
            else:
                working = _crop_interior(rectified_or_cell, interior_frac)
                res = detect_metallization(working,
                                           min_busbar_width_px=params.get("min_busbar_width_px"),
                                           tophat_kernel_px=int(params.get("tophat_kernel_px", 11)))
                rec.outputs = {"mode": "whole_image", "interior_margin_frac": interior_frac, **res}
                report.structures = {"mode": "whole_image", **res}

    def _run_features(self, report: ProcessingReport, gray: np.ndarray,
                      params: dict) -> None:
        with timed_stage(report, "features", {k: params.get(k) for k in
                                              ("hog_orientations", "hog_pixels_per_cell", "lbp_p", "lbp_r")}) as rec:
            feats = extract_features(
                gray,
                hog_orientations=int(params.get("hog_orientations", 9)),
                hog_pixels_per_cell=tuple(params.get("hog_pixels_per_cell", [16, 16])),
                lbp_p=int(params.get("lbp_p", 8)),
                lbp_r=float(params.get("lbp_r", 1.0)),
            )
            vec = feats["vector"]
            rec.outputs = {**feats["record"],
                           "vector_mean": round(float(vec.mean()), 5),
                           "vector_std": round(float(vec.std()), 5),
                           "vector_l2": round(float(np.linalg.norm(vec)), 5)}
            report.features = rec.outputs

    def _run_cell_features(self, report: ProcessingReport, rectified: np.ndarray,
                           params: dict) -> None:
        with timed_stage(report, "cell_features", {"n_cells": len(report.cells)}) as rec:
            summaries = []
            for cell in report.cells:
                x0, y0, x1, y1 = cell["bbox_rectified"]
                patch = rectified[y0:y1, x0:x1]
                feats = extract_features(patch)
                summaries.append({
                    "cell_id": cell["cell_id"],
                    "feature_length": feats["record"]["total_length"],
                    "vector_mean": round(float(feats["vector"].mean()), 5),
                    "vector_std": round(float(feats["vector"].std()), 5),
                })
            rec.outputs = {"cells": summaries, "feature_length":
                           summaries[0]["feature_length"] if summaries else 0}
            report.features = {"per_cell": summaries}


def run_file(path: str | Path, config: dict | str | Path, image_id: str | None = None) -> ProcessingReport:
    """Convenience: load + validate + run pipeline (Stage 0 included)."""
    try:
        validated = load_image(path, image_id=image_id)
    except ImageValidationError as exc:
        report = ProcessingReport(image_id=image_id or Path(path).stem)
        report.warnings.append(f"UNSUPPORTED_INPUT: {exc}")
        report.quality = {"status": "UNSUPPORTED_INPUT", "reasons": [str(exc)]}
        return report
    return ImagingPipeline(config).run(validated)
