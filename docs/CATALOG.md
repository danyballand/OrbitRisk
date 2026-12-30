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
are supported here. Raster ingestion and derived time series remain future work.

Inputs are loaded into memory for this pilot. The SHA-256 key covers
normalized metadata and the ordered file digests. Identical reruns reuse
the same dataset. Changed content or metadata creates a separate entry.
Keep revisions separate when combining results. Cadastral digests refer
to the original archives. Database keys are local to the installation.
