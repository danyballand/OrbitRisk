"""Export the July backtest, including an outcome-matched comparison with Fields."""

import argparse
import base64
import csv
import json
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, get_args
from zipfile import ZipFile

from orbitrisk.catalog import dated, fields, harvest
from orbitrisk.catalog.signals import csv_table

Data = dict[str, Any]


def overlap(crop: harvest.Crop, rows: list[Data]) -> list[Data]:
    """Pair only after issuing the signals. Do not select by RPG or outcome at prediction time."""
    prior = {
        (r["department"], r["year"]): r
        for r in fields.predictions(fields.report(crop))
        if r["forecast_month"] == 7 and r["actual"] is not None
    }
    matches = []
    for r in rows:
        other = prior.get((r["department"], r["year"]))
        if other is None or r["multi_alert"] is None or r["actual"] is None:
            continue
        if r["actual"] != other["actual"]:
            raise ValueError("Étiquettes de rendement incompatibles.")
        matches.append(
            dict(
                crop=crop,
                department=r["department"],
                year=r["year"],
                actual=r["actual"],
                hot=r["hot"],
                single=r["single_alert"],
                multi=r["multi_alert"],
                retrospective_zone=other["alert_zone"],
                retrospective_crop=other["alert_crop"],
            )
        )
    return matches


def pictures(data: Data) -> list[Data]:
    """Store the first usable May date of each site and year without consulting test labels."""
    result = []
    for site in data["sites"]:
        for r in site["seasons"]:
            shot = next((shot for shot in r["shots"] if shot["paired"]), None)
            item = dict(
                code=site["code"],
                name=site["name"],
                year=r["year"],
                weather=r["weather"],
                history=r["history"],
                reason=r["reason"],
                signal=r["signal"],
                dates=[
                    {k: s[k] for k in ("date", "available", "paired", "reason")} for s in r["shots"]
                ],
            )
            if shot:
                item["date"] = shot["date"]
                item["images"] = [
                    base64.b64encode(
                        dated.image(
                            data["crop"], site["code"], r["year"], shot["half"], pos, "ndvi"
                        )
                    ).decode("ascii")
                    for pos in range(3)
                ]
            result.append(item)
    return result


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    scores = []
    forecasts = []
    rotation = []
    matched = []
    payload: Data = {}
    for crop in get_args(harvest.Crop):
        data = dated.report(crop)
        raw = dated.bundle(crop)
        (out / f"dated-{crop}.zip").write_bytes(raw)
        with ZipFile(BytesIO(raw)) as z:
            masks = list(csv.DictReader(StringIO(z.read("rotation.csv").decode())))
        rotation.extend(masks)
        rows = dated.predictions(data)
        common = overlap(crop, rows)
        scores.extend(dated.scores(data))
        forecasts.extend(rows)
        matched.extend(common)
        if not payload:
            payload["examples"] = pictures(data)
            payload["crops"] = {}
            (out / "decisions.csv").write_bytes(csv_table(dated.decisions(data)))
        payload["crops"][crop] = dict(
            label=harvest.LABELS[crop],
            stats={"all": data["summary"]} | data["annual"],
            overlap=common,
            outcomes=[
                {
                    k: r.get(k)
                    for k in (
                        "department",
                        "year",
                        "actual",
                        "change_pct",
                        "p_multi",
                        "p_single",
                        "model_reason",
                    )
                }
                for r in rows
            ],
            retained=sum(int(r["intersection_pixels"]) for r in masks)
            / sum(int(r["proxy_pixels"]) for r in masks),
        )
        print(crop, len(rows), data["summary"]["n"], len(common), flush=True)
    for name, table in (
        ("predictions", forecasts),
        ("scores", scores),
        ("rotation", rotation),
        ("matched", matched),
    ):
        (out / f"{name}.csv").write_bytes(csv_table(table))
    template = Path(__file__).with_name("dated_report.html").read_text(encoding="utf-8")
    values = json.dumps(payload, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    (out / "bilan.html").write_text(template.replace("__REPLAY_DATA__", values), encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase34"))
    build(cli.parse_args().output)
