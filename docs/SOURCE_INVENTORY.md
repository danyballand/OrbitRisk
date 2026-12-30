# Data inventory for the Gironde pilot

The repository's MIT license covers the software. Keep source credits with
derived maps, exports and reports. The source links below document the terms
and access methods checked for this pilot.

| Source and role | Edition and coverage | Reuse and attribution |
|---|---|---|
| [RPG](https://www.data.gouv.fr/datasets/rpg) via IGN Géoplateforme | 2023 vineyard polygons in Gironde and Hérault. The tracked AOIs add 20 m around the original crop masks. | Licence Ouverte 2.0. Credit ASP / IGN, RPG 2023, and identify buffering or clipping. |
| [Sentinel-2 L2A](https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a) via Microsoft Planetary Computer | June–August 2019–2022, sampled at up to 40 STAC items per parcel across four seasons. The target is July–August 2022. | [Copernicus notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). For these derived results use “Contains modified Copernicus Sentinel data 2019–2022”. [Service terms](https://planetarycomputer.microsoft.com/terms) also govern access. Never persist signed URLs as source identifiers. |
| [Cadastre Etalab](https://cadastre.data.gouv.fr/datasets/cadastre-etalab) derived from [PCI](https://www.data.gouv.fr/datasets/plan-cadastral-informatise) | Gironde, buildings and cadastral parcels. The four releases are listed below. | Licence Ouverte 2.0. Attribute DGFiP, Cadastre Etalab and the edition date. |
| [BD ORTHO](https://www.data.gouv.fr/datasets/bd-ortho-r) | Candidate visual check only. No local imagery imported. Verify acquisition dates and local product metadata before use. | Licence Ouverte 2.0 for the listed dataset. Credit IGN, product and vintage. Check individual historical imagery separately. |

The pilot applies a 2023 agricultural footprint retrospectively. It cannot
establish crop boundaries or land use in 2022. The [RPG specification](https://geoservices.ign.fr/sites/default/files/2023-11/SE_RPG_1.pdf)
documents a break in parcel identifiers at the 2022 edition. Treat cadastral
and agricultural parcels as separate objects. Sentinel-2 B11 is native 20 m,
even when resampled to a 10 m grid. Use vector or aerial evidence for buildings.

## Verified raw feature counts

The [release manifest](../examples/cadastre_pilot.json) pins the URL and SHA-256
of each compressed GeoJSON archive. Counts include invalid geometries and are
measured before any repair, deduplication or projection.

| Edition | Saint-Julien-Beychevelle (33423) buildings | Parcels | Mérignac (33281) buildings | Parcels |
|---|---:|---:|---:|---:|
| 2020-01-01 | 1,302 | 2,839 | 35,982 | 23,673 |
| 2022-01-01 | 1,298 | 2,842 | 36,423 | 24,472 |
| 2024-01-01 | 1,298 | 2,848 | 36,410 | 25,144 |
| 2025-12-01 | 1,298 | 2,855 | 36,177 | 25,487 |

These 260,348 records include repeated representations across editions.
A change in count alone cannot identify physical construction or demolition.
Raw archives stay outside Git. A changed digest requires review, even if a
publisher only recompressed the same features.
