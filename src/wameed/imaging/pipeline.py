"""Configurable imaging pipeline (master §12 stages 0–2 + Phase 5 feature prep).

Modes (master §12.3 last rule, enforced):
- ``cell_level``  — for pre-corrected dataset cells (ELPV, SUPSI): Stage 0
  validation + quality gate (+ optional enhancement + features). Rectification
  is NEVER applied here.
- ``full_module`` — for full-module images: validation + quality + optional
  enhancement + boundary detection + homography rectification + grid
  detection + cell extraction + busbar/finger detection + per-cell features.

Image-state architecture (Phase 4.1, Workstream 1.1, decision D-014):

    Original Image -> Canonical Image -> Quality Assessment -> Enhancement
    -> Geometry / Features / Analysis

- ``ImageState`` holds the explicit working-image state: the ORIGINAL array is
  immutable (never mutated); ``canonical_gray`` is the pre-enhancement
  canonical grayscale; ``current_gray`` is the working image that downstream
  stages RECEIVE. The quality stage ALWAYS assesses ``canonical_gray`` — an
  enhancement operation can never hide an acquisition-quality problem.
- Enhancement ops run in their configured order, each receiving the previous
  op's output; the final output BECOMES ``current_gray`` and therefore feeds
  rectify / grid / structures / features. Every op records input and output
  characteristics, exact parameters and duration — the processing history is
  reproducible from the report.
- Feature extraction uses ONE shared configuration contract
  (``features.resolve_feature_params``) in both cell-level and full-module
  modes; the parameters actually used are recorded next to every result.

Every stage is recorded into a ``ProcessingReport``. Failures are classified
(:mod:`wameed.imaging.errors`, D-018) and handled per the recorded stage
policy: critical input failures terminate; rectification failures terminate
every coordinate-bearing downstream stage; enhancement/grid/feature failures
degrade the report to an explicitly-marked PARTIAL result with the affected
outputs listed in ``partial_results`` — no output can silently mislead.
Thresholds come from config; the pipeline pins the config snapshot +
threshold_source into the report (NFR-007).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from . import errors as err
from .coordinates import CoordinateTransform
from .enhance import apply_op, array_characteristics, crack_preservation, validate_ops
from .errors import PipelineFailure
from .features import (
    FeatureConfigError,
    extract_features,
    resolve_feature_params,
    validate_feature_compatibility,
)
from .geometry import (
    GeometryError,
    detect_module_boundary,
    rectify,
    serialize_rectification,
)
from .grid import detect_cell_grid, extract_cells
from .io import (
    ImageValidationError,
    ValidatedImage,
    convert_to_grayscale,
    load_image,
)
from .quality import assess_quality
from .report import ProcessingReport, timed_stage
from .structures import detect_metallization

VALID_MODES = {"cell_level", "full_module"}
DEFAULT_STAGES = {
    "cell_level": ["validate", "quality", "enhance", "features"],
    "full_module": ["validate", "quality", "enhance", "rectify", "grid",
                    "structures", "cell_features"],
}


@dataclass
class ImageState:
    """Explicit working-image state for one run (Workstream 1.1, D-014).

    - ``original``: the validated native array. IMMUTABLE — no stage ever
      writes into it (source-immutability contract, master §12.2).
    - ``canonical_gray``: post-conversion, PRE-enhancement canonical
      grayscale. Quality assessment reads THIS (never the enhanced image) so
      enhancement cannot hide an acquisition-quality problem.
    - ``current_gray``: the working image downstream stages receive; equals
      ``canonical_gray`` until enhancement replaces it.
    - ``rectified``: perspective-corrected image (full_module mode only).
    - ``transform``: valid rectified->original CoordinateTransform or None.
    """

    original: np.ndarray
    canonical_gray: np.ndarray
    current_gray: np.ndarray
    conversion: dict = field(default_factory=dict)
    rectified: np.ndarray | None = None
    transform: CoordinateTransform | None = None
    enhancement_applied: bool = False
    enhancement_history: list[dict] = field(default_factory=list)

    @property
    def analysis_base(self) -> np.ndarray:
        """Image geometry/structure stages operate on: rectified when available."""
        return self.rectified if self.rectified is not None else self.current_gray


def _crop_interior(patch: np.ndarray, frac: float) -> tuple[np.ndarray, tuple[int, int]]:
    """Crop ``frac`` from each side (removes boundary-edge artifacts).

    Returns the cropped patch AND the exact (dx, dy) offset of the crop's
    top-left within the patch, so detection coordinates can be restored
    (Workstream 2.4 — offsets are recorded, never inferred).
    """
    if frac <= 0:
        return patch, (0, 0)
    h, w = patch.shape[:2]
    dx, dy = int(w * frac), int(h * frac)
    return patch[dy:h - dy, dx:w - dx], (dx, dy)


def load_pipeline_config(path: Path | str) -> dict:
    config_path = Path(path).expanduser().resolve()
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "pipeline" not in raw or "mode" not in raw.get("pipeline", {}):
        raise ValueError("pipeline config must contain pipeline.mode")
    mode = raw["pipeline"]["mode"]
    if mode not in VALID_MODES:
        raise ValueError(f"invalid pipeline.mode '{mode}' (valid: {sorted(VALID_MODES)})")
    raw.setdefault("pipeline", {})
    raw["pipeline"].setdefault("stages", DEFAULT_STAGES[mode])
    raw.setdefault("params", {})
    raw["params"].setdefault("quality", {})

    # Phase 4.3: an accepted camera-specific profile is loaded as an immutable
    # threshold set. Relative paths are resolved beside this pipeline config.
    quality = raw["params"]["quality"]
    if not isinstance(quality, dict):
        raise ValueError("params.quality must be a mapping")
    profile_ref = quality.pop("calibration_profile", None)
    expected_profile_id = quality.pop("camera_profile_id", None)
    if profile_ref:
        from .calibration import CalibrationError, load_calibration_profile
        from .quality import DEFAULT_THRESHOLDS as _DEFAULT_QUALITY_THRESHOLDS

        if not isinstance(profile_ref, str) or not profile_ref.strip():
            raise ValueError("params.quality.calibration_profile must be a non-empty path string")
        if not isinstance(expected_profile_id, str) or not expected_profile_id.strip():
            raise ValueError(
                "params.quality.camera_profile_id is required when using a calibration profile"
            )
        profile_path = Path(profile_ref).expanduser()
        if not profile_path.is_absolute():
            profile_path = config_path.parent / profile_path
        try:
            profile = load_calibration_profile(profile_path)
        except CalibrationError as exc:
            raise ValueError(f"invalid camera calibration profile: {exc}") from exc
        if expected_profile_id and expected_profile_id != profile["camera_profile_id"]:
            raise ValueError(
                "configured camera_profile_id does not match calibration profile "
                f"({expected_profile_id!r} != {profile['camera_profile_id']!r})"
            )
        inline_thresholds = set(quality) & set(_DEFAULT_QUALITY_THRESHOLDS)
        if inline_thresholds:
            raise ValueError(
                "do not mix calibration_profile with inline quality thresholds: "
                + ", ".join(sorted(inline_thresholds))
            )
        quality.update(profile["thresholds"])
        quality["threshold_source"] = profile["threshold_source"]
    elif expected_profile_id:
        raise ValueError("camera_profile_id requires params.quality.calibration_profile")
    return raw


class ImagingPipeline:
    """Run the configured stage chain on one validated image."""

    def __init__(self, config: dict | str | Path):
        if isinstance(config, (str, Path)):
            config = load_pipeline_config(config)
        quality_config = config.get("params", {}).get("quality", {})
        if isinstance(quality_config, dict) and (
            quality_config.get("calibration_profile") or quality_config.get("camera_profile_id")
        ):
            raise ValueError(
                "camera calibration profiles must be loaded from a YAML path via "
                "load_pipeline_config(); raw dict configs cannot bypass profile validation"
            )
        self.config = config
        self.mode = config["pipeline"]["mode"]
        self.stages: list[str] = list(config["pipeline"]["stages"])
        unknown = set(self.stages) - {
            "validate", "quality", "enhance", "rectify", "grid",
            "structures", "features", "cell_features",
        }
        if unknown:
            raise ValueError(f"unknown stages in config: {sorted(unknown)}")
        if len(set(self.stages)) != len(self.stages):
            raise ValueError("pipeline.stages must not contain duplicate stage names")

        # Enforce the dependency order whenever both stages are configured.
        # This prevents reports that look complete even though a dependent
        # stage ran before its prerequisite (for example structures before grid).
        positions = {name: index for index, name in enumerate(self.stages)}
        ordered_pairs = (
            ("validate", "quality"),
            ("quality", "enhance"),
            ("quality", "features"),
            ("enhance", "features"),
            ("enhance", "rectify"),
            ("rectify", "grid"),
            ("grid", "structures"),
            ("grid", "cell_features"),
        )
        for prerequisite, dependent in ordered_pairs:
            if (prerequisite in positions and dependent in positions
                    and positions[prerequisite] >= positions[dependent]):
                raise ValueError(
                    f"pipeline stage order invalid: '{prerequisite}' must precede '{dependent}'"
                )

        if "rectify" in self.stages or "grid" in self.stages:
            if self.mode != "full_module":
                raise ValueError("rectification/grid stages require pipeline.mode=full_module "
                                 "(pre-corrected cell images must never be re-rectified)")

        # Fail-fast configuration validation (Workstream 1.1/1.2): bad ops or
        # feature params surface at construction, never mid-run.
        enhance_params = dict(self.config.get("params", {}).get("enhance", {}))
        self._enhance_ops = validate_ops(enhance_params.get("ops", []))
        if self._enhance_ops and "enhance" not in self.stages:
            raise ValueError(
                "enhancement ops are configured, but pipeline.stages omits 'enhance'; "
                "add the stage after quality so the configured operations are not ignored"
            )
        features_params = dict(self.config.get("params", {}).get("features", {}))
        self._feature_params = resolve_feature_params(features_params)
        grid_params = dict(self.config.get("params", {}).get("grid", {}))
        if "structures" in self.stages:
            structure_params = dict(self.config.get("params", {}).get("structures", {}))
            margin = float(structure_params.get("interior_margin_frac", 0.06))
            if not np.isfinite(margin) or not 0.0 <= margin < 0.5:
                raise ValueError(
                    "structures.interior_margin_frac must be finite and in [0, 0.5)"
                )
        size = grid_params.get("rectified_size", [800, 600])
        if (not isinstance(size, (list, tuple)) or len(size) != 2
                or not all(isinstance(v, int) and v >= 8 for v in size)):
            raise ValueError(f"grid.rectified_size must be two ints >= 8, got {size!r}")

    # ------------------------------------------------------------------ run
    def run(self, image: ValidatedImage) -> ProcessingReport:
        t_start = time.perf_counter()
        report = ProcessingReport(
            image_id=image.provenance.image_id,
            provenance=image.provenance.to_dict(),
            config_snapshot={"pipeline": self.config["pipeline"], "params": self.config.get("params", {})},
            started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        )

        # ---- state initialization: canonical conversion (may classify input) --
        try:
            state = self._init_state(image, report)
        except PipelineFailure as fail:
            report.record_failure(fail)
            report.finalize(round((time.perf_counter() - t_start) * 1000, 3))
            return report

        for stage in self.stages:
            try:
                self._dispatch(stage, report, state)
            except PipelineFailure as fail:
                fail.stage = fail.stage or stage
                report.record_failure(fail)
                if fail.policy in ("terminate", "terminate_dependent"):
                    remaining = self.stages[self.stages.index(stage) + 1:]
                    if remaining:
                        report.partial_results["degraded_notes"].append(
                            "stages not run after termination: " + ", ".join(remaining))
                    break
                # recoverable: continue with the recorded degradation
            except Exception as exc:  # unexpected — record AND re-raise (E999)
                fail = err.wrap_unexpected(exc, stage)
                report.record_failure(fail)
                report.finalize(round((time.perf_counter() - t_start) * 1000, 3))
                fail.processing_report = report  # evidence survives the raise
                raise fail from exc

        report.finalize(round((time.perf_counter() - t_start) * 1000, 3))
        return report

    # ----------------------------------------------------------- state init
    def _init_state(self, image: ValidatedImage, report: ProcessingReport) -> ImageState:
        arr = image.image
        if arr.ndim not in (2, 3) or arr.dtype not in (np.uint8, np.uint16):
            raise PipelineFailure(
                err.E001_INVALID_INPUT,
                f"input must be a uint8/uint16 array with 2 or 3 dims, got "
                f"{arr.dtype} rank {arr.ndim}",
                stage="validate")
        try:
            gray, conv_record = convert_to_grayscale(arr)
        except ImageValidationError as exc:
            raise PipelineFailure(
                err.E002_UNSUPPORTED_INPUT,
                f"canonical grayscale conversion refused: {exc}",
                stage="validate",
                details={"native_dtype": str(arr.dtype), "shape": list(arr.shape)},
            ) from exc
        report.provenance["grayscale_conversion"] = conv_record
        return ImageState(
            original=arr,
            canonical_gray=gray,
            current_gray=gray,
            conversion=conv_record,
        )

    # -------------------------------------------------------------- dispatch
    def _dispatch(self, stage: str, report: ProcessingReport, state: ImageState) -> None:
        quality_params = dict(self.config.get("params", {}).get("quality", {}))
        enhance_params = dict(self.config.get("params", {}).get("enhance", {}))
        grid_params = dict(self.config.get("params", {}).get("grid", {}))
        crack_params = dict(self.config.get("params", {}).get("crack_check", {}))

        if stage == "validate":
            with timed_stage(report, "validate", {}) as rec:
                rec.outputs = {"rules": "strict open, dims>=8, bit_depth>=8, supported suffix",
                               "passed": True}
        elif stage == "quality":
            self._run_quality(report, state, quality_params)
        elif stage == "enhance":
            self._run_enhance(report, state, enhance_params, crack_params)
        elif stage == "rectify":
            self._run_rectify(report, state, grid_params)
        elif stage == "grid":
            self._run_grid(report, state, grid_params)
        elif stage == "structures":
            self._run_structures(report, state)
        elif stage == "features":
            self._run_features(report, state)
        elif stage == "cell_features":
            self._run_cell_features(report, state)

    # ------------------------------------------------------------- stages
    def _run_quality(self, report: ProcessingReport, state: ImageState,
                     quality_params: dict) -> None:
        with timed_stage(report, "quality",
                         {"threshold_source_note": "config or placeholder defaults",
                          "assessed_on": "canonical_grayscale_pre_enhancement"}) as rec:
            q = assess_quality(state.canonical_gray, quality_params,
                               threshold_source=quality_params.get(
                                   "threshold_source", "config_file_or_placeholder"))
            rec.outputs = q.to_dict()
            report.quality = q.to_dict()
            if q.status in ("RETAKE", "UNSUPPORTED_INPUT"):
                raise PipelineFailure(
                    err.E101_QUALITY_GATE,
                    f"quality gate: {q.status} — {'; '.join(q.reasons)}",
                    stage="quality",
                    details={"verdict": q.status, "reasons": q.reasons})

    def _run_enhance(self, report: ProcessingReport, state: ImageState,
                     enhance_params: dict, crack_params: dict) -> None:
        ops = self._enhance_ops
        if not ops:
            with timed_stage(report, "enhance", {"ops": []}) as rec:
                rec.status = "skipped"
                rec.notes = ["no ops configured — source preserved"]
            return
        with timed_stage(report, "enhance",
                         {"ops": [name for name, _ in ops]}) as rec:
            outputs: list[dict] = []
            work = state.canonical_gray
            applied: list[dict] = []
            for name, params in ops:
                op_in = array_characteristics(work)
                try:
                    out, orec = apply_op(name, work, **params)
                except Exception as exc:
                    raise PipelineFailure(
                        err.E201_ENHANCEMENT,
                        f"enhancement op '{name}' failed after "
                        f"{len(applied)} op(s) applied: {type(exc).__name__}: {exc}",
                        stage="enhance",
                        details={"failed_op": name, "applied_before_failure":
                                 [a["op"] for a in applied]}) from exc
                entry = dict(orec)
                entry["input_characteristics"] = op_in
                entry["output_characteristics"] = array_characteristics(out)
                if crack_params.get("synthetic_crack_mask") is not None:
                    entry["crack_preservation"] = crack_preservation(
                        work, out, crack_params["synthetic_crack_mask"])
                outputs.append(entry)
                applied.append({"op": name, "params": dict(params)})
                work = out  # each op receives the previous op's output

            state.current_gray = work
            state.enhancement_applied = True
            state.enhancement_history = applied
            rec.outputs = {
                "ops": outputs,
                "ops_applied": [a["op"] for a in applied],
                "downstream_source": "enhanced_working_image",
                "input_characteristics": array_characteristics(state.canonical_gray),
                "output_characteristics": array_characteristics(work),
                "final_changed_pixels_ratio": round(
                    float((work != state.canonical_gray).mean()), 4),
            }

    def _run_rectify(self, report: ProcessingReport, state: ImageState,
                     grid_params: dict) -> None:
        size = grid_params.get("rectified_size", [800, 600])
        with timed_stage(report, "rectify", {"output_size": size}) as rec:
            boundary = detect_module_boundary(state.analysis_base)
            rec.outputs = {"boundary": {k: (v.tolist() if isinstance(v, np.ndarray) else v)
                                        for k, v in boundary.items()}}
            if not boundary["found"]:
                report.warnings.append(
                    "module boundary not detected — rectification uses image frame (recorded)")
            corners = boundary["corners"]
            try:
                result = rectify(state.analysis_base, corners, (int(size[0]), int(size[1])))
            except GeometryError as exc:
                raise PipelineFailure(
                    err.E301_GEOMETRY,
                    f"rectification failed: {exc}",
                    stage="rectify",
                    details={"boundary_found": bool(boundary["found"]),
                             "fallback_used": bool(boundary.get("fallback_used", False))},
                ) from exc
            rec.outputs["homography_max_error_px"] = result["homography"]["max_reprojection_error_px"]
            rec.outputs["homography_error_basis"] = result["homography"]["error_basis"]
            rec.outputs["numerical_roundtrip_max_error_px"] = \
                result["homography"]["numerical_roundtrip_max_error_px"]
            rec.outputs["fallback_used"] = boundary.get("fallback_used", False)
            state.rectified = result["image"]
            state.transform = CoordinateTransform(
                result["homography"]["matrix"], status="valid",
                from_frame="original_module", to_frame="rectified_module")
            report.rectification = serialize_rectification(result)

    def _run_grid(self, report: ProcessingReport, state: ImageState,
                  grid_params: dict) -> None:
        with timed_stage(report, "grid", {k: grid_params.get(k) for k in
                                          ("expected_rows", "expected_cols", "min_cell_size_px")}) as rec:
            grid = detect_cell_grid(
                state.analysis_base,
                expected_rows=grid_params.get("expected_rows"),
                expected_cols=grid_params.get("expected_cols"),
                min_cell_size_px=int(grid_params.get("min_cell_size_px", 40)),
            )
            cells = extract_cells(state.analysis_base, grid,
                                  transform=state.transform) if grid["found"] else []
            rec.outputs = {k: grid[k] for k in
                           ("found", "accepted", "checks", "rows", "cols",
                            "verification", "reasons", "reason_codes",
                            "uniformity", "col_valley_lines", "row_valley_lines")}
            report.cells = cells
            if not grid["found"]:
                raise PipelineFailure(
                    err.E302_GRID,
                    "cell grid not accepted: " + "; ".join(grid["reasons"]),
                    stage="grid",
                    details={"reason_codes": grid["reason_codes"],
                             "checks": grid["checks"]})
            if grid["verification"]["count_match"] is False:
                report.warnings.append("cell grid count mismatch: " +
                                       "; ".join(grid["reasons"]))

    def _run_structures(self, report: ProcessingReport, state: ImageState) -> None:
        with timed_stage(report, "structures", {}) as rec:
            # per-cell detection when cells were extracted; crop the patch
            # interior so the cell-boundary edge (bright cell vs dark gap)
            # does not dominate the top-hat response. Crop offsets are
            # RECORDED and every component's coordinates are restored through
            # CROP -> CELL -> RECTIFIED -> ORIGINAL (Workstream 2.4).
            params = dict(self.config.get("params", {}).get("structures", {}))
            interior_frac = float(params.get("interior_margin_frac", 0.06))
            base = state.analysis_base
            transform = state.transform
            if report.cells:
                per_cell = []
                for cell in report.cells:
                    x0, y0, x1, y1 = cell["bbox_rectified"]
                    patch = base[y0:y1, x0:x1]
                    patch, (dx, dy) = _crop_interior(patch, interior_frac)
                    res = detect_metallization(
                        patch,
                        min_busbar_width_px=params.get("min_busbar_width_px"),
                        tophat_kernel_px=int(params.get("tophat_kernel_px", 11)),
                        crop_offset=(dx, dy),
                        cell_bbox_rectified=cell["bbox_rectified"],
                        coordinate_transform=transform,
                    )
                    per_cell.append({"cell_id": cell["cell_id"], **res})
                rec.outputs = {"mode": "per_cell", "interior_margin_frac": interior_frac,
                               "coordinate_frames": "crop_cell_rectified_original",
                               "cells": per_cell}
                report.structures = {"mode": "per_cell", "cells": per_cell}
            else:
                working, (dx, dy) = _crop_interior(base, interior_frac)
                res = detect_metallization(
                    working,
                    min_busbar_width_px=params.get("min_busbar_width_px"),
                    tophat_kernel_px=int(params.get("tophat_kernel_px", 11)),
                    crop_offset=(dx, dy),
                    cell_bbox_rectified=None,
                    coordinate_transform=transform,
                )
                rec.outputs = {"mode": "whole_image", "interior_margin_frac": interior_frac,
                               "coordinate_frames": "crop_rectified_original", **res}
                report.structures = {"mode": "whole_image", **res}

    def _run_features(self, report: ProcessingReport, state: ImageState) -> None:
        params = self._feature_params
        # Workstream 1.1: cell-level features run on the WORKING image — the
        # enhanced image when enhancement is enabled — matching the pipeline
        # contract (downstream stages receive the processed image).
        source = state.current_gray
        with timed_stage(report, "features",
                         {**{k: (list(v) if isinstance(v, tuple) else v)
                             for k, v in params.items()},
                          "source": ("enhanced_working_image"
                                     if state.enhancement_applied
                                     else "canonical_grayscale")}) as rec:
            try:
                validate_feature_compatibility(params, source.shape)
                feats = extract_features(source, **params)
            except FeatureConfigError as exc:
                raise PipelineFailure(
                    err.E401_FEATURES,
                    f"feature configuration incompatible with the working image: {exc}",
                    stage="features",
                    details={"configured_params": {k: str(v) for k, v in params.items()},
                             "image_shape": [int(d) for d in source.shape]}) from exc
            vec = feats["vector"]
            rec.outputs = {**feats["record"],
                           "vector_mean": round(float(vec.mean()), 5),
                           "vector_std": round(float(vec.std()), 5),
                           "vector_l2": round(float(np.linalg.norm(vec)), 5)}
            report.features = rec.outputs

    def _run_cell_features(self, report: ProcessingReport, state: ImageState) -> None:
        params = self._feature_params
        base = state.analysis_base
        with timed_stage(report, "cell_features",
                         {"n_cells": len(report.cells),
                          **{k: (list(v) if isinstance(v, tuple) else v)
                             for k, v in params.items()}}) as rec:
            # Workstream 1.2: per-cell features use the SAME resolved config as
            # the cell-level path — no hidden different defaults; the params
            # actually used are recorded in the stage params and per cell.
            summaries = []
            failed_cells = []
            for cell in report.cells:
                x0, y0, x1, y1 = cell["bbox_rectified"]
                patch = base[y0:y1, x0:x1]
                try:
                    validate_feature_compatibility(params, patch.shape)
                    feats = extract_features(patch, **params)
                except FeatureConfigError as exc:
                    failed_cells.append({"cell_id": cell["cell_id"], "error": str(exc)})
                    continue
                summaries.append({
                    "cell_id": cell["cell_id"],
                    "feature_length": feats["record"]["total_length"],
                    "expected_length": feats["record"]["expected_length"],
                    "params_used": {k: (list(v) if isinstance(v, tuple) else v)
                                    for k, v in params.items()},
                    "vector_mean": round(float(feats["vector"].mean()), 5),
                    "vector_std": round(float(feats["vector"].std()), 5),
                })
            rec.outputs = {"cells": summaries, "feature_length":
                           summaries[0]["feature_length"] if summaries else 0,
                           "failed_cells": failed_cells}
            if failed_cells and not summaries:
                raise PipelineFailure(
                    err.E401_FEATURES,
                    "per-cell feature extraction failed for every extracted cell",
                    stage="cell_features",
                    details={"failed_cells": failed_cells},
                    invalidates=["cell_features"])
            if failed_cells:
                note = (
                    f"cell_features skipped {len(failed_cells)} of {len(report.cells)} "
                    "cell(s) with incompatible shape/config; see partially_available_outputs"
                )
                report.status = "partial"
                report.completion_state = f"partial result: {note}"
                report.partial_results["degraded_notes"].append(note)
                report.partial_results.setdefault("partially_available_outputs", {})[
                    "cell_features"
                ] = {
                    "expected_cell_count": len(report.cells),
                    "available_cell_ids": [item["cell_id"] for item in summaries],
                    "failed_cells": failed_cells,
                }
            report.features = {"per_cell": summaries, "params_used":
                               {k: (list(v) if isinstance(v, tuple) else v)
                                for k, v in params.items()}}


def run_file(path: str | Path, config: dict | str | Path, image_id: str | None = None) -> ProcessingReport:
    """Convenience: load + validate + run pipeline (Stage 0 included)."""
    try:
        validated = load_image(path, image_id=image_id)
    except ImageValidationError as exc:
        report = ProcessingReport(image_id=image_id or Path(path).stem)
        report.warnings.append(f"UNSUPPORTED_INPUT: {exc}")
        report.quality = {"status": "UNSUPPORTED_INPUT", "reasons": [str(exc)]}
        report.record_failure(PipelineFailure(err.E002_UNSUPPORTED_INPUT, str(exc),
                                              stage="validate"))
        report.finalize()
        return report
    return ImagingPipeline(config).run(validated)
