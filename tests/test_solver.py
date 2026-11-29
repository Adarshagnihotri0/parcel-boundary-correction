"""Tests for the solver: unit tests for its signals, and an end-to-end regression on the bundled data.

The end-to-end test runs the full solver (about 15 s) and scores the output with BhuMe's own
scorer, so a change that quietly makes the corrections worse fails here.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from shapely.geometry import Polygon, box

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "docs" / "research" / "reference" / "bhume-starter-kit"))

import solve  # noqa: E402


class TestAreaRatio:
    def test_plausible_extent_scores_full(self):
        assert solve.compute_area_ratio_score(10_000, 9_500, 0.0) == 1.0

    def test_pot_kharaba_counts_towards_the_recorded_extent(self):
        # 10,000 m² on the map; 8,000 m² recorded plus 0.2 ha uncultivable land = 10,000 m².
        assert solve.compute_area_ratio_score(10_000, 8_000, 0.2) == 1.0
        assert solve.compute_area_ratio_score(10_000, 8_000, 0.0) < 1.0

    def test_suspicious_band_is_graded_and_continuous(self):
        low = solve.compute_area_ratio_score(7_500, 10_000, 0.0)
        assert 0.3 < low < 1.0
        assert solve.compute_area_ratio_score(7_000, 10_000, 0.0) == pytest.approx(0.3)
        assert solve.compute_area_ratio_score(13_500, 10_000, 0.0) == pytest.approx(0.3)

    @pytest.mark.parametrize(("map_area", "recorded"), [(5_000, 10_000), (20_000, 10_000), (0, 10_000), (10_000, 0)])
    def test_implausible_or_missing_data_is_h2_evidence(self, map_area, recorded):
        assert solve.compute_area_ratio_score(map_area, recorded, 0.0) == 0.0


def test_densify_spaces_points_along_the_boundary():
    points = solve._densify_geom(box(0, 0, 100, 50), spacing_m=2.0)
    assert len(points) == 150  # 300 m perimeter / 2 m
    assert all(Polygon([(0, 0), (100, 0), (100, 50), (0, 50)]).exterior.distance(_pt(p)) < 1e-9 for p in points)


def test_distance_and_shift_are_consistent():
    lat = 20.0
    shifted = solve._apply_shift_lonlat(box(74.0, lat, 74.001, lat + 0.001), 30.0, 40.0, lat)
    before = box(74.0, lat, 74.001, lat + 0.001).centroid
    assert solve._dist_m(before.x, before.y, shifted.centroid.x, shifted.centroid.y) == pytest.approx(50.0, rel=1e-3)


def _pt(xy):
    from shapely.geometry import Point

    return Point(*xy)


@pytest.mark.slow
def test_end_to_end_beats_the_official_boundaries(tmp_path):
    output = tmp_path / "predictions.geojson"
    subprocess.run(
        [sys.executable, str(ROOT / "src" / "solve.py")],
        check=True,
        env={**os.environ, "BHUME_OUTPUT": str(output)},
        capture_output=True,
    )
    features = json.loads(output.read_text())["features"]
    assert len(features) == 2457
    assert {f["properties"]["status"] for f in features} <= {"corrected", "flagged"}

    sys.argv = ["score.py", str(output)]
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        import runpy

        runpy.run_path(str(ROOT / "scripts" / "score.py"), run_name="__main__")
    solver_card = buffer.getvalue().split("Kit baseline")[0]
    assert "median IoU pred=0.749" in solver_card
    assert "Spearman(conf,IoU)=0.700" in solver_card
