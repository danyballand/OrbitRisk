# Phase 3 — Compare mapped coverage

![Saint-Julien-Beychevelle, 2020 and 2022](images/saint-julien-2020-2022.svg)

## Pilot results

| Municipality | Building editions | Gain (m²) | Loss (m²) | Net (m²) |
|---|---|---:|---:|---:|
| Saint-Julien-Beychevelle | Jan 2020 to Jan 2022 | 0 | 1,040.44 | −1,040.44 |
| Saint-Julien-Beychevelle | Jan 2022 to Jan 2024 | 0 | 0 | 0 |
| Saint-Julien-Beychevelle | Jan 2024 to Dec 2025 | 0 | 0 | 0 |
| Mérignac | Jan 2020 to Dec 2025 | 195,352.53 | 90,296.45 | +105,056.08 |

In Saint-Julien the 2020 building records at ordinals 615, 619, 622 and 627
have no equal footprint in 2022. Two adjoin. Dissolving the footprints gives
three losses of 486.62, 278.53 and 275.29 m² near 45.1444 N, 0.7400 W.
No gains offset the losses. The two later intervals are stable controls.

Mérignac has 2,307 distinct difference polygons. A 5 m² display filter keeps
1,657. The filter demonstrates sensitivity to small differences and has no
effect on totals. There is no calibrated physical tolerance. A shift in an
outline may produce both gains and losses. No individual object matching or
physical construction or demolition is inferred.

Source — DGFiP / Cadastre Etalab, Licence Ouverte 2.0. Use the exact edition
dates from the output metadata. The map uses the 2022 parcel outlines.

## Setup

Follow [the spatial setup](CADASTRE.md). For an existing phase 2 database
run the following commands to add dated boundaries. Phase 2's 16 releases
remain intact. Eight municipal outlines come from the same
[Etalab archives](https://cadastre.data.gouv.fr/data/etalab-cadastre/).

```bash
python scripts/fetch_cadastre.py
python -m orbitrisk.cadastre init
python -m orbitrisk.cadastre load --manifest examples/cadastre_boundaries.json
python -m orbitrisk.cadastre compare --commune 33423 --before 2020-01-01 \
  --after 2022-01-01 --output reports/phase3/saint-julien-2020-2022
```

On the pilot Mac, replace `python -m orbitrisk.cadastre` with
`./scripts/cadastre-local`. Use `--area path/to/feature.geojson` for one
WGS84 polygon or multipolygon feature. Use `--layer parcelles` for parcel
coverage. Dissolving parcel boundaries makes internal subdivisions invisible.
The command writes a GeoJSON FeatureCollection and a one-row CSV. Use a
different output prefix for each filter setting.

## API

Run `./scripts/cadastre-local serve` on the pilot Mac, or start Uvicorn with
the PostGIS environment configured. Send an API key from the configured set.

```bash
curl -fsS -H "X-API-Key: $ORBITRISK_API_KEY" -H 'Content-Type: application/json' \
  -d '{"commune":"33423","layer":"batiments","before":"2020-01-01","after":"2022-01-01"}' \
  'http://127.0.0.1:8000/v2/cadastre/compare?format=geojson' -o changes.geojson
```

Use `format=csv` for the summary. Optional JSON fields are `area` (the feature
itself) and `min_area_m2` (default zero). Exact dates are required. Invalid
input returns 422. Missing or competing releases, quarantine, and no shared
coverage return 409. A database outage returns 503 and query timeout 504.

## Measurement rules

Municipal boundaries approximate coverage. They cannot detect undocumented
gaps inside a release. With no custom area, the requested area is the union
of the two boundaries. Only their intersection inside the requested area
contributes to the comparison. The remainder is exported as excluded polygons.
Within that shared area, a loaded layer with no local intersections contributes
zero. An absent release never implies zero.

PostGIS uses EPSG:2154. For each date it dissolves overlapping shapes before
clipping to the common area. Gain is the later footprint minus the earlier one.
Loss is the reverse difference. The engine checks gain minus loss against the
change in total coverage before display filtering. All measurements use unrounded
areas. Output geometry uses WGS84. Properties contain kind and area_m2.
Metadata retains the measurement method, dates, source digests, repair counts,
requested and compared areas, excluded area and hidden polygon count.
