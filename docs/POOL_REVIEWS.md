# Phase 12 — A second opinion on municipal detections

Open **Catalogue → Piscines par commune → Madirac** or **Dardenac** in the
[local map](http://127.0.0.1:8000/map/). Choose a point, label the center of
each photo, then reveal the second opinion. **Désaccords entre modèles**
isolates tracks for which at least one year's presence decision differs.
The municipal table and counts retain the [original survey](MUNICIPAL_SURVEYS.md).

Labels are stored by survey fingerprint in this browser. Export the annotations
JSON from a photo before clearing site data. Both training and publication are
explicit CLI actions. The GeoJSON download contains optional model scores for
the selected period. Human labels are in the separate annotations download.

## Annotation contract

Each [example file](../examples/pool_reviews/) identifies one immutable survey
by SHA-256. A key such as `2021-2024-4` identifies a geographic anchor in
that survey. Its two labels follow chronological order. The geographic
coordinates, original boxes and scene identifiers come from the corresponding
survey. The photos are [IGN BD ORTHO](https://www.data.gouv.fr/datasets/bd-ortho-r)
under Licence Ouverte 2.0. No imagery is bundled.

| Label | Interpretation at the anchor | Binary target |
|---|---|---|
| visible | Clearly visible basin | Present |
| covered | Recognizable basin under a probable cover | Present |
| partial | Basin partly obscured by trees, shadow or a cover | Present |
| absent | No recognizable basin | Absent |
| unsure or null | Ambiguous or unreviewed | Excluded |

These are visual judgments. A different object elsewhere in the crop does
not count. The class field separates pool and future solar-panel reviews.
A model accepts exactly one target. Only pool surveys exist in this pilot.

## Reproduce the experiment

Use the repository root, the [municipal setup](MUNICIPAL_SURVEYS.md),
the same PostGIS environment and the same boundary snapshot, tiles and
software versions as the reviewed runs (including scikit-learn 1.8.0).
Run the following to prepare the extra municipalities and activate suggestions
for the two held-out surveys.

```bash
python -m orbitrisk.detection.survey 33402 33524 33263 33148
python -m orbitrisk.detection.review \
  --train examples/pool_reviews/33402.json examples/pool_reviews/33524.json \
  --test examples/pool_reviews/33263.json examples/pool_reviews/33148.json \
  --publish
```

If hashes differ, annotate the current survey again. Do not copy track numbers
between versions. To use your own corrections, pass the browser export as a
training file, replacing any earlier export for that same survey. Use
`--survey ID` instead of `--test FILE` to score an unlabeled survey. The ID
is the analysis number shown in the municipal table. Training and scoring
municipalities must be disjoint across all editions and analysis versions.

Each invocation refits the classifier. Without `--publish` it only reports
results. With it, scores and provenance replace the local JSON for each
requested survey in data/processed/reviews. Reopen the municipality to
refresh. Neither the database nor the source detections are overwritten.

## Experiment and limits

The second classifier uses 256 randomized trees on brightness, color
contrasts, saturation range and gradient statistics at five scales around
the center of one 192 × 192 crop. It has no access to the other edition's
pixels or the original score. It predicts binary presence. The score is
uncalibrated. The decision threshold of 0.60 was set before evaluation.

Training used Sainte-Foy-la-Grande and Tarnès, with 86 visible, 16 covered,
6 partial and 15 absent marks. Five ambiguous marks were excluded.
The test set contains 44 candidate locations in two other municipalities,
with 87 usable photo labels and one ambiguous mark. Each municipality has
full coverage for 2021 and 2024. The baseline uses at least one candidate
at or above 0.75 on that side of the original track.

| Town | Method | True positives | Misses | False positives | True negatives |
|---|---|---:|---:|---:|---:|
| Madirac | Baseline | 46 | 5 | 0 | 8 |
| Madirac | Second opinion | 51 | 0 | 0 | 8 |
| Dardenac | Baseline | 21 | 3 | 0 | 4 |
| Dardenac | Second opinion | 22 | 2 | 2 | 2 |

On these locations, recall rose from 67/75 to 73/75 and precision fell
from 67/67 to 73/75. Covered basins went from 5/10 to 8/10, partial basins
from 3/4 to 4/4. The two dates of one location are related observations.
These annotations were made by visual inspection without field verification.
Sites missed in both years are absent from this benchmark. The experiment
cannot measure municipality-wide recall or establish construction dates.
Keep the second opinion advisory and inspect disagreements before counting.
