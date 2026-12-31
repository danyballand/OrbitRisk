# Phase 16 — Annual maps of Gironde

Open [Évolutions → Animer](http://127.0.0.1:8000/map/). Choose an indicator,
a period and an optional overlay. Press play to restart from the beginning
when the last year is selected. Playback stops at the last observation.
Scrub the timeline, use its arrow keys or click a chart bar to pause on a date.
The speed selector ranges from half to four times the default of one second
per observation. The purple circles use area proportional to annual values.
The sample circle provides the scale. Zeros and missing values have no circle.
The selected municipality panel distinguishes them.

- **Valeur** shows each year's observation. Land classes use the percentage
  of the municipality's common valid area. The panel and bars always show
  the selected municipality's annual observations.
- **Écart** subtracts the first observation of the chosen period. Differences
  in class shares are percentage points. The legend stays fixed across frames.
- **Avant / après** keeps the first year on the left. Drag the divider or use
  the labelled slider to compare it with the current year on the right.
- **Concentration** sums hectares entering or leaving the class in each 2 km
  square between the baseline and the displayed date. A pixel that changed back
  contributes zero. Hover or tap to inspect the square. A square can include
  several municipalities. Changes in classification can also arise from image
  quality or seasonal effects.

Select **Exporter le GIF** to render all observations in the chosen period at
960 × 800 in the browser, including the selected mode, divider position,
overlay, legend and credits. The export loops at the selected playback speed.
Cancel during encoding or close the view to stop. No image upload is required.

## Available observations

| Indicator | Calendar | Pilot coverage |
| --- | --- | --- |
| Built, trees, vegetation, water | 2017–2023 | 534 municipalities |
| Soil dry months, mean temperature, total rain | 1991–2025 | 244 municipalities assigned to six ERA5 grid points |
| Raw pool candidates | 2021 and 2024 | Five complete municipal surveys |

The overlay selector requires at least two shared dates. No missing dates
are interpolated. The default weather range is 2016–2025. Weather markers
use grid centres, and municipal weather fills use the assigned regional
series. See [climate definitions](CLIMATE.md) and [survey limits](TERRITORIES.md).
Pool counts require visual verification. No inference of installation dates
is made.

## Local setup

Follow the [territory setup](TERRITORIES.md). Rebuild both local summaries
when the annual classifications or municipal boundaries change.

```sh
python -m orbitrisk.catalog.territories
python -m orbitrisk.catalog.transitions
(cd web && npm ci && npm run build)
```

Restart the local API after the upgrade. The authenticated
`GET /v2/phenomena/timeline` supplies annual values, observation dates,
climate cells, municipal display paths and optional concentration data
in a single request. The browser reuses this snapshot throughout playback.

The grid uses EPSG:32630 aligned to the 10 m [classification](PHENOMENA.md).
Each square has 200 × 200 pixels. Centres must be in Gironde and valid for all
seven editions. Squares below 20,000 eligible pixels are excluded. The summary
stores row-major cell IDs, valid pixel counts and changed pixel counts for all
21 year pairs. Divide counts by 100 for hectares. Paths use SVG's inverted
northing. Display clipping uses simplified boundaries. Statistics use the
full geometries. Missing or incompatible grid fingerprints hide the concentration
mode. Outdated municipal boundaries trigger HTTP 409. Local processed data
are excluded from version control.
