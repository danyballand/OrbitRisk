"""Export the four issue dates, embedded satellite previews and GIS layers offline."""

import argparse
import base64
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from orbitrisk.catalog import coverage, fields
from orbitrisk.catalog import wine_calendar as calendar
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]


def pictures(data: Data) -> Data:
    images: Data = {}
    for site in data["sites"]:
        for row in site["seasons"]:
            for issued in row["issues"]:
                view = issued["imagery"]
                if not view:
                    continue
                for m in view["months"]:
                    key = m["key"]
                    if key and key not in images:
                        args = (site["code"], row["year"], issued["horizon"], m["month"])
                        images[key] = {
                            k: base64.b64encode(calendar.image(*args, k)).decode()
                            for k in ("ndvi", "ndmi")
                        }
    return images


def layers(data: Data) -> bytes:
    """One feature per department and harvest, with four explicitly dated risk columns."""
    with ZipFile(coverage.SNAPSHOT) as z:
        digest = coverage.report()["files"]["boundaries.geojson"]
        polygons = json.loads(fields._verified(z, "boundaries.geojson", digest))
    boundaries = {f["id"]: f["geometry"] for f in polygons["features"]}
    forecasts = []
    for site in data["sites"]:
        for r in site["seasons"]:
            row = {k: v for k, v in site.items() if k not in ("seasons", "code")}
            row.update(
                department=site["code"],
                year=r["year"],
                actual=r["actual"],
                change_pct=r["change_pct"],
            )
            for i in r["issues"]:
                month = i["as_of"][5:7]
                for panel, method in (("weather", "weather"), ("satellite", "vines")):
                    row[f"p_{method}_{month}"] = (i[panel]["probabilities"] or {}).get(method)
            forecasts.append(row)
    return coverage._layer(forecasts, "department", boundaries)


def build(out: Path) -> None:
    data = calendar.report()
    out.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).with_name("wine_calendar_report.html").read_text(encoding="utf-8")
    payload = _json(data | dict(images=pictures(data))).decode().replace("<", r"\u003c")
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    (out / "forecasts.geojson").write_bytes(layers(data))
    archive = out / "wine-calendar.zip"
    archive.write_bytes(calendar.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith((".csv", ".geojson")):
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase38"))
    build(cli.parse_args().output)
