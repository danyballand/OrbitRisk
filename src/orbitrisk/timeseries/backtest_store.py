"""Local cache of computed hindcasts. No fitted estimators or supplied files are executed."""

import gzip
import hashlib
import json
import zlib
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from orbitrisk.catalog import harvest
from orbitrisk.catalog import training as environment
from orbitrisk.timeseries import backtest, forecast, training

ROOT = Path("data/cache/backtests")
_lock = Lock()


def _key(options: backtest.Options) -> str:
    inputs = dict(
        schema=backtest.SCHEMA,
        training_schema=training.SCHEMA,
        forecast_schema=forecast.SCHEMA,
        environment=environment.load().version,
        harvest=harvest.load()[1],
        options=options.model_dump(),
        sklearn=version("scikit-learn"),
        numpy=version("numpy"),
    )
    return hashlib.sha256(forecast._json(inputs)).hexdigest()


def compute(options: backtest.Options) -> backtest.Data:
    """The API and the offline benchmark share bounded, atomic, versioned cache entries."""
    key = _key(options)
    path = ROOT / f"{key}.json.gz"
    with _lock:
        if path.is_file():
            try:
                entry = json.loads(gzip.decompress(path.read_bytes()))
                body = entry["report"]
                if (
                    entry["key"] == key
                    and entry["sha256"] == hashlib.sha256(forecast._json(body)).hexdigest()
                ):
                    return dict(body, version=entry["sha256"])
            except (OSError, EOFError, ValueError, KeyError, TypeError, zlib.error):
                pass
        result = backtest.evaluate(options, backtest.datasets(options))
        digest = hashlib.sha256(forecast._json(result)).hexdigest()
        content = forecast._json(dict(key=key, sha256=digest, report=result))
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            tmp.write(gzip.compress(content, compresslevel=5, mtime=0))
        Path(tmp.name).replace(path)
        return dict(json.loads(content)["report"], version=digest)


def report(options: backtest.Options) -> backtest.Data:
    """Harvest timing is attached after evaluation and cannot enter model inputs."""
    from datetime import date

    from orbitrisk.catalog import harvest_calendar

    result = compute(options)
    calendar = harvest_calendar.calendar(options.crop)
    timing = None
    if calendar and options.holdout in ("all", calendar["region"]):
        codes = backtest.REGIONS[calendar["region"]]
        records = []
        addresses = {(r["year"], r["department"]) for r in result["horizons"][0]["rows"]}
        for record in calendar["records"]:
            year = record["year"]
            present = [code for code in codes if (year, code) in addresses]
            if present:
                end = date.fromisoformat(record["date"])
                records.append(
                    dict(
                        **record,
                        departments=present,
                        days={str(m): (end - date(year, m, 1)).days for m in backtest.MONTHS},
                    )
                )
        if records:
            timing = {**calendar, "records": records}
    result["calendar"] = timing
    result["version"] = hashlib.sha256(forecast._json(result)).hexdigest()
    return result


def bundle(result: backtest.Data) -> bytes:
    """Export the exact paired observations, single-year losses, coverage and fold metadata."""
    from io import BytesIO
    from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

    meta = {k: v for k, v in result.items() if k not in ("horizons", "excluded", "folds")}
    meta["horizons"] = [{k: v for k, v in h.items() if k != "rows"} for h in result["horizons"]]
    calendar = result["calendar"]
    leads = (
        {(r["year"], code): r["days"] for r in calendar["records"] for code in r["departments"]}
        if calendar
        else {}
    )
    predictions = []
    scores = []
    calibration = []
    for h in result["horizons"]:
        month = h["month"]
        for row in h["rows"]:
            days = leads.get((row["year"], row["department"]), {}).get(str(month))
            predictions.append(
                dict(
                    **{
                        k: row[k]
                        for k in ("id", "department", "year", "as_of", "observed_through", "actual")
                    },
                    **row["predictions"],
                    outside="|".join(row["outside"]),
                    small_area=row["small_area"],
                    days_to_regional_mid_harvest=days,
                )
            )
        for period, group in {"all": h["scores"], **h["annual"]}.items():
            for method in forecast.METHODS:
                scores.append(dict(month=month, period=period, model=method, **group[method]))
        for method in forecast.METHODS:
            for entry in h["calibration"].get(method, []):
                calibration.append(dict(month=month, model=method, **entry))
    skipped = [
        dict(
            id=r["id"],
            year=r["year"],
            department=r["department"],
            month=m,
            reasons="|".join(reasons),
        )
        for r in result["excluded"]
        for m, reasons in r["reasons"].items()
    ]
    options = result["options"]
    # Include sources used to filter coverage, even when absent from the model.
    source_options = training.Options(
        crop=options["crop"], features="all" if options["match_features"] else options["features"]
    )
    sources = training.build(source_options)["sources"]
    out = BytesIO()
    with ZipFile(out, "w") as archive:

        def save(name: str, content: bytes) -> None:
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)

        save("manifest.json", forecast._json(meta))
        save("sources.json", forecast._json(sources))
        save("predictions.csv", training._csv(list(predictions[0]), predictions))
        save("scores.csv", training._csv(list(scores[0]), scores))
        save(
            "folds.csv",
            training._csv(
                [
                    "year",
                    "month",
                    "cutoff",
                    "first_year",
                    "last_year",
                    "train_n",
                    "held_out",
                    "embargoed",
                    "late",
                    "unknown_blocked",
                    "unknown_included",
                    "unpaired",
                    "test_n",
                    "paired_n",
                    "error",
                    "train_sha256",
                    "model_sha256",
                ],
                result["folds"],
            ),
        )
        save(
            "excluded.csv", training._csv(["id", "department", "year", "month", "reasons"], skipped)
        )
        if calibration:
            save(
                "calibration.csv",
                training._csv(
                    [
                        "month",
                        "model",
                        "lower",
                        "upper",
                        "n",
                        "positives",
                        "mean_prediction",
                        "observed_rate",
                    ],
                    calibration,
                ),
            )
    return out.getvalue()
