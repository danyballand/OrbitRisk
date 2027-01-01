"""Export the matched wine forecasts, audit tables and self-contained comparison map."""

import argparse
import base64
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zipfile import ZipFile

from orbitrisk.catalog import wine_fusion
from orbitrisk.timeseries.forecast import _json

if not TYPE_CHECKING and __package__:
    from .wine_models_benchmark import paths
else:
    from wine_models_benchmark import paths


def pictures(data: dict[str, Any]) -> dict[str, Any]:
    """Reuse identical previews across panels without mutating the cached source report."""
    images: dict[str, Any] = {}
    for site in data["sites"]:
        for row in site["seasons"]:
            for issued in row["issues"]:
                for panel, result in issued["panels"].items():
                    signal = result["sentinel"]
                    if not signal:
                        continue
                    key = signal["preview"]["key"]
                    if key not in images:
                        args = (site["code"], row["year"], issued["horizon"], panel)
                        images[key] = {
                            k: base64.b64encode(wine_fusion.image(*args, k)).decode()
                            for k in ("ndvi", "ndmi")
                        }
    return images


def build(out: Path) -> None:
    data = wine_fusion.report()
    template = Path(__file__).with_name("wine_fusion_report.html").read_text(encoding="utf-8")
    payload = (
        _json(data | dict(paths=paths(), images=pictures(data))).decode().replace("<", r"\u003c")
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "bilan.html").write_text(template.replace("__REPORT_DATA__", payload), encoding="utf-8")
    archive = out / "wine-fusion.zip"
    archive.write_bytes(wine_fusion.bundle())
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name == Path(name).name and name.endswith((".csv", ".geojson")):
                (out / name).write_bytes(z.read(name))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phase45"))
    build(cli.parse_args().output)
