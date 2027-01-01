"""Export the archived metropolitan study and a standalone interactive map, without a server."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from orbitrisk.catalog import coverage
from orbitrisk.timeseries.forecast import _json

ROOT = Path(__file__).resolve().parents[1]


def build(out: Path) -> None:
    data = coverage.report()
    geography = json.loads((ROOT / "web/src/harvestDepartments.json").read_bytes())
    if {d["code"]: d["region"] for d in geography} != {
        s["code"]: s["region"] for s in data["sites"]
    }:
        raise ValueError("Départements de la carte incompatibles avec les prévisions.")
    template = (ROOT / "scripts/coverage_report.html").read_text(encoding="utf-8")
    payload = _json(data | dict(geography=geography)).decode().replace("<", r"\u003c")
    out.mkdir(parents=True, exist_ok=True)
    (out / "bilan.html").write_text(
        template.replace("__COVERAGE_DATA__", payload), encoding="utf-8"
    )
    archive = out / "coverage-wine.zip"
    archive.write_bytes(coverage.bundle())
    with ZipFile(archive) as z:
        for name in (
            "scores.csv",
            "predictions.csv",
            "stations.csv",
            "predictions.geojson",
            "stations.geojson",
        ):
            (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase36"))
    build(cli.parse_args().output)
