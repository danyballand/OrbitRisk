# Phase 11 — Municipal pool surveys

Open the [local map](http://127.0.0.1:8000/map/) and choose **Catalogue →
Piscines par commune**. The selector lists the latest imported administrative
boundary collection. A tick marks a municipality with saved results.
For an unprocessed town, inspect the tile estimate before starting the local
job. Downloads, storage and inference time grow with the size of the town.
Keep the server running. The stop button requests a halt after the current
block. Completed blocks remain reusable.

Choose an analysis and period. The map shows one point per candidate group.
Filter using the four categories. Select a point to inspect aligned 192 × 192
pixel crops from the two editions, then use the arrows to visit other cases.
In the overview, blue indicates shared coverage, orange indicates excluded
ground. GeoJSON contains every group in the selected comparison, regardless of
the category filter. The CSV contains a row per survey and year pair including
the cutoff, areas and counts. Several versions can cover the same municipality.

## Reproduce

Use the [map setup](MAP.md) and libpq environment from the repository root.
Install the optional classifier and initialize the schema even on existing
databases. Skip the boundary import when the Gironde collection is current.

```bash
python -m pip install -e '.[spatial,vision]'
python -m orbitrisk.cadastre init
python -m orbitrisk.catalog.sync --source boundaries --department 33
python -m orbitrisk.detection.survey 33103 33402 33524 --plan
python -m orbitrisk.detection.survey 33103 33402 33524 --years 2021 2024
(cd web && npm ci && npm run build)
```

The Mac launcher enables the single local worker. For a separate local
installation run one Uvicorn process from the checkout.

```bash
ORBITRISK_ENV=local ORBITRISK_LOCAL_SURVEYS=1 uvicorn orbitrisk.api.main:app --host 127.0.0.1 --port 8000
```

The browser runs the default two editions with a cutoff of 0.75. The CLI
accepts multiple codes, a custom `--threshold` and two or more distinct
`--years` with IGN coverage. It computes all year pairs on the same common
area. Only 2021 and 2024 have been tested with real photos here. An edition
denotes an imagery release. Acquisition dates and seasons may vary.

## Calculation and storage

- Keep one fixed [administrative boundary](SPATIAL_STATISTICS.md) per run.
  Plan intersecting cores of at most 6 × 6 WMTS tiles in EPSG:3857 at zoom 19.
  Surround each core with a one-tile halo for the [classifier](DETECTION.md).
  The estimate counts unique requested tiles, including halos, before cache
  hits. First-time training may also fetch the four reference blocks.
- Assign each center to a single half-open core and keep centers inside the
  municipality. Use an STRtree to find nearby candidates across core seams,
  then apply the [phase 10 rules](TRACKING.md) to the shared footprint.
  This matcher is designed for metropolitan France. A group can include
  more than one detection or a lower-scoring alternative.
- Abort a town on a failed block by default. With CLI `--partial`, intersect
  the successful core sets across all requested years and record missing
  cores per year. An empty intersection cannot be published. Compute areas
  in Lambert-93. Full coverage means all requested cores processed, with
  no guarantee of visibility or model accuracy.
- Reuse raw JPEGs in data/raw/orthophotos and content-addressed block
  results in data/cache/municipal. Each signature includes source bytes,
  grid, edition, classifier, training and software versions. Keep the JPEGs
  for visual review. Missing or changed imagery prevents preview rendering.
  PostGIS stores the results and provenance. Repeating an identical run
  reuses its survey ID. Progress is in memory for the local process only.

## Gironde checks

[IGN BD ORTHO](https://www.data.gouv.fr/datasets/bd-ortho-r), Licence Ouverte
2.0. All 39 cores were processed for both editions, with no excluded blocks.

| Municipality | Area (ha) | 2021 candidates | 2024 candidates | Possible appearances | Possible losses | Persistent | Uncertain |
|---|---:|---:|---:|---:|---:|---:|---:|
| Castelmoron-d’Albret | 2.83 | 0 | 0 | 0 | 0 | 0 | 0 |
| Sainte-Foy-la-Grande | 57.97 | 15 | 8 | 2 | 7 | 6 | 2 |
| Tarnès | 143.86 | 38 | 28 | 8 | 17 | 19 | 3 |

Counts describe detections. In a visual spot check at Tarnès, some apparent
losses were consistent with covered pools. Training and validation in
Mérignac provide no accuracy estimate for these towns. Independent reference
data would be needed to estimate construction or demolition rates.

See [phase 12](POOL_REVIEWS.md) for per-year corrections and optional second opinions.
