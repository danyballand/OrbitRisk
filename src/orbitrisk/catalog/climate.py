"""Prepare one complete ERA5 series per quarter-degree grid point."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd

ROOT = Path("data/processed/climate")
URL = "https://archive-api.open-meteo.com/v1/archive"
FIELDS = [
    "temperature_2m_mean",
    "precipitation_sum",
    "et0_fao_evapotranspiration",
    "soil_moisture_0_to_7cm_mean",
    "soil_moisture_7_to_28cm_mean",
    "soil_moisture_28_to_100cm_mean",
]
DATES = pd.date_range("1991-01-01", "2025-12-31")


def prepare(raw: bytes, lat: float, lon: float) -> dict[str, Any]:
    payload = json.loads(raw)
    if abs(payload["latitude"] - lat) > 0.001 or abs(payload["longitude"] - lon) > 0.001:
        raise ValueError("Unexpected ERA5 cell")
    daily = payload["daily"]
    if daily["time"] != DATES.strftime("%Y-%m-%d").tolist():
        raise ValueError("Incomplete calendar")
    values = np.asarray([daily[k] for k in FIELDS], dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Incomplete weather series")
    temp, rain, et, top, middle, deep = values
    frame = pd.DataFrame(
        dict(temp=temp, rain=rain, et=et, soil=70 * top + 210 * middle + 720 * deep), index=DATES
    )
    monthly = frame.resample("MS").agg(dict(temp="mean", rain="sum", et="sum", soil="mean"))
    return dict(
        lat=lat,
        lon=lon,
        sha256=hashlib.sha256(raw).hexdigest(),
        months=monthly.reset_index(drop=True).to_dict("records"),
    )


def download(lat: float, lon: float) -> Path:
    """Fetch a validated ERA5 grid point and publish it atomically."""
    params = dict(
        latitude=lat,
        longitude=lon,
        start_date="1991-01-01",
        end_date="2025-12-31",
        daily=",".join(FIELDS),
        models="era5",
        elevation="nan",
        cell_selection="nearest",
    )
    url = URL + "?" + urlencode(params)
    with urlopen(url, timeout=100) as response:
        data = prepare(response.read(), lat, lon)
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / f"{lat:.2f}_{lon:.2f}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(**data, url=url), allow_nan=False))
    temp.replace(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("latitude", type=float)
    parser.add_argument("longitude", type=float)
    args = parser.parse_args()
    lat, lon = args.latitude, args.longitude
    if lat * 4 % 1 or lon * 4 % 1 or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        parser.error("Use a geographic grid point at 0.25 degree intervals")
    print(download(lat, lon))


if __name__ == "__main__":
    main()
