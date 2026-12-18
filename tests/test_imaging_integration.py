"""Real-data integration tests for the Phase 4 imaging pipeline.

These run ONLY when the authorized local copies exist (skipped otherwise, so
CI stays green without data — same pattern as test_loaders_supsi.py).
"""
from __future__ import annotations

import glob
from pathlib import Path

import pytest

from wameed.imaging import ImagingPipeline, load_image, run_file

REPO = Path(__file__).resolve().parents[1]
ELPV_DIR = REPO / "data" / "raw" / "elpv" / "images"
SUPSI_DIR = REPO / "data" / "raw" / "supsi" / "PV_EL_HDR_BW_Test_DB" / "images" / "EL"


@pytest.mark.skipif(not ELPV_DIR.exists() or not any(ELPV_DIR.glob("*.png")),
                    reason="authorized ELPV local copy not present")
class TestELPVIntegration:
    def test_pipeline_on_real_cells(self):
        files = sorted(glob.glob(str(ELPV_DIR / "*.png")))[:12]
        assert len(files) == 12
        pipe = ImagingPipeline("configs/imaging/elpv.yaml")
        for f in files:
            rep = pipe.run(load_image(f))
            assert rep.quality["status"] in ("PASS", "WARN", "RETAKE")
            assert rep.features["total_length"] > 0
            assert rep.provenance["width"] == 300 and rep.provenance["height"] == 300
            # source immutability contract: stage list never includes rectify
            assert "rectify" not in [s.name for s in rep.stages]

    def test_quality_gate_flags_blur_synthetic_in_real_corpus(self):
        # take one real cell, blur it heavily -> gate must flag it
        import cv2

        files = sorted(glob.glob(str(ELPV_DIR / "*.png")))
        v = load_image(files[0])
        blurred = cv2.GaussianBlur(v.image, (15, 15), 8)
        from wameed.imaging.io import validate_array

        rep = ImagingPipeline("configs/imaging/elpv.yaml").run(validate_array(blurred, "blurred_real"))
        assert rep.quality["status"] in ("RETAKE", "WARN")

    def test_report_savable(self, tmp_path):
        files = sorted(glob.glob(str(ELPV_DIR / "*.png")))[:1]
        rep = run_file(files[0], "configs/imaging/elpv.yaml")
        path = rep.save(tmp_path / "r.json")
        assert Path(path).exists()


@pytest.mark.skipif(not SUPSI_DIR.exists() or not any(SUPSI_DIR.glob("*.png")),
                    reason="authorized SUPSI local copy not present")
class TestSUPSIIntegration:
    def test_pipeline_on_real_el_images(self):
        files = sorted(glob.glob(str(SUPSI_DIR / "*.png")))[:4]
        assert len(files) == 4
        pipe = ImagingPipeline("configs/imaging/supsi.yaml")
        for f in files:
            rep = pipe.run(load_image(f))
            assert rep.provenance["width"] > 2500  # ~2950-2990 px per audit
            assert rep.provenance["bit_depth"] == 8
            assert rep.features["total_length"] > 0
            # mixed PIL modes (L/RGB/RGBA per audit) must normalize honestly:
            assert rep.provenance["native_mode"] in ("L", "RGB", "RGBA")

    def test_supsi_images_never_rectified(self):
        files = sorted(glob.glob(str(SUPSI_DIR / "*.png")))[:2]
        for f in files:
            rep = run_file(f, "configs/imaging/supsi.yaml")
            assert "rectify" not in [s.name for s in rep.stages]

    def test_features_deterministic_on_real_image(self):
        import numpy as np

        from wameed.imaging.features import extract_features
        from wameed.imaging.io import to_grayscale_u8

        files = sorted(glob.glob(str(SUPSI_DIR / "*.png")))
        v = load_image(files[0])
        f1 = extract_features(to_grayscale_u8(v.image))["vector"]
        f2 = extract_features(to_grayscale_u8(v.image))["vector"]
        assert np.array_equal(f1, f2)
