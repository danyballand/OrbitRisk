"""Write the fully offline frost explorer and its georeferenced evidence."""

import argparse
from pathlib import Path
from zipfile import ZipFile

from orbitrisk.catalog import wine_frost
from orbitrisk.timeseries.forecast import _json


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    data = wine_frost.report()
    template = Path(__file__).with_name("wine_frost_report.html").read_text(encoding="utf-8")
    payload = _json(data).decode().replace("<", r"\u003c")
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    archive = out / "wine-frost.zip"
    archive.write_bytes(wine_frost.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith((".csv", ".geojson")):
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase42"))
    build(cli.parse_args().output)
