"""One crop per experiment. Harvest measurements never enter the design matrix."""

import calendar
import csv
import hashlib
import io
import json
import math
from collections import Counter
from datetime import date
from typing import Any, Literal
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from pydantic import BaseModel, ConfigDict, Field

from orbitrisk.catalog import harvest
from orbitrisk.catalog import training as catalog

Data = dict[str, Any]
SPLITS = ("train", "validation", "test")
PACKS = {
    "weather": ("weather",),
    "satellite": ("weather", "ndvi"),
    "site": ("weather", "soil", "terrain"),
    "all": ("weather", "ndvi", "soil", "terrain"),
}
MIN_COVERAGE = 70
MIN_SAMPLES = 10
SCHEMA = 1
COLUMNS = {
    "weather": (
        ("temp_c", "Température moyenne", "°C"),
        ("rain_mm", "Précipitations cumulées", "mm"),
        ("deficit_mm", "Déficit hydrique cumulé", "mm"),
        ("solar_kwh_m2_day", "Rayonnement moyen", "kWh/m²/j"),
        ("temp_last_c", "Température du dernier mois", "°C"),
        ("rain_last_mm", "Pluie du dernier mois", "mm"),
    ),
    "ndvi": (
        ("ndvi", "NDVI estimé du dernier mois", ""),
        ("ndvi_delta", "Variation mensuelle du NDVI", ""),
    ),
    "soil": (
        ("ph", "pH", ""),
        ("clay_pct", "Argile", "%"),
        ("sand_pct", "Sable", "%"),
        ("silt_pct", "Limon", "%"),
        ("soc_g_kg", "Carbone organique", "g/kg"),
    ),
    "terrain": (
        ("elevation_m", "Altitude moyenne de surface", "m"),
        ("slope_deg", "Pente moyenne", "°"),
        ("exposure_pct", "Part exposée au sud", "%"),
    ),
}
REASONS = {
    "yield": "Rendement indisponible",
    "reference": "Référence sur cinq ans absente ou nulle",
    "weather": "Météo incomplète",
    "ndvi": "Végétation insuffisamment observée",
    "soil": "Sol insuffisamment couvert",
    "terrain": "Relief insuffisamment couvert",
}
LIMITS = (
    "Étude rétrospective. Les mois correspondent à la période observée. La disponibilité "
    "historique des éditions révisées à la date simulée reste inconnue. La date peut être "
    "postérieure au début de la récolte. Les moyennes portent sur le département entier, "
    "sans masque de culture. Le sol et le relief sont fixes."
)


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    crop: harvest.Crop = "wine"
    as_of: int = Field(default=7, ge=4, le=8)
    test_from: int = Field(default=2023, ge=2019, le=2025)
    target: Literal["yield_ha", "change_pct", "drop_10"] = "yield_ha"
    features: Literal["all", "weather", "satellite", "site"] = "all"


def _outcomes(r: harvest.Observation, history: dict[tuple[str, int], float]) -> Data:
    values = [history.get((r.department, y)) for y in range(r.year - 5, r.year)]
    previous = [v for v in values if v is not None]
    reference = math.fsum(previous) / 5 if len(previous) == 5 else None
    observed = r.yield_ha
    change = drop = None
    if observed is not None and reference:
        change = 100 * (observed / reference - 1)
        # Compare absolute yields to avoid -9.999999999999998 for a 10% drop.
        limit = 0.9 * reference
        drop = int(observed <= limit or math.isclose(observed, limit, rel_tol=1e-12))
    return dict(
        area=r.area,
        production=r.production,
        yield_ha=observed,
        reference=reference,
        change_pct=change,
        drop_10=drop,
    )


def _valid(group: str, record: Data) -> bool:
    return (
        (record["coverage"] or 0) >= MIN_COVERAGE
        and (group == "weather" or record["samples"] >= MIN_SAMPLES)
        and all(record[k] is not None for k in catalog.FIELDS[group])
    )


def _values(group: str, series: list[Data]) -> tuple[float, ...]:
    last = series[-1]
    if group == "weather":
        days = [calendar.monthrange(m["year"], m["month"])[1] for m in series]

        def mean(key: str) -> float:
            return math.fsum(m[key] * n for m, n in zip(series, days, strict=True)) / sum(days)

        return (
            mean("temp"),
            math.fsum(m["rain"] for m in series),
            math.fsum(m["deficit"] for m in series),
            mean("solar"),
            last["temp"],
            last["rain"],
        )
    if group == "ndvi":
        return last["ndvi"], last["delta"]
    return tuple(last[k] for k in catalog.FIELDS[group])


def _row(
    r: harvest.Observation,
    options: Options,
    archive: catalog.Archive,
    outcomes: Data,
) -> Data:
    code, year = r.department, r.year
    end = options.as_of - 2
    periods = {
        "weather": [(code, year, m) for m in range(1, end + 1)],
        "ndvi": [(code, year, m) for m in (end - 1, end)],
        "soil": [(code, 0, 0)],
        "terrain": [(code, 0, 0)],
    }
    reasons = []
    if outcomes["yield_ha"] is None:
        reasons.append("yield")
    if options.target != "yield_ha" and not outcomes["reference"]:
        reasons.append("reference")
    x: dict[str, float | None] = {}
    coverage = {}
    samples = {}
    for group in PACKS[options.features]:
        series = [archive.tables[group][key] for key in periods[group]]
        coverage[group] = (
            min(m["coverage"] for m in series)
            if all(m["coverage"] is not None for m in series)
            else None
        )
        if group != "weather":
            samples[group] = min(m["samples"] for m in series)
        complete = all(_valid(group, m) for m in series)
        if group == "ndvi":
            pair = series[-1]
            pct = pair["pair_coverage"]
            previous = coverage[group]
            coverage[group] = (
                min(previous, pct) if previous is not None and pct is not None else None
            )
            samples[group] = min(samples[group], pair["pair_samples"])
            complete = (
                complete
                and pair["delta"] is not None
                and (coverage[group] or 0) >= MIN_COVERAGE
                and samples[group] >= MIN_SAMPLES
            )
        if complete:
            for (key, _, _), v in zip(COLUMNS[group], _values(group, series), strict=True):
                x[key] = round(v, 6)
        else:
            reasons.append(group)
            x.update({key: None for key, _, _ in COLUMNS[group]})
    split = "train"
    if year >= options.test_from:
        split = "test"
    elif year == options.test_from - 1:
        split = "validation"
    return dict(
        id=f"{r.crop}-{code}-{year}",
        department=code,
        year=year,
        as_of=date(year, options.as_of, 1).isoformat(),
        observed_through=date(year, end, calendar.monthrange(year, end)[1]).isoformat(),
        split=split,
        eligible=not reasons,
        reasons=reasons,
        coverage=coverage,
        samples=samples,
        x=x,
        y=outcomes[options.target],
        outcomes=outcomes,
        harvest_source=r.source,
    )


def build(options: Options) -> Data:
    data, harvest_hash = harvest.load()
    archive = catalog.load()
    records = sorted(
        (r for r in data.records if r.crop == options.crop),
        key=lambda r: (r.year, r.department),
    )
    if not records:
        raise ValueError("Aucune récolte pour cette culture.")
    history = {(r.department, r.year): v for r in records if (v := r.yield_ha) is not None}
    rows = [_row(r, options, archive, _outcomes(r, history)) for r in records]
    test_date = date(options.test_from, options.as_of, 1)
    late_notices = 0
    for row in rows:
        notice = data.sources[row["harvest_source"]].published
        area = row["outcomes"]["area"]
        row["small_area"] = area is not None and 0 < area < 10
        row["notice"] = notice.isoformat() if notice else None
        if row["eligible"] and row["split"] != "test" and notice and notice > test_date:
            late_notices += 1
    groups = PACKS[options.features]
    fields = [
        dict(key=key, label=label, unit=unit, group=g)
        for g in groups
        for key, label, unit in COLUMNS[g]
    ]
    issues = Counter(reason for row in rows for reason in row["reasons"])
    counts = {s: sum(r["eligible"] and r["split"] == s for r in rows) for s in SPLITS}
    eligible = sum(counts.values())
    counts.update(total=len(rows), eligible=eligible, excluded=len(rows) - eligible)
    volume = "hl" if options.crop == "wine" else "t"
    unit = volume + "/ha"
    spec = dict(
        schema=SCHEMA,
        options=options.model_dump(),
        harvest_sha256=harvest_hash,
        environment_sha256=archive.version,
        features=fields,
        policy=dict(
            min_coverage_pct=MIN_COVERAGE,
            min_samples_except_weather=MIN_SAMPLES,
            gap_months=1,
            weather="Janvier à M−2 inclus, moyennes pondérées par jour.",
            ndvi="M−2 et variation sur centres communs entre M−2 et M−3, estimées via GIBS.",
            reference="Moyenne des cinq rendements départementaux de N−5 à N−1.",
            change_pct="100 × (rendement / référence − 1).",
            drop_10="1 si rendement ≤ 90 % de la référence, 0 sinon.",
            split="Validation sur la seule année avant le test. Apprentissage en amont.",
        ),
    )
    version = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    sources = {k: archive.sources[k] for k in ("boundaries", *groups)}
    sources["harvest"] = {
        key: data.sources[key].model_dump(mode="json")
        for key in sorted({r.source for r in records})
    }
    return dict(
        **spec,
        version=version,
        crop_label=harvest.LABELS[options.crop],
        years=sorted({r.year for r in records}),
        counts=counts,
        reasons=dict(issues),
        reason_labels=REASONS,
        yield_unit=unit,
        production_unit=volume,
        target_unit={"yield_ha": unit, "change_pct": "%", "drop_10": "0/1"}[options.target],
        limitations=LIMITS,
        diagnostics=dict(
            late_notices_before_test_split=late_notices,
            small_areas=sum(r["eligible"] and r["small_area"] for r in rows),
            verified_historical_availability=False,
        ),
        sources=sources,
        rows=rows,
    )


def _csv(keys: list[str], rows: list[Data]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=keys, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def bundle(dataset: Data) -> bytes:
    """Keep row order identical across the three files for each partition."""
    target = dataset["options"]["target"]
    features = [f["key"] for f in dataset["features"]]
    index_keys = ["id", "department", "year", "as_of", "observed_through"]
    rows = dataset["rows"]
    audit = [
        {
            **{key: r[key] for key in index_keys},
            "split": r["split"],
            "eligible": int(r["eligible"]),
            "reasons": "|".join(r["reasons"]),
            **{k + "_coverage_pct": v for k, v in r["coverage"].items()},
            **{k + "_samples": v for k, v in r["samples"].items()},
            **r["outcomes"],
            "harvest_source": r["harvest_source"],
            "harvest_notice": r["notice"],
            "area_under_10_ha": int(r["small_area"]),
        }
        for r in rows
    ]
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:

        def save(path: str, raw: bytes) -> None:
            archive.writestr(ZipInfo(path), raw, compress_type=ZIP_DEFLATED)

        manifest = {k: v for k, v in dataset.items() if k not in ("sources", "rows")}
        for name, doc in (("manifest", manifest), ("sources", dataset["sources"])):
            save(
                name + ".json",
                json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False).encode(),
            )
        save("audit.csv", _csv(list(audit[0]), audit))
        for split in SPLITS:
            subset = [r for r in rows if r["eligible"] and r["split"] == split]
            save(f"{split}/index.csv", _csv(index_keys, subset))
            save(f"{split}/X.csv", _csv(features, [r["x"] for r in subset]))
            save(f"{split}/y.csv", _csv([target], [{target: r["y"]} for r in subset]))
    return out.getvalue()
