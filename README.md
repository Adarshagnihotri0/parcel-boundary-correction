# Fixing misplaced land-record boundaries with satellite edges

**BhuMe take-home, Vadnerbhairav village (Nashik, Maharashtra): 2,457 plots.** The official plot outlines in Maharashtra's land records sit metres away from the real fields, an artifact of how old paper maps were georeferenced. For every plot this solver either returns a corrected boundary with a confidence that means something, or **flags** it and explains why it won't move it.

| | Official records | This solver | Kit baseline (one global shift) |
|---|---|---|---|
| Median IoU with hand-aligned truth | 0.612 | **0.749** | 0.713 |
| Plots improved | — | **5 of 5 corrected** | 6 of 6 |
| Confidence calibration (Spearman / AUC) | — | **0.70 / 1.00** | none (flat confidence) |
| Fitted to the scored truths? | — | **No.** Positions come from imagery only | Yes, its shift is computed from them |

Scored with BhuMe's own scorer (`python scripts/score.py`) on the 6 public example truths, which is too few to be a grade. The baseline is fitted to those same 6 plots, so its numbers are in-sample; this solver never uses them to place a plot. Village-wide: **1,725 plots corrected, 732 flagged, in 13 seconds.**

---

## The problem, and why it's not just "shift everything"

The error is mostly a coherent offset, but not entirely. A single village-wide shift helps most plots and silently damages the ones that drift differently or whose drawn shape is simply wrong. The grade rewards three things that pull against each other: accuracy, confidence that tracks accuracy, and **restraint** (not moving plots that were already right). So the real question per plot is not "where does it go?" but "*should I move it at all, and how sure am I?*"

## My approach: the judgment calls

<p align="center"><img src="docs/images/approach.svg" alt="Per plot: measure the shift from imagery only (densify every 2 m, nearest edge within 80 m, median, re-check at 8 m), name the failure mode (good, ambiguous, no_match, no_signal), combine evidence into confidence (edge fit 0.35, neighbour agreement 0.25, edge evidence 0.20, area plausibility 0.20), then correct it if confidence is at least 0.25 and the shift at least 1.5 m, otherwise flag it. L1 and L2 anchors feed neighbour agreement; flagged plots are re-assessed until nothing changes." width="100%"></p>

**1. Two hypotheses per plot.** Before moving anything, I ask which of two things is wrong:

- **H1, misplaced:** the shape is right but sits in the wrong place. A translation fixes it.
- **H2, mis-drawn:** the shape itself is wrong (merged or split parcels, bad digitisation). Moving it only moves the error.

Only H1 plots are corrected. Everything else in the pipeline exists to estimate how H1-like a plot is.

**2. Position comes only from the imagery; everything else only affects confidence.** The shift for each plot is measured from satellite-detected field edges. Neighbours, area records and anchors never move a plot; they only raise or lower how much I trust the move. Letting neighbours vote on position would let one bad estimate spread across a region, and would make confidence partly a measure of itself.

**3. Read the records the way the contract defines them.** A plot's drawn outline encloses its cultivable area **plus** its *pot-kharaba* (recorded uncultivable land), so the plausibility check compares:

```
area_ratio = map_area / (recorded_area + pot_kharaba × 10,000)
```

A ratio near 1 supports H1. It is a continuous signal, not a filter: outside 0.70–1.35 it scores zero, because the drawn shape probably doesn't describe the recorded parcel (H2), and that usually pulls the plot below the confidence floor so it is flagged instead of moved. Comparing against cultivable area alone would wrongly mark many correct plots as mis-drawn.

**4. Measure the shift robustly, then check it.** For each plot:

1. Densify the boundary to a point every 2 m. Cadastral polygons have 4–8 vertices, too few to vote reliably; densifying gives 50–200.
2. Find the nearest edge pixel for each point within 80 m (KD-tree over the edge raster).
3. Take the **median** displacement, so vegetation, buildings and a neighbour's edge get outvoted.
4. Apply the shift, then **re-check at 8 m**: does the moved boundary actually sit on edges? The wide search finds a candidate; the tight check confirms it isn't just matching some edge somewhere in the region.

**5. Name the ways it fails.** Each measurement is classified, and each class means something different:

| Mode | Meaning | Effect |
|---|---|---|
| `good` | consistent snaps to nearby edges | full confidence |
| `ambiguous` | snaps scattered; competing edges | confidence ×0.6 |
| `no_match` | edges exist, but none fit this boundary (H2 evidence) | confidence ×0.3 |
| `no_signal` | no edges visible (canopy, buildings) | can't be placed |

**6. Confidence is combined evidence, and flagging is an answer.** Confidence is a weighted combination of four signals: tight edge fit (0.35), agreement with neighbouring corrections (0.25), how much edge evidence exists here (0.20) and area plausibility (0.20). A plot is flagged if its confidence is below 0.25, or if the measured shift is under 1.5 m. At that size the move is within edge-raster noise, and leaving an already-correct plot alone is what restraint rewards.

**7. Grow trust carefully across the village.** Neighbour agreement needs neighbours with known shifts, and only 6 truths exist. So:

- **L1 anchors** are the 6 truths (trust 1.0).
- **L2 anchors** are plots with strong edge fit *and* tightly plausible area (0.85–1.15), at trust 0.8. To stop one locally wrong estimate from reinforcing itself through dense neighbours, at most one L2 anchor is kept per ~100 m grid cell.
- Agreement blends a **600 m radius** (the regional drift field) with the **shared-boundary graph** (parcels that physically touch should move together).
- Flagged plots are re-assessed with the larger anchor network, repeating until nothing changes.

## What happened on the whole village

- **1,359 plots corrected in the first pass**, plus **366 more** once the anchor network grew from 6 to ~490. A second re-assessment changed nothing, so the process converged.
- **732 flagged**, and the reasons are inspectable in each plot's `method_note`: 569 measured shifts under 1.5 m (likely already in place), 158 failed the area check (likely mis-drawn), and 5 have no recorded area at all.
- Of the corrected plots, 1,436 had clean edge fits and 289 were `ambiguous` (and carry reduced confidence). Confidence quartiles are 0.47 / 0.61 / 0.70: spread out, not flat.

## What the data taught me

- **North–south drift is consistent; east–west isn't.** On every public truth the true plot lies 6–19 m north of the official one, while east–west offsets range from −15 m to +3 m. That's why the solver measures each plot instead of applying one correction.
- **FFT cross-correlation failed; edge snapping worked.** Cross-correlation assumes one dominant translation in the patch. With fields of mixed orientation and local variation, that assumption breaks. Snapping boundary points to binary edges was stable.

## Limitations

- **Large offsets are under-corrected, especially north–south.** On the public truths the solver recovers part of the east–west error but only 0.5–5 m of a 6–19 m northward offset. Each plot is moved in one snap step, and for a plot 15 m off, the nearest edge to many boundary points belongs to a neighbouring field, pulling the median toward zero. IoU still improved on every corrected plot, but this is the biggest accuracy gap.
- **Translation only.** Rotation and local stretch are not modelled; those plots score lower or get flagged.
- **The RGB imagery isn't used directly**, only the provided edge raster. Where the edge raster is thin, plots are flagged rather than placed from the image.
- **Weights and thresholds are hand-set**, not learned; with 6 truths there was nothing honest to learn them from.
- **Public calibration is optimistic.** The 6 truths are also L1 anchors, so their own neighbour-agreement signal sees the true shift. The hidden set doesn't have that advantage.

## What I'd do next

1. **Iterate the snap** (move, re-search with a shrinking radius, repeat) so large offsets are followed through rather than stopped at the first nearest edge.
2. **Use the regional drift as a prior** for where to search, especially north–south where it is consistent, while still taking the final position from the imagery.
3. **Score competing shift hypotheses** around the estimate and reward a clear winner. That turns "ambiguous" into a measured margin.
4. **Learn the confidence weights** once there are enough labelled plots to calibrate against.

## Run it

```bash
python3 -m pip install -r requirements.txt
python3 src/solve.py          # reads assets/sample-data/data/, writes predictions.geojson (~13 s)
python3 scripts/score.py      # BhuMe's scorer on the public truths, plus the kit baseline
```

`BHUME_DATA_DIR` and `BHUME_OUTPUT` override the input folder and output path. Re-running reproduces the committed `predictions.geojson`: every plot gets the same status and the scorecard is identical. Coordinates can differ in the last floating-point digit (well under a millimetre).

## Tests

```bash
python3 -m pip install pytest ruff
ruff check .
pytest -q                     # unit tests for the signals, then the full solver scored with BhuMe's scorer
```

The end-to-end test runs the solver on the bundled village and fails if the scorecard moves (median IoU 0.749, Spearman 0.70), so a change that quietly makes the corrections worse can't pass. CI runs both on every push.

## Repository

```
src/solve.py                     the solver (single file, ~870 lines)
tests/                           unit tests and the end-to-end scorecard regression
scripts/score.py                 reproduces the scorecard above with BhuMe's scorer
predictions.geojson              submitted predictions, every plot with a status and a method note
assets/sample-data/data/         the Vadnerbhairav bundle: plots, imagery, edge raster, 6 truths
docs/architecture/               system architecture and the re-assessment design
docs/research/transcripts/       AI session transcript (required by the brief)
docs/research/reference/         BhuMe's starter kit: data loading, scorer, baseline
```

## How AI was used

The brief asked candidates to use AI and to submit transcripts; it assesses how the work is directed, not who typed each line. The full GitHub Copilot session is in `docs/research/transcripts/`. The plumbing (raster windows, CRS transforms, KD-trees) was delegated. The decisions above were mine: the H1/H2 framing, keeping position imagery-only, reading pot-kharaba into the area check, the failure modes, the restraint rules and anchor de-duplication.

---

Plot data, imagery and the starter kit belong to BhuMe and are included only so the solution can be reproduced.
