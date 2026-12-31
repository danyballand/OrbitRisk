# Phase 14 — Soil drought and land cover

Open [Évolutions](http://127.0.0.1:8000/map/) and select **Climat et sécheresse**.
The default decade is 2016–2025. Pick any two distinct years from 1991 to 2025
and click a month for the soil water estimate, threshold, rain and temperature.
The annual CSV includes surface areas in hectares. The monthly CSV includes
the anomaly from the calendar month mean and shortfall below the dry threshold.

## Reproduce the Gironde pilot

Use the [municipality and land cover setup](PHENOMENA.md). Import these points
individually from the repository root. Each call retrieves 35 years of daily
data. Check [service terms](https://open-meteo.com/en/terms) and
[weighted request limits](https://open-meteo.com/en/pricing) before importing.
The default endpoint is for non-commercial use. Space requests to respect quotas.

```sh
python -m orbitrisk.catalog.climate 44.75 -0.75
python -m orbitrisk.catalog.climate 44.75 -0.50
python -m orbitrisk.catalog.climate 44.75 -0.25
(cd web && npm ci && npm run build)
```

Restart the API. Local JSON files in data/processed/climate are ignored by
Git. They retain the request URL and raw response SHA-256, which can change
with provider timing metadata. The authenticated GET /v2/phenomena returns
eligible codes and climateYears. GET /v2/phenomena/climate?code=33281&start=2016&end=2025
returns annual and monthly data, provenance, reference years and statistics.
Requests run offline once the cache and PostGIS boundaries are ready.

## Interpretation

- [Open-Meteo](https://open-meteo.com/en/docs/historical-weather-api),
  modified Copernicus ERA5 data, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The grid point is obtained by rounding the municipality's PostGIS
  ST_PointOnSurface coordinates to 0.25°. There is no interpolation,
  elevation adjustment or substitution of an adjacent available cell.
  Many municipalities share the same regional climate signal.
- Use complete UTC days. Monthly and annual rain and reference ET₀ are
  sums. Temperature averages weight days equally. P minus ET₀ is a climatic
  balance. It omits runoff, irrigation and actual evapotranspiration.
- Multiply the three volumetric moisture fractions by layer thicknesses
  70, 210 and 720 mm and sum. Average over each month. The resulting soil
  stock can indicate potential plant stress. Groundwater, plant-available
  water, direct canopy stress and reservoir volume remain unmeasured.
- For each calendar month use the linear 20th percentile of 30 monthly
  stocks in 1991–2020. A strict shortfall counts as one dry month.
  Annual peak is the maximum monthly shortfall in mm. This descriptive
  threshold is a pilot choice. It does not define an official drought alert.
  A run across December and January contributes to both annual counts.
- Ordinary least squares slopes require five years. Pearson correlations
  pair dry month counts with contemporaneous [Impact Observatory](PHENOMENA.md)
  areas on a shared valid mask for available editions within 2017–2023.
  At least five matched years and two varying series are required.
  Short series, common trends and classification changes limit interpretation.
  No significance test or causal inference is implied.
