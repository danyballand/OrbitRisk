"""Export the five paired Sentinel-2 experiments and a portable illustrated report."""

import argparse
import base64
import json
from pathlib import Path
from typing import get_args

from orbitrisk.catalog import fields, harvest
from orbitrisk.catalog.signals import csv_table


def comparison(crop: harvest.Crop) -> fields.Data:
    """Choose one illustration per campaign and month without consulting yield labels."""
    data = fields.report(crop)
    examples: fields.Data = {}
    for summary in data["summary"]:
        month = summary["month"] - 2
        examples[month] = {}
        for year in summary["annual"]:
            choices = [
                (site, s)
                for site in data["sites"]
                for season in site["seasons"]
                if season["year"] == int(year)
                for m in season["months"]
                if m["month"] == month
                for s in m["shots"]
                if s["paired"]
            ]
            if not choices:
                examples[month][year] = None
                continue
            site, shot = min(
                choices, key=lambda p: (-p[1]["crop"]["valid_pixels"], p[0]["code"], p[1]["half"])
            )
            pictures = {}
            for index in ("ndvi", "ndmi"):
                for scope in ("zone", "crop"):
                    raw = fields.image(
                        crop, site["code"], int(year), month, shot["half"], index, scope
                    )
                    pictures[f"{index}_{scope}"] = base64.b64encode(raw).decode("ascii")
            examples[month][year] = dict(
                code=site["code"],
                name=site["name"],
                date=shot["date"],
                scene=shot["scene_id"],
                zone=shot["zone"],
                crop=shot["crop"],
                pictures=pictures,
                half=shot["half"],
            )
    return dict(
        note=data["note"],
        sites=len(data["sites"]),
        examples=examples,
        summary=[
            {k: s[k] for k in ("scores", "month", "annual", "without_year")}
            for s in data["summary"]
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports/phase33"))
    out = parser.parse_args().output
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    scores = []
    months = []
    observations = []
    forecasts = []
    for crop in get_args(harvest.Crop):
        data = fields.report(crop)
        destination = out / f"fields-{crop}.zip"
        destination.write_bytes(fields.bundle(crop))
        print(destination, data["version"][:10], flush=True)
        results[crop] = comparison(crop)
        scores.extend(fields.scores(data))
        forecasts.extend(fields.predictions(data))
        months.extend(fields.months(data))
        observations.extend(fields.observations(data))
    for name, rows in (
        ("scores", scores),
        ("predictions", forecasts),
        ("months", months),
        ("observations", observations),
    ):
        (out / f"{name}.csv").write_bytes(csv_table(rows))
    template = Path(__file__).with_name("fields_report.html").read_text(encoding="utf-8")
    payload = json.dumps(results, allow_nan=False, separators=(",", ":"))
    (out / "bilan.html").write_text(
        template.replace("__CROPS_DATA__", payload.replace("<", r"\u003c")), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
