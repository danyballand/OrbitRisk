# Phase 2 — PostGIS pilot

## Local checkout on the pilot Mac

Run from the repository root. The helper starts the private PostgreSQL 17
cluster if needed. No TCP listener or login service is enabled.

```bash
./scripts/cadastre-local inventory
./scripts/cadastre-local coverage --commune 33423 \
  data/rpg/rpg_2023_vineyard_candidates/fr_rpg23_medoc_01_crop_mask.geojson
```

The local installation, database and Unix socket live under
`~/Library/Application Support/OrbitRisk`, outside the synced checkout.
To stop this cluster after use, run

```bash
base="$HOME/Library/Application Support/OrbitRisk"
"$base/Postgres.app/Contents/Versions/17/bin/pg_ctl" -D "$base/pg17" stop
```

## Portable setup

Use Python 3.11+, PostgreSQL with PostGIS and a dedicated empty database.
Set PGHOST, PGPORT, PGUSER and authentication through libpq as appropriate.
On a fresh development server with database creation rights, run

```bash
pip install -e ".[dev,spatial]"
export PGDATABASE=orbitrisk
createdb orbitrisk
psql -X -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION IF NOT EXISTS postgis'
python -m orbitrisk.cadastre init
python scripts/fetch_cadastre.py
python -m orbitrisk.cadastre load --commune 33423 --layer batiments \
  --edition 2020-01-01 --edition 2022-01-01
python -m orbitrisk.cadastre load
python -m orbitrisk.cadastre inventory
```

Use a separate empty test database. Integration tests roll back their changes
and refuse a database that already contains the orbitrisk schema.

```bash
createdb orbitrisk_test
psql -X -d orbitrisk_test -c 'CREATE EXTENSION IF NOT EXISTS postgis'
ORBITRISK_TEST_DB=orbitrisk_test pytest
```

## Import contract

Each archive in the [pilot manifest](../examples/cadastre_pilot.json) has a
digest, edition, layer, commune and expected raw count. The fetcher checks the
digest before publishing a file locally. When a publisher revises a file,
preserve the old archive and use a separate root and manifest for the new
revision. The loader accepts both --root and --manifest.

Each release is a single transaction. PostgreSQL COPY stages the original
GeoJSON features as JSONB. The immutable archive preserves exact input bytes.
A count or commune mismatch aborts that release. A repeated import checks the
stored count. A new checksum creates a separate release. Use release IDs for
queries within a database and source plus layer, commune, edition and digest
across databases. Never sum different revisions of one edition.

The loader accepts the pilot's WGS84 polygon features in metropolitan France.
It transforms to Lambert-93, repairs invalid polygons with ST_MakeValid, keeps
polygonal parts and verifies the result. Unusable shapes remain queryable with
a null geometry and a reason. The original feature and row ordinal are retained.
The GiST index supports spatial queries. Numeric source IDs alone cannot
establish continuity between editions. Object matching is a later milestone.

## Pilot checks

| Check | Result |
|---|---:|
| Archives verified and imported twice | 16 |
| Rows after both passes | 260,348 |
| Valid without intervention | 260,336 |
| Repaired after self-intersection | 12 |
| Quarantined | 0 |

All repairs concern Mérignac, with three building records and nine cadastral
parcel records across editions. Geometric validity does not establish that a
repair matches the real boundary. Inspect before relying on small differences.

```sql
SELECT r.commune, r.edition, r.layer, f.ordinal, f.quality, f.reason
FROM orbitrisk.feature_version f
JOIN orbitrisk.source_release r ON r.id = f.release_id
WHERE f.quality <> 'valid'
ORDER BY r.commune, r.edition, r.layer, f.ordinal;

SELECT r.id, r.edition, round(ST_Area(ST_Union(f.geom))::numeric, 2) AS built_m2
FROM orbitrisk.feature_version f
JOIN orbitrisk.source_release r ON r.id = f.release_id
WHERE r.commune = '33423' AND r.layer = 'batiments'
GROUP BY r.id ORDER BY r.edition;
```

Saint-Julien-Beychevelle has 193,267.01 m² of mapped building coverage in
2020 and 192,226.57 m² in 2022, 2024 and 2025. The 1,040.44 m² difference
alone cannot establish demolition. The fixed Médoc RPG mask intersects 20
cadastral polygons per edition, 15 with at least 100 m² overlap. Their clipped
union covers 739,263.89 m². Coverage reports null area when nothing intersects.
Confirm source coverage before interpreting this as zero.

Source — DGFiP / Cadastre Etalab, January 2020, January 2022, January 2024
and December 2025. Crop mask from ASP / IGN RPG 2023.
See the [source inventory](SOURCE_INVENTORY.md) for attribution and limits.
