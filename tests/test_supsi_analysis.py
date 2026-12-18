from __future__ import annotations

import csv

import pytest
from PIL import Image

from wameed.data.supsi_analysis import build_supsi_poc_report


def _make_supsi_root(root):
    (root / "data").mkdir(parents=True)
    for folder in ("EL", "BW", "HDR"):
        (root / "images" / folder).mkdir(parents=True)
    columns = [
        "images_set_code", "images_set_name", "EL_file_name", "PV_cell_name",
        "EL_file_Width [px]", "EL_file_Height [px]", "V_EL [V]", "P_alo_light",
        "Power_output_loss [%] [V*I]", "Degradation_level",
    ]
    with (root / "data" / "ELPV_DATA_SMALL.CSV").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, delimiter=";")
        writer.writeheader()
        for index in range(84):
            name = f"sample_{index:03d}_EL_image.png"
            cell = "0.1" if index < 38 else "0.2"
            writer.writerow({
                "images_set_code": f"code-{index:03d}",
                "images_set_name": f"set_{index:03d}",
                "EL_file_name": name,
                "PV_cell_name": cell,
                "EL_file_Width [px]": "4",
                "EL_file_Height [px]": "4",
                "V_EL [V]": "7.1",
                "P_alo_light": str(10 + index),
                "Power_output_loss [%] [V*I]": str(index % 101),
                "Degradation_level": "minor" if index < 20 else "moderate",
            })
            for folder, suffix in (("EL", "_EL_"), ("BW", "_BN_"), ("HDR", "_HDR_")):
                image_name = name if folder == "EL" else name.replace("_EL_", suffix)
                Image.new("L", (4, 4), color=120).save(root / "images" / folder / image_name)


def test_supsi_poc_is_descriptive_and_preserves_two_specimen_limit(tmp_path):
    _make_supsi_root(tmp_path)
    report = build_supsi_poc_report(tmp_path)
    assert report["measurement_sets"] == 84
    assert report["physical_specimens"] == 2
    assert report["sets_per_cell"] == {"0.1": 38, "0.2": 46}
    assert report["model_fit_performed"] is False
    assert report["generalization_claim_allowed"] is False
    assert report["power_output_loss_pct_protocol_stats"]["min"] == 0.0
    assert report["power_output_loss_pct_protocol_stats"]["max"] == 83.0


def test_supsi_poc_rejects_missing_physical_specimen_group(tmp_path):
    _make_supsi_root(tmp_path)
    csv_path = tmp_path / "data" / "ELPV_DATA_SMALL.CSV"
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8"), delimiter=";"))
    for row in rows:
        row["PV_cell_name"] = "0.1"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="two documented physical cells"):
        build_supsi_poc_report(tmp_path)
