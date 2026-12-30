# Phase 7 — Time series and dated raster grids

Open [the map](http://127.0.0.1:8000/map/) and choose **Catalogue**.
Filter by precipitation or temperature and choose **Analyser**.
Select a station, switch between years and months, then move the slider.
**Voir les écarts** displays differences from the available reference mean.
**CSV** saves the active series with dates, values, deviations, counts,
units, site key and dataset fingerprint. The year filter in the catalog
chooses datasets. It does not truncate their history.

To restrict the analysis, draw or select a polygon on the map first,
then enable the selection checkbox in the analysis dialog. Point locations
and pixel centroids inside or on the boundary are included. A parcel
smaller than a pixel may contain no centroid. Empty selections are reported
explicitly. They do not fall back to the full extent.

## Reproduce the pilot

Follow [catalog setup](CATALOG.md), including the default climate sync.
Run these commands from the repository root with the same PostGIS environment.

```sh
python -m orbitrisk.catalog.raster
(cd web && npm ci && npm run build)
```

Restart the local API after upgrading. The first command builds ten annual
GeoTIFFs in `data/processed/rain_grid` from the latest imported 2016–2025
Gironde MENSQ rainfall release. The source fingerprint is in each image.
Rebuilding identical data reuses the dataset. Select **Pluie annuelle**
in the catalog and **Superposer** to change the year and download the
original GeoTIFF. The legend spans all dates of this dataset. Choose
**Analyser** to compare individual cells or their unweighted mean.

The demonstration selects stations with all 120 monthly sums in the same
10 km Lambert-93 cell. It sums rainfall by station and year, then averages
station totals within each cell. The initial local release contains 13
eligible stations in 13 cells. These are point measurements grouped by
location. No values are inferred between stations. Blank pixels are unknown.
A cell mean does not estimate rainfall over the entire department.

## Calculation rules

- Station IDs separate weather series. The default is the longest available
  record with alphabetical tie breaking. Generic CSV measurements are
  grouped by point coordinates and use the daily calendar.
- MENSQ rainfall totals require 12 valid months. Annual temperature uses a
  day-weighted mean of all 12 monthly averages, including leap days.
  Missing calendar points remain null. Counts in the CSV refer to months
  for annual weather, individual values for daily or monthly data, and
  valid pixels for rasters.
- Each deviation subtracts the mean of at least three observed values,
  including the current observation. Monthly series compare the same
  calendar month across years. All other series use the selected series
  mean. These are descriptive deviations, without a climatological normal.
- The annual trend is an ordinary least-squares slope against actual years
  with at least three valid annual observations. Two non-overlapping
  windows show the second mean minus the first only if both are complete.
  The window difference and slope measure different quantities and may
  have different signs. Neither is evidence of causation or a drought verdict.
- In the initial Bordeaux-Mérignac release (33281001), mean annual rain
  was 927.24 mm over 2016–2020 and 917.88 mm over 2021–2025. The difference
  is −9.36 mm. The fitted slope across all ten years is +10.15 mm/year.

## Import another raster series

Use trusted, self-contained, single-band GeoTIFFs with the same dimensions,
CRS and affine transform. File stems give the observation dates. Use the
catalog command with a JSON manifest next to the files.

```json
{
  "topic": "vegetation",
  "title": "Vegetation index",
  "source": "Example",
  "source_url": "https://example.org/",
  "license": "Example only",
  "territory": "demo",
  "kind": "raster",
  "unit": "index",
  "start_date": "2023-01-01",
  "end_date": "2024-12-31",
  "files": ["2023-05-01.tif", "2024-05-01.tif"]
}
```

The importer applies band scale and offset, skips masked and nonfinite
values and retains the original bytes. Every valid pixel has a WGS84
polygon for map queries. A dated image with no valid pixels stays in the
timeline. At least one pixel in the stack must be valid. Missing acquisition
dates are not guessed for arbitrary imagery. Generic grids can have
different valid counts by date. Verify those counts before comparing.
Cell means use equal weights, without fractional overlap weighting.

The pilot supports up to 100,000 pixels including masked cells across
500 frames, 16 MB per file and 64 MB total. The map uses the existing
viewport limit of 5,000 visible features. Large remote satellite mosaics
and on-demand tile servers are outside this implementation.
