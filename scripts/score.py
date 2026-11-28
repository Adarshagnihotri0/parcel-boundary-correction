"""Score predictions.geojson with BhuMe's own scorer, against the public example truths.

    python scripts/score.py                 # scores ./predictions.geojson
    python scripts/score.py path/to/preds.geojson

The starter kit expects a village folder with standard file names; this links the bundled
sample data into one, then prints BhuMe's scorecard for the solver and for the kit's naive
baseline (a single global shift fitted to the same truths, so its score is in-sample).
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "docs" / "research" / "reference" / "bhume-starter-kit"
DATA = ROOT / "assets" / "sample-data" / "data"
sys.path.insert(0, str(KIT))

from bhume.baseline import global_median_shift  # noqa: E402
from bhume.io import load  # noqa: E402
from bhume.score import score  # noqa: E402

LINKS = {
    "input.geojson": "BhuMe Boundary Input.geojson",
    "imagery.tif": "BhuMe Boundary Imagery.tif",
    "boundaries.tif": "BhuMe Boundary Take-Home.tif",
    "example_truths.geojson": "BhuMe Boundary Truths.geojson",
}


def main() -> None:
    predictions = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "predictions.geojson"
    with tempfile.TemporaryDirectory() as tmp:
        village_dir = Path(tmp) / "vadnerbhairav"
        village_dir.mkdir()
        for name, source in LINKS.items():
            (village_dir / name).symlink_to(DATA / source)
        village = load(village_dir)
        print("Solver")
        print(score(predictions, village))
        print("\nKit baseline: one global shift fitted to these same truths (in-sample)")
        print(score(global_median_shift(village), village))


if __name__ == "__main__":
    main()
