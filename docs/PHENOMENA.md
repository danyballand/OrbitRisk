# Phase 13 — Changes across five observation themes

Open [OrbitRisk](http://127.0.0.1:8000/map/) and press **Évolutions** in the
top bar. Choose a phenomenon, municipality and two years. Check the displayed
municipality when switching themes. The selector falls back to the first
available municipality when the former selection lacks data. To use a drawn
area, draw it on the main map first and toggle **Zone sélectionnée** in the
same town. Object detections are available at municipality level only.

The chart uses the full common coverage. Legend buttons isolate categories
on the map. Green indicates gains, red indicates losses and grey identifies
excluded pixels or rejected detections. Click a candidate for its dated
photo pair. CSV exports the series in the base unit. GeoJSON exports all
change geometries, including filtered categories, and measurement metadata.

## Inputs and interpretation

| Indicator | Editions | Pilot coverage | Measurement |
|---|---|---|---|
| Vegetation, trees, water and developed areas | 2017–2023 annually | 534 Gironde municipalities | 10 m classified cells |
| Building footprints | 2020, 2022, 2024, 2025 | Mérignac and Saint-Julien-Beychevelle | Cadastral footprint differences |
| Rooftop solar candidates | 2021 and 2024 | Dardenac, Madirac, Sainte-Foy-la-Grande, Tarnès | Visually reviewed candidate groups |
| Pool candidates | 2021 and 2024 | Same four and Castelmoron-d’Albret | Original municipal model |

The [Impact Observatory annual land cover product](https://planetarycomputer.microsoft.com/dataset/group/io-land-cover)
uses Sentinel-2 and is distributed under CC BY 4.0. The v02 pipeline reads
30T and 31T from Microsoft Planetary Computer, samples by nearest neighbor
onto EPSG:32630 and fills missing eastern cells from 31T. The municipality
boundary comes from the fixed [administrative snapshot](SPATIAL_STATISTICS.md).
Each pixel whose center lies inside the analysis area counts for 100 m².
Missing, cloud and unknown classes at any year in the selected interval
exclude that cell throughout, including from the endpoint difference.

Water uses class 1 and includes rivers. Tree cover uses 2. Vegetation includes
2, 4, 5 and 11 (trees, flooded vegetation, crops and rangeland). These
overlap and should not be added together. Developed area uses class 7,
a proxy for built land. It does not measure total impervious area or legal
land artificialization. Classification variability, season and resolution
limit interpretation of small changes. For Mérignac from 2017 to 2023,
the classified vegetation area went from 1,434.86 to 1,272.85 ha. The net
change of −162.01 ha includes 36.26 ha gained and 198.27 ha lost.

[Building changes](CADASTRE_CHANGES.md) reuse exact DGFiP release dates
and shared outline coverage. A mapped gain can represent an extension or a
revision. It does not establish a construction date. [Pools](MUNICIPAL_SURVEYS.md)
use the initial model. The [second opinion](POOL_REVIEWS.md) stays separate.

## Solar pilot

The experimental classifier learns from 17 positive clicks on three
[IGN BD ORTHO](https://www.data.gouv.fr/datasets/bd-ortho-r) mosaics
(Licence Ouverte 2.0) in Madirac and Tarnès. Coordinates in
[solar_centers.json](../examples/solar_centers.json) refer to a 960 × 960
display of the six-tile core, excluding the halo. Several clicks can describe
the same array. The RGB model uses the shared candidate extraction and
[matching rules](TRACKING.md), with a 0.60 candidate threshold.

All 43 proposed locations were visually assessed at both dates. Roof shadows
and dark materials produced many false alerts. The [review files](../examples/solar_reviews/)
apply only when both the survey digest and track IDs match. Reviewed runs
count only probable sites. Both years absent means rejected, either unknown
means uncertain. Raw statuses remain in the features. Other runs display raw
candidates with an explicit warning.

| Town | Probable 2021 | Probable 2024 | Uncertain pairs | Rejected pairs |
|---|---:|---:|---:|---:|
| Dardenac | 1 | 1 | 0 | 4 |
| Sainte-Foy-la-Grande | 0 | 1 | 1 | 11 |
| Madirac | 3 | 3 | 4 | 3 |
| Tarnès | 5 | 6 | 1 | 8 |

Two towns overlap training. Sites missed on both dates were never reviewed.
The results describe a shortlist, with no field verification, no municipality-wide
recall estimate and no estimate of module count or installed power.

## Reproduction

From an existing [map checkout](MAP.md) with the vision and spatial extras,
the public IGN cache, PostGIS and Gironde boundaries configured, run

```bash
python -m orbitrisk.detection.landcover
python -m orbitrisk.detection.survey --target solar_panel --threshold 0.60 33148 33402 33263 33524
(cd web && npm ci && npm run build)
```

Restart the local API after the build. Processed rasters, their source
manifests and imagery remain local. The annual command checks existing
fingerprints. Run from a checkout with the same imagery, boundary version
and scikit-learn version (1.8.0 for the pilot) to reproduce the reviewed
solar results. A different survey needs its own visual checks.
