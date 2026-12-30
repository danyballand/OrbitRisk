# Phase 5 — Object history

Open [the map](http://127.0.0.1:8000/map/), select an edition and click a
building or parcel. **Suivre cet objet** opens its family. Select a date
to compare it with the preceding edition. Blue means the displayed date,
dark dashes the earlier one and ochre an unconfirmed candidate. Use
**Suivre cette branche** to isolate a lineage through a split or merger.
**Toutes les branches** restores the whole family. Event areas always refer
to the whole transition group, even when only one branch is visible.
The GeoJSON download includes the complete family and flagged candidates.

The [fixed-area explorer](MAP.md) answers a separate question about coverage
within a constant footprint. A drawn study area has no cadastral identity.
The IGN backdrop shows current context. Use Cadastre seul to hide it.

## Build and reproduce

After loading all 24 immutable pilot releases, use the same libpq environment
as the API with the spatial extra installed.

```sh
python -m orbitrisk.cadastre init
python -m orbitrisk.cadastre.lineage
python scripts/check_lineage.py
```

The graph builder commits one transaction per layer. Its key consists of
the method version and the release set, including boundary masks. Repeating
a build reuses the result. Change the method version when changing decisions.
Incomplete, empty, quarantined or ambiguous imports block new builds.
Historical runs are retained. The API reads the current method and catalog.

## Annotated examples

Open **Historiques** in the header. Each entry starts with a Mérignac
ordinal in January 2020. These annotations describe the geometry through
January 2022 and are regression examples, without independent field evidence.

| Layer | Ordinal | Observation | Interpretation |
| --- | ---: | --- | --- |
| Building | 2 | 1,002.9 m² at all four dates, final ordinal 1 | Same footprint despite renumbering |
| Building | 1979 | 298.2 → 312.9 m², overlap 95.3% | Possible extension |
| Building | 599 | 610 and 637 together retain the full 1,751.67 m² | Split without coverage loss |
| Parcel | 21888 | 22622 and 22633 measure 84.4 and 27.1 m² | Both branches persist through 2025 |
| Building | 4561 | 4561 and 4650 become 4556, overlap 88.4% | Candidate merger near the cutoff |
| Building | 2028 | 2071 overlaps by 44.4% intersection over union | Insufficient evidence to continue |

## Method v1

Pool both municipalities within each layer for adjacent editions only.
An STRtree in Lambert-93 searches within 1.5 m. Keep a pair if at least
10% of the smaller shape overlaps, the source references agree, or centroid
distance is at most 1.5 m. Buildings lack a persistent source reference.
Compute connected components of this bipartite graph.

- Require common municipal coverage for all members. Otherwise mark unknown.
  Without a candidate in common coverage, report absence in the adjacent
  source. Small displacements or source corrections can still cause misses.
- For one pair, accept intersection over union (IoU) of at least 80%, or
  55% with at least 96% containment of one footprint, or 45% with the same
  source reference. The entity UUID continues only on accepted 1-to-1 links.
  Its seed uses the initial archive digest and ordinal.
- A total symmetric difference up to 0.01 m² counts as stable. Expansion or
  reduction requires the smaller change to be at most 5% of the larger one.
  Otherwise report reshaping.
- For one-to-many or many-to-one, require union IoU of at least 88%, each
  part at least 85% contained and summed part areas at most 101% of their
  union. Create new entities and retain parent/child links. Measure both
  differences on unions to avoid counting internal boundaries.
- Keep ambiguous and many-to-many components for review. Traversal stops
  at review and unknown events. Dates describe publications. Physical
  construction and demolition require independent evidence.

## Pilot checks

260,348 dated versions across January 2020, January 2022, January 2024
and December 2025. Counts below are transition groups, including stable
matches and absences. They are not counts of construction projects.

| Layer | Groups | Split | Merge | Review | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Buildings | 113,140 | 8 | 26 | 522 | 47 |
| Parcels | 81,695 | 883 | 16 | 108 | 47 |

The read-only check above reruns Saint-Julien-Beychevelle separately from
the Mérignac examples, masking parcel references before candidate search.
Of 8,526 groups, all 8,507 accepted one-to-one pairs had matching references.
16 splits and 3 review groups were excluded from that comparison.
Adjacent intervals reuse many of the same parcels. This is a consistency
check, not an independent accuracy estimate. Buildings, splits and mergers
still need separate human validation. No manual decisions are saved yet.
