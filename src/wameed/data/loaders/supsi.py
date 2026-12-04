"""SUPSI PV_EL_HDR_BW_Test_DB adapter (Polenghi et al., Mendeley Data v1).

Source: https://data.mendeley.com/datasets/pxyzzkbs4b/1 (DOI 10.17632/pxyzzkbs4b.1)
License: CC BY 4.0. Local copy: data/raw/supsi/PV_EL_HDR_BW_Test_DB (obtained
via the official Mendeley 'download all' zip; SHA-256 of the archive recorded
in the dataset card and manifest).

Native annotation semantics (verified from the dataset's own README/naming
files and CSVs, 2026-12-04):
- 84 experimental 3-image sets (EL / BW / HDR); ``_rt_cr`` suffix = rectified
  and cropped for pixel-pixel correspondence between EL and BW.
- Measurements: V_EL/A_EL (excitation during EL), V/A/P_alo_light under a
  halogen test lamp, Power_output_loss [%] (V*I based, protocol-specific).
- Progressive induced damage on TWO physical cells (0.1, 0.2) — the 84 sets
  are sequential conditions, NOT independent samples (relationship rule L5).

Honesty rules enforced here (master §15, FR-013):
- ``Power_output_loss`` is loaded verbatim as a protocol-specific measured
  value and always annotated with the measurement-protocol caveat.
- The adapter never derives watts from images; it only carries the dataset's
  own measured values with provenance.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from .base import DatasetAdapter, DatasetError, Sample

_CSV_PATH = Path("data") / "ELPV_DATA_SMALL.CSV"
_IMAGES_DIR = Path("images")

_REQUIRED_COLUMNS = (
    "images_set_code",
    "images_set_name",
    "EL_file_name",
    "PV_cell_name",
    "EL_file_Width [px]",
    "EL_file_Height [px]",
    "V_EL [V]",
    "P_alo_light",
    "Power_output_loss [%] [V*I]",
    "Degradation_level",
)

_FLOAT_COLUMNS = ("V_EL [V]", "A_EL A]", "V_alo_light [V]", "A_alo_light A]", "P_alo_light",
                  "Power_output_loss [%] [V*I]")
_INT_COLUMNS = ("New_Damage_Xmin", "New_Damage_Ymin", "New_Damage_Xmax", "New_Damage_Ymax")
_BOOL_COLUMNS = ("progressive_damage", "superposed_incremental_EL_damage")


def _parse_num(raw: str) -> float | None:
    raw = (raw or "").strip()
    if raw == "" or raw.upper() == "NAN":
        return None
    return float(raw.replace(",", "."))


def _parse_int(raw: str) -> int | None:
    value = _parse_num(raw)
    return None if value is None else int(round(value))


def _parse_bool(raw: str) -> int | None:
    raw = (raw or "").strip()
    if raw in ("0", "1"):
        return int(raw)
    return None


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class SUPSIDatasetAdapter(DatasetAdapter):
    """Loads the 84 measurement sets with native labels and provenance."""

    dataset_id = "supsi_pv_el_hdr_bw"

    def __init__(self, root: Path | str):
        super().__init__(root)
        self.csv_path = self.root / _CSV_PATH
        self.images_dir = self.root / _IMAGES_DIR
        if not self.csv_path.exists():
            raise DatasetError(f"ELPV_DATA_SMALL.CSV not found under {self.root}")
        if not self.images_dir.exists():
            raise DatasetError(f"images/ directory not found under {self.root}")

    # ------------------------------------------------------------------ load
    def load(self) -> list[Sample]:
        with self.csv_path.open(newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh, delimiter=";")
            if reader.fieldnames is None:
                raise DatasetError("SUPSI measurement CSV is empty")
            missing = [c for c in _REQUIRED_COLUMNS if c not in reader.fieldnames]
            if missing:
                raise DatasetError(f"SUPSI CSV missing required columns: {missing}")

            samples: list[Sample] = []
            seen_codes: set[str] = set()
            for row_idx, row in enumerate(reader):
                set_code = (row.get("images_set_code") or "").strip()
                set_name = (row.get("images_set_name") or "").strip()
                el_name = (row.get("EL_file_name") or "").strip()
                cell_id = (row.get("PV_cell_name") or "").strip()
                if not (set_code and set_name and el_name and cell_id):
                    raise DatasetError(f"SUPSI CSV row {row_idx}: missing key identifiers")
                if set_code in seen_codes:
                    raise DatasetError(f"SUPSI CSV row {row_idx}: duplicate set code {set_code!r}")
                seen_codes.add(set_code)

                el_path = self.images_dir / "EL" / el_name
                if not el_path.exists():
                    raise DatasetError(f"SUPSI CSV row {row_idx}: EL image missing: {el_name}")

                # sibling channels follow the documented naming convention
                bw_name = el_name.replace("_EL_", "_BN_")
                hdr_name = el_name.replace("_EL_", "_HDR_")
                bw_path = self.images_dir / "BW" / bw_name
                hdr_path = self.images_dir / "HDR" / hdr_name

                native_labels: dict = {
                    "protocol_note": "V*I output power under the dataset's halogen-lamp protocol; NOT MPP unless proven otherwise",
                }
                for col in _FLOAT_COLUMNS:
                    native_labels[col] = _parse_num(row.get(col, ""))
                for col in _INT_COLUMNS:
                    native_labels[col] = _parse_int(row.get(col, ""))
                for col in _BOOL_COLUMNS:
                    native_labels[col] = _parse_bool(row.get(col, ""))
                native_labels["Degradation_level"] = (row.get("Degradation_level") or "").strip()
                native_labels["incremental_damage_kind"] = (row.get("incremental_damage_kind") or "").strip()
                native_labels["damage_bbox_csv"] = (row.get("New_Damage_position_bounding_box") or "").strip()

                samples.append(
                    Sample(
                        sample_id=f"supsi_{set_name.replace('.', '_')}",
                        source=self.dataset_id,
                        image_path=str(el_path),
                        native_labels=native_labels,
                        metadata={
                            "images_set_code": set_code,
                            "images_set_name": set_name,
                            "cell_id": cell_id,
                            "el_relative_path": f"images/EL/{el_name}",
                            "bw_image_path": str(bw_path) if bw_path.exists() else None,
                            "hdr_image_path": str(hdr_path) if hdr_path.exists() else None,
                            "stated_width_px": _parse_int(row.get("EL_file_Width [px]", "")),
                            "stated_height_px": _parse_int(row.get("EL_file_Height [px]", "")),
                        },
                    )
                )
        return samples

    # --------------------------------------------------------------- manifest
    def build_manifest(self) -> dict:
        samples = self.load()
        cell_counts: dict[str, int] = {}
        degradation: dict[str, int] = {}
        power_losses: list[float] = []
        p_output: list[float] = []
        v_el: set[float] = set()
        missing_bw = missing_hdr = 0
        for s in samples:
            cell_counts[s.metadata["cell_id"]] = cell_counts.get(s.metadata["cell_id"], 0) + 1
            level = s.native_labels["Degradation_level"] or "<blank>"
            degradation[level] = degradation.get(level, 0) + 1
            if s.native_labels["Power_output_loss [%] [V*I]"] is not None:
                power_losses.append(s.native_labels["Power_output_loss [%] [V*I]"])
            if s.native_labels["P_alo_light"] is not None:
                p_output.append(s.native_labels["P_alo_light"])
            if s.native_labels["V_EL [V]"] is not None:
                v_el.add(s.native_labels["V_EL [V]"])
            if s.metadata["bw_image_path"] is None:
                missing_bw += 1
            if s.metadata["hdr_image_path"] is None:
                missing_hdr += 1

        def _stats(values: list[float]) -> dict:
            if not values:
                return {}
            return {
                "min": min(values),
                "max": max(values),
                "mean": round(sum(values) / len(values), 3),
            }

        return {
            "dataset_id": self.dataset_id,
            "root": str(self.root),
            "measurement_csv": "data/ELPV_DATA_SMALL.CSV",
            "measurement_csv_sha256": _sha256(self.csv_path),
            "n_sets": len(samples),
            "sets_per_cell": dict(sorted(cell_counts.items())),
            "degradation_level_distribution": dict(sorted(degradation.items())),
            "power_output_loss_pct_protocol_stats": _stats(power_losses),
            "p_alo_light_mw_stats": _stats(p_output),
            "distinct_V_EL_values": sorted(v_el),
            "missing_sibling_images": {"bw": missing_bw, "hdr": missing_hdr},
            "physical_specimen_warning": (
                "84 sequential damage states on TWO physical cells (0.1, 0.2) - "
                "never treat as independent samples (relationship rule L5)."
            ),
            "power_label_semantics": (
                "P_alo_light and Power_output_loss [%] [V*I] are measured under the "
                "dataset's own halogen-lamp protocol; valid only within that protocol. "
                "Wameed treats them as calibration-transfer targets (Phase 10), never "
                "as a general power-loss benchmark."
            ),
        }
