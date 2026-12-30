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
no imagery download. V1 validation, cache keys and archived reports remain unchanged.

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

## V2 engine integration

The [seasonal endpoint](API_CONTRACT.md#post-v2riskquotelive) accepts an explicit
target window and uses a separate algorithm and cache version. It selects scenes
inside that window before compositing. Rejected observations remain visible, while
empty buckets contribute zero to confidence. Historical comparisons use only
usable observations from prior years. The API reports historical support within
each episode. Do not equate a threshold crossing with a validated loss.

To rerun the live pilot, use the commands below from the repository root.
Expect network access to Planetary Computer and a changing STAC catalog.
Use a fresh output directory for each run. A failed request leaves earlier files
intact. Retry individual failures in the same directory with the parcel option.

```bash
python scripts/check_seasonal_pilot.py --output reports/run-01
python scripts/check_seasonal_pilot.py --output reports/run-01 --parcel FR_RPG23_BEZIERS_01
```

Source descriptions, editions and reuse terms are in the [inventory](SOURCE_INVENTORY.md).
Independent control seasons are still needed to estimate false positives.

## Phase 1 verification

All ten archived composite series matched the dates and NDMI means in the
tracked pilot reports for July–August 2022. After clearing legacy smoothing and
baseline fields, the engine reproduced the offline episode bounds in all ten
cases. The archived series include rejected observations omitted from the
report's NDMI rows. They are local verification inputs and are not distributed.

| Parcel suffix | Missing buckets | Unusable buckets | Lowest percentile during episode | Fresh scene check |
|---|---:|---:|---:|---|
| BORDEAUX_RIGHT_BANK_01 | 0 | 1 | 0 | Yes |
| BORDEAUX_RIGHT_BANK_02 | 0 | 1 | 0 | Yes |
| MEDOC_01 | 1 | 2 | 0 | No |
| MEDOC_02 | 0 | 2 | 0 | No |
| SAUTERNES_01 | 0 | 2 | 0 | No |
| PIC_SAINT_LOUP_01 | 1 | 0 | 0.10 | Yes |
| PIC_SAINT_LOUP_02 | 1 | 1 | 0 | Yes |
| MINERVOIS_01 | 1 | 0 | 0.25 | Yes |
| MINERVOIS_02 | 1 | 0 | 0.556 | No |
| BEZIERS_01 | 1 | 0 | No episode | Yes |

All six successful fresh checks agreed on the presence or absence of a trigger.
Planetary Computer returned timeouts or unavailable-service responses during
the remaining requests. Eight of nine triggered parcels also reached the
0.25 percentile criterion within an episode. This is a diagnostic on a known
drought season, not a measure of accuracy. Every parcel has at least one gap
or unusable bucket out of seven.

Contains modified Copernicus Sentinel data 2019–2022. Vineyard outlines from
ASP / IGN, RPG 2023.
