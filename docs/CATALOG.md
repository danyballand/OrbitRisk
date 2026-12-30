# Phase 6 — Spatial data catalog

Open **Catalogue** in [the local map](http://127.0.0.1:8000/map/).
Select a topic, territory or year to narrow the inventory. Expand
**Provenance** for the source terms, dataset key and SHA-256 digest.
GeoJSON downloads from this panel contain up to 500 records per dataset.
Use the API to page through larger datasets. Year filters select entire
datasets whose declared intervals overlap the year. They do not prove
that measurements exist for that year.

## Install

Use the spatial extra and the same PostGIS environment as the
[interactive explorer](MAP.md). Initialize the cadastral schema even on
a database without cadastral imports. From the repository root run

```sh
python -m orbitrisk.cadastre init
python -m orbitrisk.catalog examples/catalog_vignes.json
```

With no arguments the second command only initializes the catalog.
The database view reads existing cadastral releases in place, including
future imports. The pilot has 24 cadastral releases and one sample of ten
RPG vineyard polygons. The 2023 interval represents a vintage at year
resolution. The sample gives no information about the rest of France.
The original RPG source note points to IGN terms. Check reuse rights
before redistribution.

## Synchronize the pilot

After initialization run the following command using the same database.
It fetches and validates the selected sources before committing any changes.

```sh
python -m orbitrisk.catalog.sync --department 33 --start 2016 --end 2025
```

These are also the defaults. Use `--source climate`, `--source boundaries` or `--source towns`
for a single connector. Synchronization is explicit. No scheduled job
or network access on opening the catalog is required. The climate connector
targets two-digit numeric departments with matching archives, from 1950
through completed calendar years. Only Gironde was verified online.

- [Météo-France monthly data](https://www.data.gouv.fr/datasets/donnees-climatologiques-de-base-mensuelles)
  are discovered through the data.gouv.fr index. Missing or overlapping
  archive periods abort the import. The pilot takes measured precipitation
  sums (RR in mm) and monthly averages of daily (minimum + maximum) / 2
  (TM in °C). It keeps quality code 1 and a daily count equal to the number
  of calendar days, independently for each metric. See the
  [field dictionary](https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/MENS/MENSQ_descriptif_champs.csv).
  Dates use the first of each month as its label. Each point includes station
  ID, name, field, quality and archive URL. A missing station-month is never
  filled. Coverage of the full period across stations does not imply a
  continuous record at each station. These measurements alone do not
  diagnose drought.
- The [administrative API](https://geo.api.gouv.fr/decoupage-administratif/communes)
  supplies municipal centers and [fixed comparison boundaries](SPATIAL_STATISTICS.md). The edition is the UTC retrieval date.
  It is a current snapshot, with no reconstruction of past boundaries.

Connectors hash normalized metadata and sorted observations. Repeating
the same input reuses the dataset. Corrections, different periods or a
different municipal snapshot date create independent revisions.
The initial Gironde sync returned 3,411 rainfall measurements at 38 stations,
2,700 temperature measurements at 29 stations and 534 municipal centers.
Counts may vary as upstream records are revised.

## Compare layers

Choose **Catalogue**, filter by topic, then **Superposer**. Repeat to add
more layers. Each new layer frames its extent. Use the target icon to
return to a layer, and **Couches** to collapse the legend. Select dates
independently for each measurement series and click a station to read
the overlapping values, dates and units. The initial selection uses the
latest available date. The year filter in the catalog selects datasets only.
The side panel and bottom timeline still control cadastral comparisons.

Small datasets load in full for the chosen date (up to 5,000 measurements
in a dataset or 600 vector features). Larger layers load by viewport,
with a zoom prompt above 5,000 visible features. All layers are read-only.
The catalog and overlays use local data. External IGN basemaps retain
the [existing map privacy considerations](MAP.md).

## Bring another source

Create a JSON manifest next to the files and run
`python -m orbitrisk.catalog path/to/manifest.json`. All files in the call
are imported within a single transaction. Input paths are relative to each
manifest and read locally. The HTTP API is read-only. Use trusted manifests.

- **Objects** use kind `vector` and omit unit. See the [vineyard manifest](../examples/catalog_vignes.json).
  Use one manifest per snapshot, for example a pool inventory for each
  survey. Supply 2D WGS84 GeoJSON Feature or FeatureCollection files
  with geometry and an object of properties. Use longitude before latitude.
  Preserve a feature ID under the reserved property `_feature_id`.
  Objects are counted as supplied. No deduplication between overlapping
  inventories, pool detection, or cross-date identity matching is performed.
- **Point measurements** use kind `measurement` with a required unit.
  Use one indicator and unit per dataset. The following example is synthetic.

```json
{
  "topic": "precipitation",
  "title": "Synthetic daily rain sample",
  "kind": "measurement",
  "unit": "mm",
  "territory": "demo",
  "source": "Synthetic example",
  "license": "Example only",
  "source_url": "https://example.org/",
  "start_date": "2020-01-01",
  "end_date": "2022-12-31",
  "files": ["rain.csv"]
}
```

```csv
date,longitude,latitude,value
2020-03-01,1,44,0
2022-03-01,1,44,7.4
```

Missing dates remain absent. Never encode a missing reading as zero.
One observation per date and coordinate pair is supported. A rainfall
reading alone does not establish drought. Daily point data and snapshots
are supported here. See [time series and raster imports](TIME_SERIES.md) for analysis and dated GeoTIFFs.

Inputs are loaded into memory for this pilot. The SHA-256 key covers
normalized metadata and the ordered file digests. Identical reruns reuse
the same dataset. Changed content or metadata creates a separate entry.
Keep revisions separate when combining results. Cadastral digests refer
to the original archives. Database keys are local to the installation.
