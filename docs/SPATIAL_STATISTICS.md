# Phase 8 — Spatial comparisons

Open [the local map](http://127.0.0.1:8000/map/), then choose **Catalogue**
and **Comparer les territoires**. Select the indicator, geography and years.
The split year belongs to the first period. The second begins the next year.
The default Gironde pilot compares 2016–2020 with 2021–2025.

- The summary uses the complete sites in the source territory or selected
  area with equal weight per site. The initial geography is a station or
  raster cell. Choose **Communes** to group observations by fixed boundaries.
- Blue means an increase, orange a decrease. The scale is symmetric about
  zero and its range follows the displayed results. Only observed locations
  and their assigned polygons are colored. This map never interpolates.
- Select a feature or a ranked row to inspect the two means and coverage.
  Invert the order to find the biggest declines. Filter the list by coverage
  or atypical changes. The rank always counts from the largest increase.
- For a custom comparison draw or select a polygon on the main map first,
  then enable **Zone sélectionnée**. A station or cell is included if its
  center is covered by that polygon. The municipal map shows intersecting
  municipalities with their original outlines and only the selected sites.
- Choose a second indicator for the scatter plot. The GeoJSON export retains
  all results, including excluded areas, paired changes, thresholds, selected
  years and the source fingerprints. List searches only affect display.

## Setup

Follow [catalog setup](CATALOG.md) and [time series setup](TIME_SERIES.md).
The default sync now fetches municipal polygons as well as centers and
climate. To upgrade a configured phase 7 installation, use the same libpq
environment as the API and run these commands from the repository root.

```sh
python -m orbitrisk.catalog.sync --source boundaries --department 33
(cd web && npm ci && npm run build)
```

Restart the local API after upgrading. The [administrative API](https://geo.api.gouv.fr/decoupage-administratif/communes)
supplies the contours. Their edition is the retrieval date. The same
geometry is used on both sides of the comparison. The map does not
reconstruct historical municipal boundaries.

## Rules and scope

The pilot handles measurements and annual raster grids. It does not derive
object appearances from vector snapshots. For measurements the site key
is the station identifier or the exact point coordinates. A site with
a location change or a missing year within the requested years is excluded
from both means. The denominator counts sites with at least one observation
during the requested interval. Zero is a valid observation.

MENSQ precipitation uses twelve monthly totals per year. Temperature uses
twelve monthly averages weighted by month length. Generic daily measurements
use annual averages with all calendar days required. Raster comparisons
require a single frame per year on the same calendar date. Missing frames
or masked pixels make the corresponding series incomplete.

Each comparable unit receives the second mean minus the first, in the
original unit. A municipal value is an equal-weight average of complete
site records inside its polygon. Shared-boundary matches and unassigned
centers are counted separately and excluded from municipal totals. The
overall summary still uses all eligible sites in the analysis area.
This does not estimate an area-weighted climate field.

An unusual change falls outside the inclusive quartiles extended by
1.5 times the interquartile range. This descriptive flag requires at
least eight comparable units and a positive interquartile range.
It is sensitive to the area and period selected.

Pearson correlation uses paired changes across complete sites with the
same identifier and exact geometry in both datasets. It stays at site
level even in the municipal view. It requires three or more pairs and
nonconstant changes in both indicators. The coefficient is exploratory.
Shared weather patterns can make neighboring stations statistically
dependent. No causal inference or significance test is provided.

## Initial Gironde verification

The initial 2016–2025 archive contains 38 rainfall stations. Thirteen
provide complete observations. Their mean annual precipitation changes
from 919.54 to 867.37 mm. The station differences range from −130.90 mm
at Sauternes to +71.80 mm at Cap-Ferret. Only ten stations also have
complete temperature histories at the same locations. Their paired
changes yield r ≈ −0.169. Of 534 municipal polygons, 13 contain complete
stations, 23 contain only incomplete histories and 498 have no assigned
rainfall station. Updates to records and boundaries can change these counts.
