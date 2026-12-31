# Phase 15 — Compare municipalities

Open [Évolutions](http://127.0.0.1:8000/map/) and choose **Comparer**.
Choose a primary indicator for the ranking and another for the scatter plot.
Switch the map between them. Select a municipality on the map or in the list,
then use **Explorer la commune** to inspect its change map or photo evidence.
Search, sort order and the **Atypiques** filter apply to the ranking and CSV.
The scatter plot and its coefficient always use the full paired population.
Selecting a point clears the filters. A weather point selects its first member
by INSEE code. Grey polygons are filtered or unavailable. Missing measurements
remain blank in the export.

## Prepare a local installation

First prepare [annual classifications and Gironde boundaries](PHENOMENA.md),
[climate](CLIMATE.md) and optionally [pool surveys](MUNICIPAL_SURVEYS.md).
Using the same environment and database, build the local summary and web app.

```sh
python -m orbitrisk.catalog.territories
(cd web && npm ci && npm run build)
```

The summary in data/processed/territories.json is ignored by Git.
Rebuild after replacing any land-cover raster or municipal boundaries.
The generator verifies raster fingerprints before and after the batch.
The API rejects a changed boundary dataset until the summary is rebuilt.
Restart the API after upgrading code.

The pilot adds three [ERA5 points](CLIMATE.md) to cover the pool surveys.
Import individually, respecting the provider's [weighted limits](https://open-meteo.com/en/pricing)
and [non-commercial terms](https://open-meteo.com/en/terms) for the free endpoint.

```sh
python -m orbitrisk.catalog.climate 44.75 0
python -m orbitrisk.catalog.climate 45 -0.25
python -m orbitrisk.catalog.climate 44.75 0.25
```

## Interpretation

- The authenticated GET /v2/phenomena/territories accepts x, y, start, end and
  relative. Default values are built, vegetation, 2017, 2023 and true.
  The response includes source fingerprints and simplified Lambert-93 SVG
  paths for display. Statistics use the original boundaries.
- Compare built, vegetation, trees or water in hectares or percentage points
  of the shared valid area. Every selected interval uses the same pixels
  valid across all seven editions. A shorter single-town analysis may use
  more pixels. Small areas can show large percentage shifts.
- Temperature and precipitation are differences between the two annual
  values. Dry months are counted from January of the first year through
  December of the last. For weather comparisons each available ERA5 cell
  contributes a single point with the unweighted mean of municipal changes.
  The pilot covers 244 municipalities across six cells. Weather correlations
  are highly sensitive to individual points.
- With x=pool use relative=false, start=2021, end=2024 and y=dry, temp or rain.
  Use the latest full-coverage survey at threshold 0.75 per municipality.
  Differences count raw candidates at the endpoints. Photo interpretation,
  shadows and covers can change counts. The five-town pilot has no reported
  correlation coefficient.
- Descriptive Pearson r requires five paired units and variation on both axes.
  Land-cover classes compete for the same area and trees are included in
  vegetation. Correlations do not establish causation. The primary metric's
  Tukey fences use Q1 and Q3 extended by 1.5 interquartile ranges on each
  side, with at least ten values and positive interquartile range. Review
  flagged cases for geography, size and possible classification errors.
