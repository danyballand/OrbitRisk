"""Write the vineyard multi-hazard replay, its standalone map and audit files."""

import argparse
from pathlib import Path
from zipfile import ZipFile

from orbitrisk.catalog import wine_risks
from orbitrisk.timeseries.forecast import _json

if __package__:
    from .wine_models_benchmark import paths
else:
    from wine_models_benchmark import paths


def build(out: Path) -> None:
    data = wine_risks.report()
    template = Path(__file__).with_name("wine_risks_report.html").read_text(encoding="utf-8")
    payload = _json(data | dict(paths=paths())).decode().replace("<", r"\u003c")
    out.mkdir(parents=True, exist_ok=True)
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    archive = out / "wine-risks.zip"
    archive.write_bytes(wine_risks.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name == "predictions.geojson" or (name.endswith(".csv") and name == Path(name).name):
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase44"))
    build(cli.parse_args().output)
