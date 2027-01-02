# API Contract

## POST `/v1/risk/quote`

The contract is designed for actuarial systems: deterministic inputs, explicit quality
metadata, and no hidden assumptions about masking.

The live POC endpoint uses the same request/response contract:

```text
POST /v1/risk/quote/live?max_items=25
```

The live endpoint currently uses Planetary Computer/STAC and returns composited periods
according to `aggregation.temporal`.

For multi-year pilot requests, use the asynchronous job endpoint:

```text
POST /v1/risk/quote/jobs?max_items=80
GET /v1/risk/quote/jobs/{job_id}
GET /v1/risk/quote/jobs/{job_id}/result
```

The synchronous live endpoint remains available for small requests and smoke tests.
All live endpoints require `X-API-Key`. The unauthenticated dry-run contract endpoint
and `/health` remain open.

The generated OpenAPI schema includes request examples for the unauthenticated dry-run
flow, the live Sentinel-2 quote flow, and the crop-mask quote flow.

### Request

```json
{
  "request_id": "quote_2026_000123",
  "aoi": {
    "type": "Feature",
    "properties": {
      "asset_id": "FR_VINEYARD_42",
      "crop": "vineyard"
    },
    "geometry": {
      "type": "Polygon",
      "coordinates": [
        [
          [4.82, 45.73],
          [4.83, 45.73],
          [4.83, 45.74],
          [4.82, 45.74],
          [4.82, 45.73]
        ]
      ]
    }
  },
  "crs": "EPSG:4326",
  "crop_mask": {
    "type": "FeatureCollection",
    "features": [
      {
        "type": "Feature",
        "properties": {
          "source": "RPG_IGN",
          "crop": "vineyard"
        },
        "geometry": {
          "type": "Polygon",
          "coordinates": [
            [
              [4.821, 45.731],
              [4.829, 45.731],
              [4.829, 45.739],
              [4.821, 45.739],
              [4.821, 45.731]
            ]
          ]
        }
      }
    ]
  },
  "crop_mask_crs": "EPSG:4326",
  "date_range": {
    "start": "2021-01-01",
    "end": "2026-04-01"
  },
  "indices": ["ndvi", "ndmi", "ndwi"],
  "aggregation": {
    "temporal": "P10D",
    "spatial_stats": ["mean", "median", "p10", "p90", "std"]
  },
  "masking": {
    "cloud_mask": true,
    "shadow_mask": true,
    "snow_mask": true,
    "negative_buffer_m": 10,
    "min_valid_pixels": 20,
    "exclude_scl_classes": [0, 1, 3, 7, 8, 9, 10, 11],
    "min_clear_fraction": 0.7
  },
  "time_series": {
    "smoothing": {
      "method": "ema",
      "alpha": 0.35
    },
    "baseline": {
      "method": "day_of_year_percentile",
      "years": 5
    }
  },
  "trigger": {
    "ndmi_ema_threshold": 0.15,
    "min_consecutive_periods": 2
  },
  "resolution_m": 10
}
```

### Response

```json
{
  "request_id": "quote_2026_000123",
  "status": "completed",
  "source": {
    "provider": "sentinel-hub",
    "collection": "sentinel-2-l2a",
    "processing_crs": "auto-utm",
    "resolution_m": 10
  },
  "aoi_metrics": {
    "area_ha": 12.42,
    "usable_area_ha": 10.91,
    "masked_area_pct": 12.2,
    "crop_mask_area_ha": 9.84,
    "crop_mask_coverage_pct": 90.2,
    "crop_mask_geometry_count": 1
  },
  "series": [
    {
      "date": "2024-07-11",
      "period": "2024-07-01/2024-07-11",
      "valid_pixel_count": 812,
      "cloud_pct": 3.8,
      "quality": "good",
      "indices": {
        "ndvi": {
          "mean": 0.61,
          "median": 0.63,
          "p10": 0.49,
          "p90": 0.72,
          "std": 0.04,
          "ema": 0.59,
          "anomaly_z": -1.4
        },
        "ndmi": {
          "mean": 0.18,
          "median": 0.19,
          "p10": 0.08,
          "p90": 0.29,
          "std": 0.03,
          "ema": 0.16,
          "anomaly_z": -2.1
        }
      },
      "mask_counts": {
        "valid": 812,
        "cloud": 31,
        "shadow": 12,
        "snow": 0,
        "outside_aoi": 418,
        "non_crop": 96
      }
    }
  ],
  "risk_signal": {
    "water_stress_score": 78,
    "trigger_candidate": true,
    "trigger_reason": "ndmi_ema_below_0.15_for_2_periods",
    "confidence": 0.82,
    "critical_periods": [
      {
        "start": "2024-07-01",
        "end": "2024-07-20",
        "severity": "high"
      }
    ]
  },
  "provenance": {
    "algorithm_version": "orbitrisk.ndmi_ema_threshold.v0",
    "processing_version": "orbitrisk.sentinel2_l2a_p10d.v0",
    "provider": "sentinel-hub",
    "collection": "sentinel-2-l2a",
    "processing_crs": "auto-utm",
    "resolution_m": 10,
    "input_hash": "sha256-risk-input",
    "cache_key": "sha256-cache-key-or-null",
    "mask_mode": "vector_crop_mask",
    "crop_mask_hash": "sha256-crop-mask-or-null"
  }
}
```

## Async Quote Jobs

Submit a job:

```http
POST /v1/risk/quote/jobs?max_items=80&use_cache=true
X-API-Key: dev-orbitrisk-key
Content-Type: application/json
```

The request body is the same `RiskRequest` used by `/v1/risk/quote/live`.

Submission response:

```json
{
  "job_id": "6fd4cfd3f8d5484ba2450da7da7e8c4a",
  "request_id": "quote_2026_000123",
  "status": "queued",
  "status_url": "/v1/risk/quote/jobs/6fd4cfd3f8d5484ba2450da7da7e8c4a",
  "result_url": "/v1/risk/quote/jobs/6fd4cfd3f8d5484ba2450da7da7e8c4a/result"
}
```

Status response:

```json
{
  "job_id": "6fd4cfd3f8d5484ba2450da7da7e8c4a",
  "request_id": "quote_2026_000123",
  "status": "completed",
  "created_at": "2026-04-28T08:30:00Z",
  "updated_at": "2026-04-28T08:31:14Z",
  "status_url": "/v1/risk/quote/jobs/6fd4cfd3f8d5484ba2450da7da7e8c4a",
  "result_url": "/v1/risk/quote/jobs/6fd4cfd3f8d5484ba2450da7da7e8c4a/result",
  "error": null
}
```

Job states:

- `queued`: accepted by the API, not yet running.
- `running`: live provider request is executing.
- `completed`: result can be fetched from `result_url`.
- `failed`: provider or processing failure; `error` contains the captured message.

The current POC uses an in-memory job store. That is enough to validate the API shape,
but it is not durable across process restarts. M4 artifact storage and/or a durable queue
should replace it before a real pilot.

## Error Responses

Live endpoints return machine-readable error details for known failure classes:

```json
{
  "detail": {
    "error": {
      "code": "invalid_geometry",
      "message": "AOI geometry is invalid",
      "request_id": "quote_2026_000123",
      "retryable": false
    }
  }
}
```

Defined error codes:

| Code | Typical HTTP status | Retryable | Meaning |
| --- | ---: | --- | --- |
| `invalid_geometry` | 422 | false | AOI is not a valid Polygon/MultiPolygon after parsing. |
| `no_scenes` | 404 | false | Provider returned no Sentinel-2 scenes for the query. |
| `cloud_only_scenes` | 422 | true | Scenes exist, but all observations are cloud blocked. |
| `insufficient_pixels` | 422 | false | All observations are below `min_valid_pixels`. |
| `provider_failure` | 502 | true | Unexpected provider or processing failure. |
| `missing_api_key` | 401 | false | Missing `X-API-Key` header on a live endpoint. |
| `invalid_api_key` | 403 | false | API key is not in `ORBITRISK_API_KEYS`. |
| `rate_limited` | 429 | true | API key exceeded `ORBITRISK_RATE_LIMIT_PER_MINUTE`. |

## Quality Rules

- Reject observations below `min_valid_pixels`.
- Reject or down-rank observations below `min_clear_fraction`.
- Return mask counts with every observation.
- Accept public AOI and crop-mask CRS as explicit `EPSG:*` identifiers; reproject internally
  to the best local UTM CRS.
- Avoid comparing time points unless the raster grid, transform, and resolution are fixed.

## POST `/v2/risk/quote/live`

Use the same API key, rate limits and spatial input as V1. This synchronous
endpoint analyzes a single NDMI season. Supply a required `target` inside
`date_range` with the same end date. Choose one calendar year for the target
and up to ten prior years. The source season's starting month/day must be no
later than the target's. Indices default to NDMI alone. Use P1M or P1D–P366D.
The first day of date_range anchors the buckets. Changing it can shift periods.

Start the server with `ORBITRISK_ENV=local uvicorn orbitrisk.api.main:app`. With the configured
API key in ORBITRISK_API_KEY, run this from the checkout root to query Béziers.

```bash
python - <<'PY' | curl -fsS -H "X-API-Key: $ORBITRISK_API_KEY" \
  -H 'Content-Type: application/json' --data-binary @- \
  'http://127.0.0.1:8000/v2/risk/quote/live?max_items=40&use_cache=false'
import json
from pathlib import Path
p = json.loads(Path("demo/mga_pilot_2022/requests/worst_failure_request.json").read_text())
p.update(indices=["ndmi"], target={"start": "2022-07-01", "end": "2022-08-31"})
print(json.dumps(p))
PY
```

The response wraps a target-only `quote`. It includes `expected_period_count`,
`missing_periods` (no selected scene), `unusable_periods` (selected but rejected
or lacking NDMI), and `episodes`. Empty buckets reduce confidence. No target
observations yields HTTP 404. Cloud-only and insufficient-pixel errors use 422.
Treat a failed quote as unavailable.

Each episode reports the count of target observations with historical support,
their minimum percentile and whether it is at most 0.25. Null indicates insufficient
history. The baseline uses at least three eligible earlier observations within
20 calendar days of the seasonal date, bounded by the requested history length.
Confidence is a coverage-weighted quality score, not a probability of loss.
An episode is a threshold crossing, not an insurance decision.

Cache entries include the target, full request parameters, provider, item budget
and the V2 method identifier. Disable cache to refresh a changing source catalog.

## POST `/v2/cadastre/compare`

See [fixed-area coverage changes](CADASTRE_CHANGES.md#api) for inputs, formats and coverage rules.

## GET `/v2/cadastre/history`

Requires X-API-Key and the [built pilot graph](OBJECT_HISTORY.md).
Example query `?commune=33281&layer=batiments&edition=2020-01-01&ordinal=599`.
Layer accepts batiments or parcelles. The positive ordinal is local to
the selected release. Return type is application/geo+json.

The FeatureCollection includes method, layer, editions and events. WGS84
features include release, ordinal, entity_id, source_id, source_url, sha256,
edition, commune, quality, area_m2 and previous_event / next_event references.
The requested feature has anchor=true. Filter linked=true for family members.
Unconfirmed alternatives are included with linked=false. Event IDs are local
to a run. Each event includes kind, reason, iou, gain_m2, loss_m2 and candidate
pairs keyed by [release, ordinal] with before_fraction, after_fraction,
distance_m and same_source_id. Metrics can be null for missing counterparts.
Unknown anchors return 404, missing graph or conflicting catalog 409,
invalid inputs 422 and unavailable spatial storage 503.

## GET `/v2/catalog` and `/v2/catalog/{key}/features`

Both endpoints require X-API-Key and the [catalog schema](CATALOG.md).
Use inclusive ISO dates in start and end. The inventory returns a datasets
array filtered by interval overlap and optional exact topic, territory and
kind (vector or measurement). Keys identify individual releases.

The second endpoint returns a GeoJSON FeatureCollection with dataset
metadata and next_after. Set after to that ordinal for the next page,
keeping filters unchanged. A null cursor ends the result. Limit defaults
to 500 and accepts 1 through 5,000. For example, request
`/v2/catalog/dataset-1/features?bbox=-1,44,0,46&limit=5` if that key exists.
The optional WGS84 box is west,south,east,north without antimeridian
crossing. Intersections return whole geometries. Quarantined cadastral
geometries are omitted, so the declared record count can exceed results.

For measurements the date range filters individual observations.
Vector geometry is returned for overlapping editions. Original attributes
are nested in properties.source. Missing datasets return 404, invalid
filters 422, unavailable storage 503 and query timeouts 504.

## GET `/v2/catalog/{key}/coverage`

Authenticated as above. Returns bbox in WGS84 west, south, east, north
order (null for no usable geometry) and dates as a sorted array of distinct
observation dates. Vector snapshots have an empty dates array and use the
edition interval in the inventory. Monthly weather observations are keyed
to the first day of their month. Coverage is for the whole dataset.
A date in this list can still lack observations at a particular station.

## POST `/v2/catalog/{key}/series` and GET `/v2/catalog/{key}/raster/{day}`

Both routes use X-API-Key. The series route accepts an optional WGS84
polygonal GeoJSON Feature as its body and optional inclusive start, end
and site query parameters. Its response contains dataset metadata, a sites
dictionary, the selected site and a series array. Each series has cadence,
missing, slope and points with date, value, count and anomaly. Nulls denote
missing data or an unavailable statistic. The site key all selects a
raster mean. Invalid periods or vector datasets return 422, unknown sites
or empty selections 404 and more than 100,000 observations 413.

For raster datasets the coverage route also returns minimum and maximum
across the whole stack. Its dates include all-masked frames. The raster
route returns the original image/tiff by ISO date or 404. See the
[method and limits](TIME_SERIES.md).

## POST `/v2/catalog/{key}/spatial`

Requires X-API-Key. For example, append
`?start=2016&split=2020&end=2025` to a measurement or annual grid endpoint.
Optional secondary and boundaries query parameters take catalog keys.
Use distinct indicator topics of the same kind and territory, and a
contours_communaux vector release from the same territory. An optional
WGS84 polygonal GeoJSON Feature in the request body restricts the analysis.

The response is a GeoJSON FeatureCollection with source metadata, a site
summary, optional association pairs, outlier limits and counts of outside
and ambiguous assignments. Properties include status, used, total, before,
after, delta, rank and unusual. Empty and incomplete records have null
changes. A null correlation indicates insufficient or constant pairs.
Invalid periods or incompatible datasets return 422, unknown indicator
keys 404 and more than 100,000 observations per source in the selected
years 413. See [spatial methods](SPATIAL_STATISTICS.md).

## Dated detection scenes

The authenticated catalog routes below use the dataset key returned by
the catalog. Missing runs and unknown blocks return HTTP 404.

- `GET /v2/catalog/{key}/scenes` returns a GeoJSON FeatureCollection with
  all candidate boxes, including low scores, and a `scenes` array with
  block footprints, dimensions, edition, image and training fingerprints,
  model version, threshold and evaluation counts. Empty detections retain
  their scenes. Each feature's `box` gives left, top, width and height in
  pixels from the top left. Geometry uses WGS84 longitude and latitude.
- `GET /v2/catalog/{key}/scenes/{block}` returns the matching PNG image
  with private caching for one hour.

[Review notes](DETECTION.md) exist only in the browser and its exports.

## Candidate tracking

Authenticated `GET /v2/catalog/{earlier}/tracks/{later}?threshold=0.75`
accepts two chronological detection dataset keys and a score cutoff from
0.40 through 1. Unknown runs return 404. Invalid chronology, invalid cutoff
or lack of any compatible block returns 422.

The response is a GeoJSON FeatureCollection with dataset keys, years,
threshold, method, matching and search radii in metres, paired scene
metadata, excluded blocks and counts by nonempty category. Each feature
uses the first above-threshold candidate box in chronological dataset
order as its anchor. Properties contain block, status (persistent,
appeared, disappeared or uncertain), reasons, pair distance when available
and the original before and after feature arrays. IDs are local to the
comparison. See [matching rules and limits](TRACKING.md).

## Municipal pool surveys

All routes require the catalog API key. Under `/v2/catalog/surveys` use

- `GET` on the base path for available municipalities, analysis summaries
  and local worker availability.
- `GET /plan/{code}` for block and tile estimates over the default two years.
- `GET /{id}` for the immutable result, year pairs, common footprint and digest.
- `GET /{id}/photos/{track_id}` for an aligned PNG from cached tiles.
  Missing tracks return 404 and unavailable source imagery returns 409.
- `GET /job` for current or last in-process progress. An empty object means
  no job has run in this process.
- `POST /job/{code}` to start one default survey (202), or
  `DELETE /job/{code}` to request cancellation at a block boundary.
  Both require loopback and explicit local worker enablement (403 otherwise).
  An occupied worker or mismatched cancellation request returns 409.

See [municipal surveys](MUNICIPAL_SURVEYS.md) for shared coverage and limits.

## Optional crop review

`GET /v2/catalog/surveys/{id}` may also return `review_model` when local
scores match this survey fingerprint. It contains the classifier and
training identifiers, threshold and a `scores` mapping from track ID to
two chronological presence scores. The original `result` remains unchanged.
[Annotation files and evaluation](POOL_REVIEWS.md) are handled separately.

## Territory changes

Authenticated `GET /v2/phenomena` lists the available towns, annual
classification years, building editions and object survey pairs.
`POST /v2/phenomena` takes a Gironde code, topic, start and end years.

```json
{"code":"33281","topic":"vegetation","start":2017,"end":2023}
```

Topics are `water`, `trees`, `vegetation`, `built`, `buildings`, `solar_panel`
and `pool`. An optional polygonal GeoJSON Feature named `area` is supported
for the first five. Object comparisons select the most recent matching
municipal survey. Photo pairs remain available via the survey photo route.
The GeoJSON response contains change features and metadata for sources,
common and excluded area, series, gain and loss. See the [measurement
rules](PHENOMENA.md) for units and interpretation. Unknown towns return
404, missing survey pairs or cadastral editions return 409, and invalid
periods or missing comparable pixels return 422.
