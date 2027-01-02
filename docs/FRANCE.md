# Phase 17 — On-demand analysis in France

Open [Évolutions → France](http://127.0.0.1:8000/map/). Type at least two
characters of a name or INSEE code. Add up to ten municipalities, choose
an indicator and two years, then press **Analyser**. Each batch member gets
its own time series. Select a result to inspect it. The batch CSV contains
the selected indicator for all successful members. GeoJSON exports the
displayed boundary, annual series, provenance and any display grid.

To analyze a custom area, locate it with the search or pan and zoom.
Press **Tracer une zone**, click at least three vertices, then **Valider le
tracé**. The polygon replaces the municipal selection. It can cross boundaries.
Alternatively, draw on the main map and use **Zone sélectionnée**.
Use the chart bars or play button to inspect individual years.
To reopen a stored result use **Historique local**.

## Local setup

The Mac launcher enables the France runner. On another machine use the
[map setup](MAP.md), build the frontend and start a single local API process.

```sh
(cd web && npm ci && npm run build)
ORBITRISK_ENV=local ORBITRISK_LOCAL_FRANCE=1 uvicorn orbitrisk.api.main:app --host 127.0.0.1 --port 8000
```

The runner accepts authenticated loopback requests only. Keep the default
key and local runner private. The national analysis itself needs no prior
department import. The existing cadastre and regional workspaces retain
their own prerequisites and Gironde coverage.

- GET `/v2/france/communes?q=2A004` searches a local snapshot of the
  [administrative directory](https://geo.api.gouv.fr/decoupage-administratif/communes).
  GET `/v2/france/communes/2A004` loads a boundary on demand.
- POST `/v2/france/job` accepts a JSON request such as
  `{"codes":["75056","69123"],"family":"land","start":2017,"end":2023}`.
  For a drawing replace codes with area, a WGS84 GeoJSON polygonal Feature,
  and an optional name. Use family climate to request weather.
- GET the same job path for progress. DELETE asks the worker to stop between
  reads. Only one batch runs at a time. Completed reports survive cancellation
  and server restarts. Pending work is in memory. A failed town is reported
  separately. A provider quota response stops further requests in that batch.
- GET `/v2/france/reports` lists summaries. GET `/v2/france/reports/{id}`
  reopens one. The local SQLite file in data/processed/france contains
  compressed reports including drawings. It is not tracked by Git.
  Repeating a request with the same feature, family and period reuses its
  saved report. The initial directory, boundaries, weather points and
  projected satellite windows are also cached locally. There is no automatic
  refresh or eviction. A new search can use cached sources offline. The
  IGN background and new downloads still need Internet access.

## Interpretation and limits

The local directory snapshot has 34,969 entries including Corsica and
overseas territories. Coverage depends on available contours, valid
observations and provider quotas. Drawings must have at most 10,000
coordinates. The satellite reader supports extents up to six degrees per
axis within UTM coverage, excluding antimeridian crossings. Large forests
and dispersed islands can require substantial downloads and processing.

**Land cover, 2017–2023.** OrbitRisk reads only relevant windows of
[Impact Observatory annual Sentinel-2 classifications](https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02)
under CC BY 4.0. It selects intersecting UTM zones and latitude bands,
uses nearest-neighbour sampling on a common 10 m grid, and fills missing
pixels at seams. Pixel centres must be inside the shape and valid in every
selected year. The same present-day outline is used throughout. The chart
reports hectares. The map shows percentage-point changes in each clipped
square relative to the first year. Square size adapts to the extent, up
to 32 squares per axis. In GeoJSON each grid feature stores the valid
pixel count and annual class counts in chronological order. Each pixel
represents 0.01 ha. Trees are part of vegetation. The built class can
include roads and mixed urban surfaces. Classification shifts alone cannot
establish construction, clearance or demolition.

**Climate, 1991–2025.** The app reuses [Phase 14 calculations](CLIMATE.md).
It rounds a representative interior point to a 0.25° ERA5 grid centre.
The dashed square illustrates that regional assignment. This is a single
climate series even for a large polygon. Missing offshore or incomplete
data trigger a warning. A new point downloads 35 years of daily data.
Requests for new grid points are spaced by at least 95 seconds after a
successful download. Quotas can still apply. The free [Open-Meteo service](https://open-meteo.com/en/terms)
is for non-commercial use. Data attribution is Copernicus ERA5 via
Open-Meteo, CC BY 4.0. Soil dryness is a descriptive monthly threshold.

The national browser test uses local analysis mode with the Paris and
Lyon 2017–2023 land reports and the Paris 2016–2025 climate report.
Prepare those once through the UI before running the browser suite offline.
Python tests use isolated synthetic data.
