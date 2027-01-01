"""Export the five calendar replays, case-level histories and standalone comparison."""

import argparse
import json
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import harvest, phenology
from orbitrisk.catalog.signals import csv_table
from orbitrisk.timeseries.phenology import random_range, with_budget
from orbitrisk.timeseries.phenology_models import METHODS, YEARS


def comparison(data: phenology.Data, campaigns: list[phenology.Data]) -> phenology.Data:
    """Pair monthly scores with counts of unique harvests flagged by that date."""
    months: phenology.Data = {}
    for summary in data["summary"]:
        month = summary["month"]
        scopes = {"all": summary["scores"], "recent": summary["recent"], **summary["annual"]}
        periods = {}
        for key, stats in scopes.items():
            cases = [
                c
                for c in campaigns
                if (
                    key == "all" or key == str(c["year"]) or (key == "recent" and c["year"] >= 2022)
                )
                and c["first_available"] <= f"{c['year']}-{month:02d}-01"
            ]
            methods = {}
            for method in stats["methods"]:
                hits = [
                    c["actual"]
                    for c in cases
                    if c[f"first_{method}"]
                    and c[f"first_{method}"] <= f"{c['year']}-{month:02d}-01"
                ]
                methods[method] = dict(selected=len(hits), tp=sum(hits))
            periods[key] = dict(
                scores=stats,
                cumulative=dict(
                    n=len(cases), positives=sum(c["actual"] for c in cases), methods=methods
                ),
            )
        months[month] = periods
    return months


def totals(reports: phenology.Data, percent: int) -> list[phenology.Data]:
    """Compare equally sized lists per crop-year, then pool their detection counts."""
    rows = []
    for month, scopes in next(iter(reports.values())).items():
        for key in scopes:
            years = [y for y in YEARS if key in ("all", str(y)) or (key == "recent" and y >= 2022)]
            parts = [c[month][str(y)]["scores"] for c in reports.values() for y in years]
            groups = [(s["n"], s["positives"], s["methods"]["base"]["selected"]) for s in parts]
            low, high = random_range(groups)
            for method in METHODS:
                metrics = [s["methods"][method] for s in parts]
                rows.append(
                    dict(
                        percent=percent,
                        month=month,
                        scope=key,
                        method=method,
                        n=sum(s["n"] for s in parts),
                        positives=sum(s["positives"] for s in parts),
                        selected=sum(m["selected"] for m in metrics),
                        tp=sum(m["tp"] for m in metrics),
                        fp=sum(m["fp"] for m in metrics),
                        expected=sum(m["expected"] for m in metrics),
                        random_low=low,
                        random_high=high,
                    )
                )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase32"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    scores: list[phenology.Data] = []
    campaigns: list[phenology.Data] = []
    reports: phenology.Data = {percent: {} for percent in (5, 10, 20)}
    for crop in get_args(harvest.Crop):
        data = phenology.report(crop)
        destination = out / f"phenology-{crop}.zip"
        destination.write_bytes(phenology.bundle(crop))
        print(destination, data["version"][:10], flush=True)
        cases = phenology.campaigns(data)
        reports[10][crop] = comparison(data, cases)
        for percent in (5, 20):
            alternative = with_budget(data, percent)
            reports[percent][crop] = comparison(alternative, phenology.campaigns(alternative))
        campaigns.extend(cases)
        scores.extend(phenology.scores(data))
    (out / "campaigns.csv").write_bytes(csv_table(campaigns))
    (out / "scores.csv").write_bytes(csv_table(scores))
    template = Path(__file__).with_name("phenology_report.html").read_text(encoding="utf-8")
    budgets = [r for percent, by_crop in reports.items() for r in totals(by_crop, percent)]
    (out / "budgets.csv").write_bytes(csv_table(budgets))
    intervals = {
        f"{r['percent']}-{r['month']}-{r['scope']}": [r["random_low"], r["random_high"]]
        for r in budgets
        if r["method"] == "base"
    }
    payload = json.dumps(
        dict(reports=reports, intervals=intervals), allow_nan=False, separators=(",", ":")
    )
    page = template.replace("__PHENOLOGY_DATA__", payload.replace("<", r"\u003c"))
    (out / "bilan.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
