# Phase 4 — Interactive cadastral explorer

## Open the pilot

On the configured pilot Mac, double-click `OrbitRisk.command` in Finder.
If the local server is already running, open [the map](http://127.0.0.1:8000/map/).
Keep the launcher window open while working. The app binds to loopback only.

1. Choose Mérignac or Saint-Julien-Beychevelle in the header.
2. Drag the two handles to select two real editions. Arrow keys move a focused handle.
3. Switch between the earlier outline, the changes and the later outline.
   Diagonal green and coral marks show gains and losses. Grey marks show
   excluded coverage. Click a change for its area and use the panel arrows
   to visit others, starting with the largest.
4. Choose Bâtiments or Parcelles. Select one date and click an outline to
   reuse that exact footprint across the comparison. Click the X beside the
   selection to restore the full municipality. A building number is an ordinal
   within one edition. It is not a permanent building ID.
5. Choose Dessiner une zone, place at least three vertices, then click Terminer
   or the first vertex. Only the part shared by both dates enters the totals.
6. Open Sources et méthode for the four archive links. Export downloads the
   complete comparison as GeoJSON or a one-row summary as CSV. Layer visibility
   changes the display only.

The right panel measures the entire selected municipality or fixed polygon.
Panning alone never changes the study area. A parcel split can leave coverage
unchanged. A missing footprint in a later edition cannot establish demolition.
The two dates are cadastral editions. The IGN plan and aerial layer are current
context, not historical imagery. Selecting Cadastre seul hides the external
basemap. IGN tile requests reveal the viewed tile coordinates to the provider.
The local API processes drawings and spatial measurements.

See [object history](OBJECT_HISTORY.md) to follow successive versions and branches.

Use **Catalogue** to [browse sources, overlay weather stations and download samples](CATALOG.md).

Use **Catalogue → Détections IA** to [review pool candidates](DETECTION.md).
Use **Catalogue → Piscines par commune** for [municipal surveys](MUNICIPAL_SURVEYS.md).
Run the optional detection setup, the three municipal examples and the [review experiment](POOL_REVIEWS.md) before the full browser test suite.

Use **Évolutions** for the [multi-theme explorer](PHENOMENA.md). Prepare its annual maps and solar examples for the full browser tests.

## Install from a checkout

Set up the [pilot database](CADASTRE.md) and [boundary releases](CADASTRE_CHANGES.md).
Use the same libpq environment for the preparation command and Uvicorn.
Use a recent Node installation (tested on Node 25), npm and a WebGL2 browser.

```bash
(cd web && npm ci && npm run build)
python -m orbitrisk.cadastre init
python -m orbitrisk.cadastre.lineage
python -m orbitrisk.catalog examples/catalog_vignes.json
python -m orbitrisk.catalog.sync
python -m orbitrisk.catalog.raster
python scripts/prepare_map.py
ORBITRISK_ENV=local uvicorn orbitrisk.api.main:app --host 127.0.0.1 --port 8000
```

Build before starting Uvicorn. The FastAPI application serves the compiled
frontend from web/dist if present. Python-only installations still work.
The optional preparation script populates 24 whole-municipality results
for the two layers, two municipalities and six date pairs. Cache keys include
the algorithm, parameters and release metadata including source fingerprints.
Custom shapes always run against PostGIS. The pilot expects immutable imports.
Clear the map cache if correcting database geometry in place.

For local development the browser tries the existing public development key
on localhost only. A configured key can be entered via Aide and stays in the
current browser tab. Keep the demo private. Set separate credentials and
implement user authentication before hosting publicly.

## API and verification

GET /v2/cadastre/features takes commune, edition, layer, west, south, east
and north. It returns full GeoJSON features intersecting the WGS84 viewport.
The endpoint requires an API key. It rejects ambiguous releases and oversized
requests. The map limits outline fetching to zoom 13.8 or higher. At most
5,000 features are returned per request. Zoom further for denser areas.
For comparisons see [the coverage contract](CADASTRE_CHANGES.md#api).

The browser tests require a running local pilot with all releases and Chrome.
Run `cd web && npm test` from the project root. They exercise the real API,
map selections, drawing, both exports, municipality and date switches and a
mobile viewport. Run the Python suite with the dedicated test database.
