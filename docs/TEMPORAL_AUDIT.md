# Phase 1 — Seasonal continuity audit

The baseline is commit `3d1336f` on main. Its 96 tests passed before the change.
Run from the repository root after installing the development dependencies.

```bash
orbitrisk replay-2022
orbitrisk audit-time-2022
pytest -q tests/unit/test_window_signal.py
```

The replay reads the historical verdicts. The audit recomputes only the NDMI
trigger using the exported means in the two tracked batch reports. It requires
no imagery download. The live API, V1 validation, cache and reports remain unchanged.

| Metric | Historical | Windowed preview |
| --- | ---: | ---: |
| Parcels with a trigger | 10 | 9 |
| Accepted / ambiguous / rejected | 6 / 4 / 0 | not evaluated |

## Method

The preview uses the pilot's 10-day buckets anchored on 2019-06-01.
Only observations dated July 1 through August 31, 2022 are eligible.
The first bucket begins June 25, so its label can precede the target window.
A null bucket means there is no usable NDMI mean in the export. Missing scenes
and omitted measurements cannot be distinguished from these files alone.

Each continuous segment starts with its first mean. Subsequent EMA values use
alpha 0.35. A missing, rejected or non-finite value resets smoothing and the
run counter. Two adjacent buckets with EMA at or below 0.15 trigger an episode.
The preview retains poor-quality observations for comparison. Quality review
is a separate step. Episode bounds are observation dates.

For FR_RPG23_BEZIERS_01 the first two low means (July 1 and July 16) have an
empty bucket between them. The next EMA on July 26 is 0.1538. No pair qualifies.
The historical classification was ambiguous. This comparison does not establish
whether physical drought occurred.

## Before changing live results

- Rebuild complete observations, including periods without NDMI and rejected scenes.
- Check confidence and historical percentile support inside the target episode.
- Validate on independently documented control seasons. Version the method and
  cache keys before integrating the new calculation into a live endpoint.
- Record source release, coverage, license and attribution for the next ingestion
  work. The current inputs are the RPG 2023 masks, Sentinel-2 L2A via Planetary
  Computer and derived reports. Cadastre Etalab is planned for phase 2.
