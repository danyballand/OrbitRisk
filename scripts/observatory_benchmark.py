"""Generate the standalone dashboard and its local downloads from archived data."""

import argparse
import base64
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args

from orbitrisk.catalog import (
    climate_shift,
    crop_robustness,
    earth,
    harvest,
    international,
    land,
    parcel_change,
    parcel_scenes,
    preharvest,
    season_yields,
)
from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
WEB = Path(__file__).resolve().parents[1] / "web"

HEAD = """<!doctype html>
<html lang="fr">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>OrbitRisk · Observatoire agricole</title>
<link rel="icon" href="data:,">
<style>
:root {
  font: 14px "Inter Variable", sans-serif;
  color: #18233a;
  --blue: #305be8;
  --line: #e4e9ef;
  --muted: #657389;
  --green: #00a77b;
  --red: #f0574b;
  font-variant-numeric: tabular-nums;
}
* { box-sizing: border-box }
body { margin: 0; background: #e7eef1; }
input, button { font: inherit; color: inherit; }
button {
  background: none; padding: 0; border: 0; cursor: pointer; display: inline-flex;
  align-items: center; justify-content: center; gap: 8px; font-weight: 550;
}
button:disabled { opacity: 0.5; cursor: default }
button:focus-visible, a:focus-visible { outline: 3px solid #6c93ff; outline-offset: 2px }
svg { width: 18px; height: 18px; stroke-width: 1.85; flex: none }
#report {
  display: flex; flex-direction: column; margin: 16px auto;
  width: min(1320px, 96vw); max-width: 100%; background: white;
  height: calc(100dvh - 32px); max-height: none;
  box-shadow: 0 8px 36px #17375614;
}
.offlineHeading {
  display: flex; align-items: center; gap: 19px; padding: 15px 20px;
  color: #17314c; border-bottom: 1px solid var(--line);
}
.offlineHeading strong {
  display: flex; gap: 6px; align-items: center; font-size: 19px; letter-spacing: -.5px;
}
.offlineHeading svg { width: 24px; height: 24px; color: #006f63 }
.offlineHeading h1 {
  margin: 0; font-size: 17px; font-weight: 600; padding-left: 18px;
  border-left: 1px solid #c8d6dd;
}
.offlineHeading span { margin-left: auto; font-size: 12px; color: #526780 }
@media (max-width: 800px) {
  #report { width: 100%; margin: 0; border-radius: 0; height: 100dvh }
  .offlineHeading { padding: 11px; gap: 10px }
  .offlineHeading strong { font-size: 15px }
  .offlineHeading h1 { font-size: 14px; padding-left: 10px }
  .offlineHeading span { display: none }
}
"""

BODY = """</style>
<body>
<main id="report" class="phDialog">
  <noscript>Activer JavaScript pour consulter le rapport hors ligne.</noscript>
</main>
<script id="data" type="application/json">"""


def _data(out: Path) -> Data:
    reports, archives, images = {}, {}, {}

    def add(key: str, data: Data, contents: bytes) -> None:
        filename = key.replace("/", "-") + ".zip"
        (out / filename).write_bytes(contents)
        reports[key] = data
        archives[key] = filename

    add("climate", climate_shift.report(), climate_shift.bundle())
    add("land", land.report(), land.bundle())
    add("preharvest", preharvest.report(), preharvest.bundle())
    add("earth", earth.report(), earth.bundle())
    for item in get_args(international.Crop):
        add("international/" + item, international.report(item), international.bundle(item))
    seen: dict[str, str] = {}
    for crop in get_args(harvest.Crop):
        add("yields/" + crop, season_yields.report(crop), season_yields.bundle(crop))
        add("reliability/" + crop, crop_robustness.report(crop), crop_robustness.bundle(crop))
        fields = parcel_change.report(crop)
        add("parcels/" + crop, fields, parcel_change.bundle(crop))
        scenes = {s["department"]: s["scenes"] for s in parcel_scenes.report(crop)["sites"]}
        for site in fields["sites"]:
            code = site["department"]
            dates = {s["year"]: s for s in scenes[code]}
            for year in fields["years"]:
                key = f"{code}-{year}"
                sha = dates[year]["image_sha256"]
                if key in seen:
                    if seen[key] != sha:
                        raise ValueError(f"Grilles NDVI incompatibles pour {key}.")
                    continue
                image = parcel_scenes.image(crop, code, year)
                images[key] = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
                seen[key] = sha
    return dict(reports=reports, archives=archives, images=images)


def build(out: Path, web: Path = WEB) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as directory:
        tmp = Path(directory).resolve()
        subprocess.run(["node", str(web.resolve() / "observatory-build.mjs"), str(tmp)], check=True)
        css = (tmp / "app.css").read_bytes()
        js = (tmp / "app.js").read_bytes()
        if b"</style" in css.lower() or b"</script" in js.lower():
            raise ValueError("Balise de fermeture dans les fichiers compilés.")
        data = _data(tmp)
        html = tmp / "bilan.html"
        with html.open("wb") as stream:
            stream.write(HEAD.encode() + css + BODY.encode())
            stream.write(_json(data).replace(b"<", b"\\u003c"))
            stream.write(b"</script><script>" + js + b"</script></body></html>\n")
        for filename in [*data["archives"].values(), "bilan.html"]:
            (tmp / filename).replace(out / filename)
        print(f"{out} · {len(data['archives'])} archives · {len(data['images'])} images NDVI")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=Path("reports/phases77-81"))
    cli.add_argument("--web", type=Path, default=WEB, help="Dossier web avec Vite installé.")
    args = cli.parse_args()
    build(args.output, args.web)
