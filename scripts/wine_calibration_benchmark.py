"""Write the interactive offline calibration map and export its verification tables."""

import argparse
from pathlib import Path
from zipfile import ZipFile

from orbitrisk.catalog import wine_calibration
from orbitrisk.timeseries.forecast import _json

if __package__:
    from .wine_models_benchmark import paths
else:
    from wine_models_benchmark import paths


def build(out: Path) -> None:
    data = wine_calibration.report()
    out.mkdir(parents=True, exist_ok=True)
    template = Path(__file__).with_name("wine_calibration_report.html").read_text(encoding="utf-8")
    payload = _json(data | dict(paths=paths())).decode().replace("<", r"\u003c")
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    archive = out / "wine-calibration.zip"
    archive.write_bytes(wine_calibration.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith((".csv", ".geojson")) and name != "boundaries.geojson":
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase40"))
    build(cli.parse_args().output)
