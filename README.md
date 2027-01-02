# OrbitRisk

**Geospatial platform preview** — [Explore cadastral changes on the interactive map](docs/MAP.md) for two municipalities in Gironde across four editions from 2020 to 2025.

[Test crop yield models across countries](docs/INTERNATIONAL.md) using 45 years of national yield records, regional growing calendars and climate anomalies. Compare five approaches on 6,665 matched harvests from 2005 to 2025.

[Compare spring yield estimates across five French crops](docs/SEASON_YIELDS.md) using weather anomalies, modelled soil water and satellite surface moisture. Explore the error by department, season and model, with the dated wine replay evaluated separately.

[Replay pre-harvest wine yield estimates](docs/PREHARVEST.md) in May, June and July using dated weather observations and Sentinel-2 vegetation and moisture indices. Compare each estimate with the published harvest or compute a new bulletin from local observations.

[Explore agricultural potential](docs/LAND_POTENTIAL.md) by combining climate, soil, slope and seasonal water deficits across 2,424 cells. Compare the results with satellite observations of cropland and test the models on French yields from 2020 to 2025.

[Map persistent shifts in climate suitability](docs/CLIMATE_TERRITORIES.md) across 2,598 land cells over 44 growing seasons. Compare four crop profiles with regional studies and 28 international reference points.

[Open the agricultural observatory](docs/OBSERVATORY.md) to follow 1,854 French field footprints in Sentinel-2 imagery and test the stability of yield forecasts across years and regions.

[Compare July yield forecasts](docs/CROP_COMPARISON.md) for wine, wheat, grain maize, potatoes and carrots. Replay seven seasons, compare six methods and check the separate dated Sentinel-2 vineyard sample.

[Explore the expanded vineyard network](docs/WINE_NETWORK.md) across 35 departments and eight seasons. Compare July forecasts with the original pilot and see which imagery was available in time.

[Test satellite and soil signals against weather forecasts](docs/WINE_FUSION.md) for wine yields. Inspect dated Sentinel-2 vineyard images and compare matched harvests with historical frequencies.

[Backtest four weather hazards for wine yields](docs/WINE_RISKS.md) across the same harvests. Inspect daily readings, geographic exclusions and year-by-year stability.

[Compare nearby weather stations and denser Sentinel-2 coverage](docs/WINE_STATIONS.md) on the same vineyard cells, with dated and retrospective harvest tests.

[Inspect vineyards before and after frost](docs/WINE_FROST.md) on matched Sentinel-2 pixels. Explore individual parcels, contrast the same dates in other seasons and check the limits of yield forecasting.

[Compare nearby vineyard forecasts](docs/WINE_LOCAL.md) across five harvest seasons. Test whether frost timing, local weather anomalies, soil water and satellite vegetation help identify which department is more exposed.

[Compare local and wider vineyard risk](docs/WINE_CALIBRATION.md) with historical probability calibration. Separate errors in the expected share of declines each year from errors in ranking departments.

[Test vineyard alert thresholds](docs/WINE_MODELS.md) across four forecasting methods. Map missed declines and false alarms, compare rankings within each year and inspect how weather and satellite measurements affect the predictions.

[Compare vineyard forecasts from May through August](docs/WINE_CALENDAR.md) on the same harvests. Inspect monthly Sentinel-2 measurements, rolling vineyard boundaries and the first alerts.

[Inspect spring weather anomalies and vineyard pixels](docs/VINEYARDS.md) side by side with whole-site Sentinel-2 measurements. Compare forecasts on matched harvests and inspect changes in vineyard declarations since 2018.

[Explore July vineyard forecasts across metropolitan France](docs/COVERAGE.md) and check whether four more years and 66 additional departments improve the predictions. Compare models on the same harvests and export the annual results as GeoJSON.

[Test whether spring weather and vegetation improve July forecasts](docs/SPRING.md) across 30 sites. Inspect Sentinel-2 images alongside rainfall, frost and heat, then compare the results with actual vineyard yields.

[Replay the July 1 decision with dated inputs](docs/DATED.md) from 90 Sentinel-2 windows and 18 weather stations. Check how often the inputs were available and compare vineyard forecasts with the historical frequency of yield declines.

[Compare Sentinel-2 over whole sites and declared crops](docs/FIELDS.md) across 30 sites. Inspect paired vegetation and moisture maps, then check yield predictions against 243 departmental harvests.

[Compare early crop monitoring strategies](docs/PHENOLOGY.md) on seven harvest seasons. Explore thermal time, local MODIS trajectories and the trade-off between inspections and missed yield declines.

[Select yield models and audit abstentions](docs/SELECTION.md) across five crops. Check the first warning date for each harvest, missed declines and false alarms against a historical baseline.

[Compare soil water, daily weather extremes and satellite anomalies](docs/SIGNALS.md) for five crops. Test two algorithms on held-out regions, explore a separate Sentinel-2 parcel study and export an interactive offline comparison of the 2022–2025 campaigns.

[Test crop alerts on unseen regions](docs/RELIABILITY.md) across five crops and 94 French departments. Compare false alarms and missed declines under two thresholds, isolate individual campaigns, and inspect how weather and satellite observations contribute to each score.

[Replay early crop yield alerts](docs/ALERTS.md) for five crops across 94 French departments. Explore missed declines and false alarms from May to August, inspect historical thresholds and compare results on the Sentinel-2 pilot.

[Follow the growing season](docs/SEASON.md) on 23 French pilot sites from 2018 to 2025. Compare Sentinel-2 vegetation and moisture with the local climate record, inspect each acquisition and replay departmental yield alerts in June, July and August.

[Explore crop parcels in Sentinel-2 imagery](docs/PARCEL_SCENES.md) across 30 French pilot areas in 2018–2025. Inspect vegetation inside annual field boundaries, download GeoTIFFs and compare wheat and vineyard forecasts on matched samples.

[Backtest crop forecasts](docs/BACKTEST.md) across the 2019–2025 harvests. Compare five forecast dates on the same observations, hold out a French region and check how often alerts miss a yield decline. Install with `pip install -e ".[forecast]"`.

[Compare historical crop forecasts](docs/FORECAST.md) against simple baselines, inspect errors by department and simulate changes in rainfall or temperature.

[Prepare agricultural training datasets](docs/TRAINING.md) with historical yields, weather, satellite vegetation estimates, soil and terrain for five crops in France. Export aligned inputs and targets in chronological training, validation and test sets.

[Explore observed harvests in France](docs/HARVESTS.md) for five crops, compare annual yields, areas and production with the previous five years, and export departmental or regional series.

[Assess crop profiles with soil, relief and seasonal sunlight](docs/ATLAS_SITE.md) on the regional grid. Inspect each factor and compare the results with climate alone.

[Explore the regional agricultural atlas](docs/ATLAS.md) to compare periods across thousands of cells, adjust crop profiles, map climate and satellite land cover, and export annual series as CSV or GeoJSON.

[Compare satellite images and weather worldwide](docs/WORLD.md) for up to six sites, with dated Sentinel-2 scenes, NDVI and NDMI, NASA POWER weather, local history and exports.

[Find comparable sites](docs/ANALOGUES.md) across periods with weighted criteria, sensitivity checks, French weather stations, an international sample and custom annual CSV data. See the [comparison of existing tools](docs/CONCURRENCE.md).

[Explore France](docs/FRANCE.md) with on-demand land cover and climate, municipal batches, drawn polygons and a local history.

[Animate annual maps](docs/PLAYBACK.md) with synchronized overlays, a before/after slider, 2 km change grids and GIF export.

[Compare municipalities](docs/TERRITORIES.md) with maps, rankings and scatter plots for land cover, climate and pool detections.

[Explore soil drought and climate](docs/CLIMATE.md) from 1991 to 2025 and compare with annual land cover.

[Explore territory changes](docs/PHENOMENA.md) across vegetation, water, built areas, buildings, solar arrays and pools.

[Review covered pools and retrain a second classifier](docs/POOL_REVIEWS.md) with dated visual corrections.

[Run municipal pool surveys](docs/MUNICIPAL_SURVEYS.md) with shared coverage, photo comparison and CSV or GeoJSON exports.

[Compare 2021 and 2024 pool detections](docs/TRACKING.md) with synchronized photos and export the reviewed changes.

[Review pool candidates on dated IGN photos](docs/DETECTION.md) for four sectors of Mérignac in 2021 and 2024.

[Rank territories, map changes and compare paired indicators](docs/SPATIAL_STATISTICS.md) across two periods.

[Compare time series and dated GeoTIFFs](docs/TIME_SERIES.md) for a station, grid cell or selected area.

[Browse the spatial data catalog](docs/CATALOG.md) to overlay ten years of monthly weather observations in Gironde, inspect station values and import dated GeoJSON or CSV observations.

[Follow a building or parcel across editions](docs/OBJECT_HISTORY.md), including branches and uncertain matches.

A technical prototype that turns satellite images into an auditable drought-stress record for a vineyard parcel, built for parametric crop insurance pilots.

[![CI](https://github.com/danyballand/OrbitRisk/actions/workflows/ci.yml/badge.svg)](https://github.com/danyballand/OrbitRisk/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**[V2 vineyard replay, July–August 2021–2023](docs/DROUGHT_REPLAY.md).** The absolute signal fired in **10 of 13** evaluable parcel-summers classified as non-dry by station rainfall. Four also reached a low seasonal percentile during an episode.

- **Problem:** parametric insurance pays out automatically when a measured index crosses a threshold, so the insurer needs a drought signal per parcel that it can verify, not a black-box score.
- **Input:** a vineyard parcel polygon (GeoJSON) and a date range.
- **Processing:** free Sentinel-2 satellite images, with clouds and non-vine pixels masked out, are turned into a water-stress index (NDMI) every 10 days and compared with the same dates in earlier years.
- **Output:** a JSON time series with a verdict per parcel (`accepted`, `ambiguous` or `rejected`) and the explicit reasons behind it.

## Overview

OrbitRisk is a FastAPI and CLI prototype. The drought pilot follows the same 10 French vineyard parcels over three summers. It has no production deployments or customers.

The design choice that matters most is that the engine prefers saying "not sure" to overclaiming. A parcel is accepted only if its water-stress index is low in absolute terms, low compared with that parcel's own history, and backed by enough clean pixels. Anything else is flagged for review with a named reason.

## Why I built it

Parametric insurance pays out when an index crosses a threshold, so the index has to be defensible. Two problems make that hard with satellite data on vineyards:

- **Basis risk.** A naive average over a parcel mixes vine pixels with roads, hedges, roofs and bare soil, so the index can move for reasons unrelated to the crop.
- **Auditability.** An actuary or a reinsurer needs to see why a trigger fired: which dates, how many usable pixels, how cloudy, compared with what baseline.

OrbitRisk explores whether free Sentinel-2 data plus deterministic, documented rules can produce a signal that holds up to that review, before any machine-learning model is justified. The reasoning is recorded in the [architecture decision records](docs/adr/).

## How it works

```mermaid
flowchart LR
    A[Vineyard polygon + dates] --> B[Sentinel-2 observations]
    B --> C[Cloud and spatial masking]
    C --> D[NDVI / NDWI / NDMI computation]
    D --> E[Temporal smoothing and trigger logic]
    E --> F[Auditable JSON response]
```

1. The parcel is projected onto a fixed 10 m grid. A negative edge buffer and, when available, the official French parcel register (IGN RPG) crop outline remove non-vine pixels.
2. Sentinel-2 L2A scenes are loaded from Microsoft Planetary Computer. Cloud, shadow and snow pixels are excluded using the scene classification layer.
3. Vegetation and moisture indices are computed per pixel and aggregated into 10-day composites.
4. NDMI is smoothed (EMA) and compared with observations within 20 days of the same date in previous years (seasonal percentile).
5. A deterministic classifier returns `accepted`, `ambiguous` or `rejected` with reasons such as `seasonal_percentile_not_low` or `quality_warnings_require_review`.

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## V2 drought replay

[Protocol committed before calculation](docs/DROUGHT_PROTOCOL.md) · [All 30 cases and limits](docs/DROUGHT_REPLAY.md) · [CSV](docs/drought/cases.csv)

Each summer uses the three preceding years. The absolute trigger requires two consecutive 10-day periods with smoothed NDMI ≤ 0.15. Gaps reset the sequence. A separate check flags at least one seasonal percentile ≤ 0.25 during an episode. Image quality is reported independently.

| July–August | Trigger / evaluable | Trigger and low percentile | Trigger / evaluable non-dry | Both / evaluable non-dry |
|---|---:|---:|---:|---:|
| 2021 | 7/10 | 3/10 | 6/8 | 2/8 |
| 2022 | **9/10** | 8/10 | 2/3 | 2/3 |
| 2023 | 7/7 | 3/7 | 2/2 | 0/2 |
| Total | 23/27 | 14/27 | **10/13 (76.9%)** | **4/13 (30.8%)** |

The independent [Météo-France](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-quotidiennes) control labels a summer dry when its two-month rainfall is at or below the station’s 1991–2020 20th percentile. Of 15 non-dry cases, two lacked consecutive usable images. All 12 dry cases triggered, nine with a low percentile. Three cases had no eligible station. One of these also lacked consecutive images, leaving 25 cases with both measurements.

**2023 sensitivity.** The 2022 drought in the reference can mask a low percentile. Replacing 2022 with 2019 raised the count from 3/7 to 5/7, adding Bordeaux Right Bank 02 and Sauternes 01. The absolute trigger stayed at 7/7 with identical target images. [Paired results](docs/drought/sensitivity.csv)

**[Two consecutive low percentiles](docs/DROUGHT_PERSISTENCE.md).** Requiring two adjacent 10-day periods at or below 0.25 in the same V2 episode reduced the combined count from **4/13 to 3/13** in non-dry summers and from **9/12 to 7/12** in dry summers. The absolute trigger stayed at 23/27. Station rainfall alone cannot establish whether the vines were stressed. This offline comparison leaves V2 unchanged.

### Archived 2022 pilot (V1)

![Archived V1 results on 10 vineyard parcels](docs/images/drought-2022-results.svg)

V1 counted a trigger at Béziers 01 across a missing period. V2 resets smoothing there, which explains the difference from the archived result below. [Continuity audit](docs/TEMPORAL_AUDIT.md)

July-August 2022 run on 10 vineyard parcels taken from the public IGN RPG 2023 register (5 around Bordeaux, 5 in Languedoc). Figures come from [reports/bordeaux-2022-batch-validation.md](reports/bordeaux-2022-batch-validation.md) and [reports/languedoc-2022-batch-validation.md](reports/languedoc-2022-batch-validation.md).

| | Parcels | What it means |
| --- | ---: | --- |
| Analysed | 10 | The archived V1 rule counted a trigger on all 10 parcels |
| Accepted | 6 | Trigger present, unusually dry versus the parcel's own 2019-2021 history, no quality warning |
| Ambiguous | 4 | Trigger present, but at least one check failed, so the result goes to review |
| Rejected | 0 | No parcel hit a hard failure (for example fewer than 20 valid pixels, no baseline, or every period clouded out) |

Why the 4 ambiguous parcels were not reported as drought:

| Parcel | Lowest seasonal percentile | Reason kept ambiguous |
| --- | ---: | --- |
| Bordeaux Right Bank 02 | 0.00 | One target period flagged for high cloud and low clear fraction |
| Minervois 01 | 0.25 | One target period flagged for cloud; usable pixels dropped to 121 |
| Minervois 02 | 0.56 | Low NDMI is normal for this parcel at this time of year; one cloudy period |
| Béziers 01 | 0.64 | Not dry for its own history; final August composite was 95% cloud with 127 valid pixels |

**Example of historical review.** Minervois 02 has a smoothed NDMI around -0.03 for the whole window, which is lower than the accepted Pic Saint-Loup 02 parcel and well under the 0.15 trigger. A fixed-threshold rule would have flagged it. Its seasonal percentile never drops below 0.56, so compared with its own 2019-2021 observations it was not unusually dry, and OrbitRisk keeps it ambiguous (left panel of the figure above).

A separate mask benchmark on one parcel (Bordeaux Right Bank 01) compared the raw parcel average with the RPG crop outline. The outline covered 87% of the analysed pixels; masking out the rest reduced mean valid pixels per period from 3,341 to 2,606, which was still enough for the drought signal, and the benchmark rated the crop mask `improved` ([report](reports/rpg-2023-first-real-mask-benchmark.md)).

Full write-up: [docs/2022_DROUGHT_VALIDATION_REPORT.md](docs/2022_DROUGHT_VALIDATION_REPORT.md).

## Example output

Abridged from [demo/mga_pilot_2022/outputs/worst_failure_summary.json](demo/mga_pilot_2022/outputs/worst_failure_summary.json) (Béziers 01). Values are unchanged; only some fields and five of the six periods are omitted.

```json
{
  "aoi_id": "FR_RPG23_BEZIERS_01",
  "classification": "ambiguous",
  "confidence": 0.7066368421052631,
  "detected": true,
  "trigger": "ndmi_ema_below_0.15_for_2_periods",
  "reasons": [
    "seasonal_percentile_not_low",
    "quality_warnings_require_review"
  ],
  "quality": {
    "baseline_supported_period_count": 6,
    "mean_cloud_pct": 15.842396880771597,
    "min_baseline_percentile": 0.6363636363636364,
    "min_valid_pixel_count": 127,
    "quality_flag_counts": {
      "high_cloud_fraction": 1,
      "low_clear_fraction": 1
    },
    "target_period_count": 6
  },
  "ndmi_periods": [
    {
      "period": "2022-08-24/2022-08-31",
      "ndmi_mean": 0.2042471021413803,
      "ndmi_ema": 0.17888177931731003,
      "ndmi_baseline_percentile": 1.0,
      "cloud_pct": 95.05438128462959,
      "valid_pixel_count": 127,
      "quality": "poor",
      "quality_flags": ["low_clear_fraction", "high_cloud_fraction"]
    }
  ]
}
```

The accepted counterpart is [strongest_success_summary.json](demo/mga_pilot_2022/outputs/strongest_success_summary.json) (Pic Saint-Loup 02).

## Quickstart

Requires Python 3.11+ and a GDAL runtime for `rasterio`.

```bash
git clone https://github.com/danyballand/OrbitRisk.git && cd OrbitRisk
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
orbitrisk replay-2022
```

`replay-2022` runs offline and prints the archived V1 verdict for each of the 10 parcels from the tracked results:

```text
Parcel                  Region     Verdict    Min pct  Min px  Reasons
----------------------  ---------  ---------  -------  ------  ------------------------------------------------------------
BORDEAUX_RIGHT_BANK_01  bordeaux   accepted   0.00     2606    clear_drought_trigger
BORDEAUX_RIGHT_BANK_02  bordeaux   ambiguous  0.00     1312    quality_warnings_require_review
...
MINERVOIS_02            languedoc  ambiguous  0.56     1274    seasonal_percentile_not_low, quality_warnings_require_review
BEZIERS_01              languedoc  ambiguous  0.64     127     seasonal_percentile_not_low, quality_warnings_require_review

10 parcels analysed: 6 accepted, 4 ambiguous, 0 rejected
```

To go further: `pytest` runs the test suite, and `ORBITRISK_ENV=local uvicorn orbitrisk.api.main:app --reload` starts the API (the default `POST /v1/risk/quote` returns a deterministic dry-run response). Live Sentinel-2 runs against Planetary Computer, the other CLI commands and API keys are covered in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Validation and limitations

- **Resolution.** Sentinel-2 pixels are 10 m. That is enough for a parcel-level signal on reasonably large parcels, not for separating vine rows from the soil between them. Many parcel edges contain mixed pixels (vines plus roads, hedges, roofs or bare soil).
- **Clouds.** Cloudy periods reduce the number of usable pixels. All four ambiguous cases in the archived V1 pilot carry a quality warning.
- **No ground truth.** The repository contains no insurance claims, yield losses or field observations. "Accepted" means the parcel passed the documented rules during a known drought, not that a loss was confirmed. There is no supervised model for the same reason.
- **Rainfall proxy.** Disagreement with a nearby rain gauge cannot establish a false alarm at vine level. Totals can hide dry spells. Eight stations, overlapping reference years and three shared summers limit generalisation.
- **V2 coverage.** All 60 annual image collections succeeded. Of 210 target periods, 16 were missing and 46 unusable. V2 retained 16 poor and one moderate observation among the 148 usable periods. Three 2023 cases had no adjacent usable pair and remain indeterminate.
- **Small sample.** 10 parcels in two regions. The mask benchmark covers one parcel.
- **Prototype status.** Not deployed, not used by any insurer. The dry-run endpoint returns placeholder values; live runs use Planetary Computer.

Calibration choices are explained in [docs/NDMI_TRIGGER_CALIBRATION.md](docs/NDMI_TRIGGER_CALIBRATION.md).

## Repository structure

```text
src/orbitrisk/     FastAPI app, CLI, geospatial processing, time series, classifiers
tests/             Unit tests (pytest), run in CI with Ruff
reports/           Tracked validation and mask benchmark outputs (JSON, Markdown, SVG)
demo/mga_pilot_2022/  Offline demo pack: requests, response summaries, reports, charts
data/              Public RPG 2023 vineyard parcels and crop outlines (GeoJSON)
examples/          AOI batch manifests used by the CLI
docs/              Validation report, architecture, API contract, ADRs, roadmap
scripts/           Data-pack builder and README figure renderer
```

## Status and next steps

OrbitRisk is a working proof of concept, maintained as an open-source project. The next steps, in order:

1. **Review the [rainfall comparison](docs/DROUGHT_REPLAY.md).** The [two-period check](docs/DROUGHT_PERSISTENCE.md) excluded one non-dry case and two dry cases.
2. **Widen the sample.** More parcels and regions beyond Bordeaux and Languedoc, and the mask benchmark on more than one parcel.
3. **Other crops.** Test whether the rules transfer beyond vineyards, starting with crops already covered by the IGN RPG register.

Issues and pull requests are welcome, especially on validation data and masking.

## Further documentation

- [2022 drought validation report](docs/2022_DROUGHT_VALIDATION_REPORT.md)
- [Development guide and full CLI reference](docs/DEVELOPMENT.md)
- [Architecture](docs/ARCHITECTURE.md) and [API contract](docs/API_CONTRACT.md)
- [First real crop-mask benchmark](docs/FIRST_REAL_MASK_BENCHMARK.md)
- [NDMI trigger calibration](docs/NDMI_TRIGGER_CALIBRATION.md)
- [Architecture decision records](docs/adr/)
- [Demo pack](demo/mga_pilot_2022/README.md)
- [Documentation index](docs/README.md), including the [original POC plan and roadmap](docs/archive/)

## Author

Built by [Dany Balland](https://github.com/danyballand).

## License

Released under the [MIT License](LICENSE).
