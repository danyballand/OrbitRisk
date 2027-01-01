"""Reconstruct earlier scores with the target region excluded throughout.

Retain sums of squared errors separately by release date and campaign. This
lets the selector reproduce each issue-date comparison without storing copies
of the individual forecasts for every excluded region.
"""

from collections import defaultdict
from datetime import date
from math import fsum
from typing import Any

from orbitrisk.catalog import daily_signals, harvest, signals, soil_water
from orbitrisk.timeseries import alert_models, backtest, signal_features, signal_models

Data = dict[str, Any]
YEARS = range(2017, max(signal_models.YEARS) - 1)


def losses(rows: list[Data], notices: dict[tuple[str, int], str | None]) -> list[Data]:
    """Group only forecasts which become eligible for use on the same date."""
    groups: dict[tuple[str, bool], list[Data]] = defaultdict(list)
    for r in rows:
        code, year = r["department"], r["year"]
        dates = [notices.get((code, t)) for t in range(year - 5, year + 1)]
        last = max((d for d in dates if d), default="")
        if last:
            date.fromisoformat(last)
        groups[last, None in dates].append(r)
    result = []
    for (available, unknown), cases in sorted(groups.items()):
        errors = {
            f"{algo}.{method}": fsum(
                (r["predictions"][algo][method] - r["actual"]) ** 2 for r in cases
            )
            for algo, methods in cases[0]["predictions"].items()
            for method in methods
        }
        errors["frequency"] = fsum((r["frequency"] - r["actual"]) ** 2 for r in cases)
        result.append(
            dict(
                available_on=available or None,
                undated=unknown,
                n=len(cases),
                positives=sum(r["actual"] for r in cases),
                sse=errors,
            )
        )
    return result


def validate_sources(outer: Data, data: Data) -> None:
    if (
        daily_signals.load()["version"] != outer["daily_sha256"]
        or soil_water.load()["version"] != outer["water_sha256"]
        or alert_models._digest(data["sources"]) != outer["files"]["sources.json"]
    ):
        raise ValueError("Sources incompatibles avec Signaux.")
    for k in ("environment_sha256", "harvest_sha256"):
        if outer[k] != data[k]:
            raise ValueError(f"Versions de données incompatibles pour {k}.")


def evaluate_month(crop: harvest.Crop, month: int) -> Data:
    import sklearn

    outer = signals.report(crop)
    data = signal_features.dataset(crop, month)
    validate_sources(outer, data)
    if sklearn.__version__ != outer["sklearn_version"]:
        raise ValueError("Version de scikit-learn incompatible avec Signaux.")
    notices = alert_models._notices(data["rows"], month)
    history = []
    for panel in outer["panels"]:
        key = panel["key"]
        if panel["fields"] != signal_features.PANELS[key]:
            raise ValueError("Variables incompatibles avec Signaux.")
        regions = {r["region"] for p in panel["periods"] if p["month"] == month for r in p["rows"]}
        for region in sorted(regions):
            for year in YEARS:
                predictions, fold = signal_models.replay(
                    crop,
                    month,
                    data,
                    key,
                    region,
                    year,
                    validation=True,
                )
                held = set(backtest.REGIONS[region])
                if held.intersection(fold["train_departments"] + fold["test_departments"]):
                    raise ValueError("Région exclue présente en validation.")
                if any(y > year - 2 for y in fold["train_years"]):
                    raise ValueError("Année future en apprentissage.")
                history.append(
                    dict(
                        **fold,
                        validation_sha256=alert_models._digest(predictions),
                        groups=losses(predictions, notices),
                    )
                )
    return dict(crop=crop, month=month, version=outer["version"], history=history)
