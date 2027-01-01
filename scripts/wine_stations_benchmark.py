"""Write an offline station calendar and the full comparison with spatial exports."""

import argparse
from pathlib import Path
from zipfile import ZipFile

from orbitrisk.catalog import wine_stations
from orbitrisk.timeseries import forecast


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    data = wine_stations.report()
    payload = forecast._json(data).decode().replace("<", r"\u003c")
    template = Path(__file__).with_name("wine_stations_report.html").read_text(encoding="utf-8")
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    archive = out / "wine-stations.zip"
    archive.write_bytes(wine_stations.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith((".csv", ".geojson")) and "/" not in name:
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase43"))
    build(cli.parse_args().output)
