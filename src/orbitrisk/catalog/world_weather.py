"""NASA POWER daily MERRA-2 at one point, aggregated over complete UTC calendars.

The reanalysis describes a grid cell. GWETROOT is relative saturation (0–1) in
the 0–100 cm root zone. See https://gmao.gsfc.nasa.gov/gmao-products/merra-2/faq_merra-2/
and https://power.larc.nasa.gov/docs/services/api/temporal/daily/.
"""

import calendar
import gzip
import hashlib
import json
import math
import time
import zlib
from collections.abc import Callable
from pathlib import Path
from statistics import fmean
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path("data/cache/world/weather")
URL = "https://power.larc.nasa.gov/api/temporal/daily/point?"
UNITS = {"T2M": "C", "T2M_MAX": "C", "PRECTOTCORR": "mm/day", "GWETROOT": "1"}
LOCK = Lock()
_next_request = 0.0
Progress = Callable[[str], None]


def _download(url: str, progress: Progress) -> bytes:
    global _next_request
    while (delay := _next_request - time.monotonic()) > 0:
        progress("Pause entre deux requêtes NASA POWER")
        time.sleep(min(delay, 0.5))
    progress("Téléchargement des données journalières NASA POWER")
    try:
        with urlopen(url, timeout=90) as response:
            return bytes(response.read())
    finally:
        _next_request = time.monotonic() + 1.5


def _summary(series: dict[str, dict[str, float]], dates: list[str]) -> dict[str, float]:
    return dict(
        temp=fmean(series["T2M"][day] for day in dates),
        rain=round(math.fsum(series["PRECTOTCORR"][day] for day in dates), 2),
        hot=sum(series["T2M_MAX"][day] >= 30 for day in dates),
        soil=fmean(series["GWETROOT"][day] for day in dates),
    )


def _aggregate(raw: bytes, lat: float, lon: float, start: int, end: int) -> dict[str, Any]:
    data = json.loads(raw)
    header = data["header"]
    x, y = data["geometry"]["coordinates"][:2]
    # POWER rounds the returned coordinates to three decimal places.
    if not (
        abs(x - lon) <= 0.000501
        and abs(y - lat) <= 0.000501
        and header["time_standard"] == "UTC"
        and "MERRA2" in header["sources"]
        and header["start"] == f"{start}0101"
        and header["end"] == f"{end}1231"
    ):
        raise ValueError("Point, période ou source NASA POWER inattendus.")

    months = {
        (year, month): [
            f"{year}{month:02d}{day:02d}"
            for day in range(1, calendar.monthrange(year, month)[1] + 1)
        ]
        for year in range(start, end + 1)
        for month in range(1, 13)
    }
    expected = {day for dates in months.values() for day in dates}
    series = data["properties"]["parameter"]
    for key, unit in UNITS.items():
        if data["parameters"][key]["units"] != unit:
            raise ValueError(f"Unité NASA POWER inattendue pour {key}.")
        field = series[key]
        if set(field) != expected or any(
            type(v) not in (int, float)
            or not math.isfinite(v)
            or v == header["fill_value"]
            or (key == "GWETROOT" and not 0 <= v <= 1)
            or (key == "PRECTOTCORR" and v < 0)
            for v in field.values()
        ):
            raise ValueError(f"Série NASA POWER incomplète ou invalide pour {key}.")

    monthly = [
        dict(year=year, month=month, **_summary(series, dates))
        for (year, month), dates in months.items()
    ]
    annual = []
    for year in range(start, end + 1):
        days = [day for month in range(1, 13) for day in months[year, month]]
        annual.append(dict(year=year, **_summary(series, days)))
    return dict(
        source="NASA POWER · MERRA-2",
        lat=lat,
        lon=lon,
        annual=annual,
        monthly=monthly,
    )


def weather(lat: float, lon: float, start: int, end: int, progress: Progress) -> dict[str, Any]:
    """Fetch once per point and period, retaining the validated source bytes."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Coordonnées météo hors limites.")
    if type(start) is not int or type(end) is not int or not 1981 <= start <= end <= 2025:
        raise ValueError("La météo est disponible de 1981 à 2025.")
    params = {
        "parameters": ",".join(UNITS),
        "community": "AG",
        "latitude": float(lat),
        "longitude": float(lon),
        "start": f"{start}0101",
        "end": f"{end}1231",
        "format": "JSON",
        "time-standard": "UTC",
    }
    url = URL + urlencode(params, safe=",")
    key = hashlib.sha256(url.encode()).hexdigest()
    progress("Vérification du cache météo")
    with LOCK:
        path = next(ROOT.glob(f"{key}-*.json.gz"), None)
        if path is None:
            raw = _download(url, progress)
        else:
            try:
                raw = gzip.decompress(path.read_bytes())
            except (OSError, EOFError, zlib.error) as exc:
                raise ValueError("Cache météo local illisible.") from exc
        digest = hashlib.sha256(raw).hexdigest()
        target = ROOT / f"{key}-{digest}.json.gz"
        if path is not None and path != target:
            raise ValueError("Empreinte du cache météo incorrecte.")
        progress("Contrôle des jours et calcul des moyennes météo")
        try:
            report = _aggregate(raw, lat, lon, start, end)
        except (json.JSONDecodeError, KeyError, TypeError, IndexError) as exc:
            raise ValueError("Réponse NASA POWER illisible ou incomplète.") from exc
        if path is None:
            ROOT.mkdir(exist_ok=True, parents=True)
            with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
                tmp.write(gzip.compress(raw, mtime=0))
            Path(tmp.name).replace(target)
    return dict(**report, url=url, sha256=digest)
