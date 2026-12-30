# 0006 — Versioned geographic observations

## Decision

Keep one FastAPI service and the existing Python package. Isolate historical
V1 calculations from seasonal V2 runs. Raster providers deliver observations.
Vector imports deliver dated representations. Both paths retain source metadata.
PostGIS is the next implementation milestone.

## Contracts and boundaries

- A [release manifest](../../src/orbitrisk/schemas/releases.py) identifies a
  provider, license and unique layer/commune/edition entries. Verify the archive
  digest before parsing. A corrected release gets a new immutable revision.
- Preserve the original feature and CRS. Validate before measuring. Retain the
  reason for every repair or quarantine. In metropolitan France use EPSG:2154
  for area and EPSG:4326 for GeoJSON exchange. Use GiST for spatial lookup.
- A fixed study area has a frozen geometry version. A tracked entity can have
  multiple feature versions and parent/child links. A crop polygon overlapping
  a cadastral parcel creates a spatial relation, never an identity by itself.
- An observation records acquisition time or interval, edition, ingestion time,
  quality, units and source revision. Missing values stay null. The analysis
  run records inputs, algorithm version, method parameters and output references.
- An event records two observation bounds, geometry deltas, source evidence and
  review status. Publication date does not determine the date of construction.

## Phase 2 acceptance

Start with buildings in commune 33423 for January 2020 and January 2022.
Load each archive twice. A repeated import must leave the same 1,302 and 1,298
raw records. Accepted plus quarantined must equal the input count. A failed
transaction leaves no partial edition. Test rollback and re-import before
loading the other fourteen archives. See the [inventory](../SOURCE_INVENTORY.md).
