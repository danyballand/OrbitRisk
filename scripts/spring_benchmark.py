"""Publish local, self-contained files from the packaged spring replay."""

import argparse
import base64
import json
from pathlib import Path
from typing import Any, get_args

from orbitrisk.catalog import dated, harvest, spring
from orbitrisk.catalog.signals import csv_table

Data = dict[str, Any]


def overlap(rows: list[Data]) -> list[Data]:
    """Pair verified outcomes with phase 34 after both sets of predictions have been made."""
    prior = {
        (s["code"], r["year"]): r
        for s in dated.report("wine")["sites"]
        for r in s["seasons"]
        if r["actual"] is not None and r["model"]
    }
    matches = []
    for r in rows:
        other = prior.get((r["department"], r["year"]))
        if (
            other is None
            or r["actual"] is None
            or r["panel"] != "satellite"
            or r["p_trajectory"] is None
        ):
            continue
        if r["actual"] != other["actual"]:
            raise ValueError("Étiquettes de rendement incompatibles.")
        matches.append(
            dict(
                department=r["department"],
                year=r["year"],
                actual=r["actual"],
                frequency_34=other["model"]["p_frequency"],
                single_34=other["model"]["p_single"],
                multi_34=other["model"]["p_multi"],
                frequency_35=r["p_frequency"],
                combined_35=r["p_combined"],
                trajectory_35=r["p_trajectory"],
            )
        )
    return matches


def pictures(site: Data, row: Data) -> list[Data]:
    """Display the first usable NDVI, keeping monthly means separate from that scene."""
    result = []
    for m in row["months"]:
        item = {k: v for k, v in m.items() if k != "shots"}
        shot = next((s for s in m["shots"] if s["usable"]), None)
        if shot:
            raw = spring.image("wine", site["code"], row["year"], m["month"], shot["half"], "ndvi")
            item.update(date=shot["date"], png=base64.b64encode(raw).decode("ascii"))
        result.append(item)
    return result


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    data = spring.report("wine")
    strict = spring.strict_report()
    forecasts = []
    scores = []
    for crop in get_args(harvest.Crop):
        report = spring.report(crop)
        (out / f"spring-{crop}.zip").write_bytes(spring.bundle(crop))
        forecasts.extend(spring.predictions(report))
        scores.extend(spring.scores(report))
    for name, rows in (
        ("predictions", forecasts),
        ("scores", scores),
        ("observations", spring.observations(data)),
        ("complete_rain_scores", spring.scores(strict)),
        ("complete_rain_predictions", spring.predictions(strict)),
        ("matched", overlap(spring.predictions(data))),
    ):
        (out / f"{name}.csv").write_bytes(csv_table(rows))

    alternate = {
        (s["code"], r["year"]): r["forecasts"] for s in strict["sites"] for r in s["seasons"]
    }
    cases = {}
    for site in data["sites"]:
        for r in site["seasons"]:
            code, year = site["code"], r["year"]
            cases[f"{code}-{year}"] = r | dict(
                months=pictures(site, r), complete=alternate[code, year]
            )
    payload = dict(
        sites={s["code"]: s["name"] for s in data["sites"]},
        years=data["years"],
        cases=cases,
        legends=data["legends"],
        stats={
            key: {"all": d["summary"]} | d["annual"]
            for key, d in (("forecasts", data), ("complete", strict))
        },
    )
    template = Path(__file__).with_name("spring_report.html").read_text(encoding="utf-8")
    encoded = json.dumps(payload, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    (out / "bilan.html").write_text(template.replace("__SPRING_DATA__", encoded), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase35"))
    build(parser.parse_args().output)
