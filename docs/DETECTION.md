# Phase 9 — Pool detection on dated aerial imagery

Open the [map](http://127.0.0.1:8000/map/) and choose **Catalogue → Détections IA**.
Select one of four sectors in Mérignac. Switch between 2021 and 2024 at the
same location, zoom into a candidate and hide its outline to inspect the photo.
The imagery comes from [IGN BD ORTHO](https://www.data.gouv.fr/datasets/bd-ortho-r)
under Licence Ouverte 2.0. Dates identify editions. Exact flight dates are unknown.

The slider filters candidates by score. The main catalog overlay includes
all candidates and may sit on a basemap from another year. For verification
use the dated photo in the dialog. **Probable**, **Écarté** and **Incertain**
are browser-local notes specific to a dataset version. Click again to clear
a note. Export before clearing browser storage. GeoJSON includes all four
sectors for the selected year above or at the slider threshold, including
rejected candidates with their review. Notes leave model counts unchanged.

## Reproduce the pilot

From the checkout root, with the [PostGIS environment](CADASTRE.md) configured,
run the following before starting the [map server](MAP.md).

```bash
python -m pip install -e '.[spatial,vision]'
python -m orbitrisk.cadastre init
python -m orbitrisk.detection
```

The first run downloads 12 mosaics of 6 × 6 tiles from IGN Géoplateforme WMTS
(ORTHOIMAGERY.ORTHOPHOTOS2024 and 2021, PM zoom 19). Subsequent runs reuse
data/raw/orthophotos. Each mosaic is 1536 × 1536 pixels at about 21 cm on
the ground. The [annotations](../examples/pool_centers.json) use a 1024 × 1024
display grid, origin at top left. The loader checks georeferencing and decoded
RGB hashes. If imagery or decoding changes, inspect and revalidate the labels
before updating hashes. Photos stay outside Git. PostGIS stores PNGs and
candidate boxes. Identical runs reuse their catalog entries.

## Model and evaluation

A local Extra Trees classifier learns from 38 marked centers in four 2024
blocks, using small positive cores and sampled background away from the
marks. Inputs include RGB differences, local means and brightness variation
at two scales. Pixels are grouped in 2 × 2 cells. Connected regions at a
pixel score of 0.40 undergo closing and size and shape checks (5–160 m²).
The region score averages pixel scores and is uncalibrated. Bounding boxes
approximate location only. Edge flags indicate possible truncation.

Four other blocks were reserved for evaluation, repeated across both years.
The object cutoff was fixed at 0.75. Each visual reference can match at most
one prediction within 3 m between centers, and vice versa. Results below
use scikit-learn 1.8.0. The evaluation in the dialog stays at this cutoff.

| Edition | Visual references | Candidates | Matches | Unmatched candidates | Missed references | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2024 | 33 | 35 | 31 | 4 | 2 | 88.6% | 93.9% |
| 2021 | 27 | 27 | 22 | 5 | 5 | 81.5% | 81.5% |

These small, visually annotated samples lack field verification. Covers,
shadows, blue objects and image quality affect both labeling and detection.
The same objects may occur in both editions. Candidate IDs are local to
each run. Inferring construction or removal requires cross-year matching,
coverage checks and inspection of ambiguous pairs. The figures cannot be
extrapolated to the municipality or region.

## Run on a local image

```bash
python -m orbitrisk.detection --image data/raw/orthophotos/2024/homes.tif \
  --year 2024 --output candidates.geojson
```

This mode still fits the model from the four training blocks, downloading
them if absent. It writes all candidate boxes in WGS84 to a new file without
publishing to PostGIS. Use a north-up EPSG:3857 GeoTIFF with three RGB byte
bands, full coverage, square pixels, even dimensions of 64–2048 pixels and
ground sampling of 0.17–0.26 m. Validate on new imagery before using counts.

Use [cross-year tracking](TRACKING.md) to inspect changes between editions.
