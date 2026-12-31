# Phase 10 — Tracking pool candidates across two editions

Prepare the [detection pilot](DETECTION.md), rebuild the web app and restart
the API. Open [the map](http://127.0.0.1:8000/map/) and choose **Catalogue →
Détections IA → Comparer les années**. This uses the score threshold selected
in the single-photo view. Select a sector and click a category to narrow the
list. Click that category again to clear it. Both photos zoom together.
A dashed outline projects the other year's box onto a photo without a
detection at that location. Check shadows, covers and registration before
recording a verdict.

**Plausible**, **Écarté** and **À revoir** are local notes about an association,
separate from single-image reviews. Click again to clear a note. Notes are
keyed by both dataset hashes, algorithm version and score threshold. Filtering
and notes leave the source observations unchanged. The GeoJSON export retains
all compared sectors, categories, original candidate boxes, source metadata
and association notes, even when the list is filtered.

## Matching decisions

The API compares two editions in chronological order. Each block needs the
same footprint, dimensions, model method, training fingerprint and scikit-learn
version. Missing or incompatible blocks are excluded. An empty detection list
on a covered photo is valid. Compare only images with equivalent coverage.

Within a block, connect candidates of the same class across dates when
WGS84 geodesic center distance is at most 6 m. Retain each connected group
with at least one score reaching the selected cutoff. Each candidate belongs
to at most one group. Candidate numbers can change across editions.

- A unique pair within 3 m is a persistence candidate.
- A single detection suggests an appearance or disappearance.
- An alternative below the cutoff, multiple possible links, a separation
  above 3 m, an edge flag or a center within 6 m of the boundary makes the
  whole group uncertain. The wider search radius helps catch shifted boxes.
  These tolerances were chosen for the pilot and require validation elsewhere.

## Mérignac pilot at 0.75

Four sectors with 27 detections in 2021 and 35 in 2024 yield 43 groups.
The following check uses the phase 9 visual annotations. For each group,
look for a marked center within 3 m of its anchor in each edition.

| Automated group | Groups | Marked both years | Only 2021 | Only 2024 | Neither |
|---|---:|---:|---:|---:|---:|
| Persistent | 18 | 15 | 1 | 1 | 1 |
| Possible appearance | 13 | 0 | 0 | 11 | 2 |
| Possible disappearance | 7 | 0 | 4 | 0 | 3 |
| Uncertain | 5 | 1 | 1 | 3 | 0 |

Reproduce from the checkout with the same database environment as the API.
Substitute the earlier and later keys printed by the detection pipeline.

```bash
python -m orbitrisk.detection.audit dataset-15 dataset-14
```

The check measures local agreement with annotations on the same images.
It does not establish identity, account for sites missed in both editions,
or verify construction or demolition. In particular three disappearance
alerts have no nearby visual marks in either year. Inspect individual cases
before using these counts. This pilot covers two editions of four small
areas. Extending to larger territories will require spatial indexing,
cross-block reconciliation and independent validation.
