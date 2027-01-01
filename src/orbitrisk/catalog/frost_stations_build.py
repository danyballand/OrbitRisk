"""Collect Météo-France QUOT archives and build a self-contained station panel.

Keep the byte-pinned cache. QUOT rolls over at New Year. In January 2027 the
CSV history still stopped at 2024. The December data.gouv.fr Hydra exports
for the recent lots still contained 2025, despite the changed dataset titles.
"""

import argparse
import gzip
import hashlib
import io
import json
import math
import os
from collections.abc import Iterator
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.request import urlopen
from zipfile import ZipFile

from orbitrisk.catalog import agroclimate, frost_stations, wine_calendar
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast

Data = dict[str, Any]
CACHE = Path(os.getenv("ORBITRISK_FROST_STATIONS_CACHE", "data/cache/frost-stations"))
CATALOG = "https://www.data.gouv.fr/api/1/datasets/6569b51ae64326786e4e8e1a/"
COLUMNS = ["NUM_POSTE", "NOM_USUEL", "LAT", "LON", "ALTI", "AAAAMMJJ", "RR", "QRR", "TN", "QTN"]


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _download(url: str) -> tuple[bytes, str]:
    with urlopen(url, timeout=120) as response:
        return response.read(), parsedate_to_datetime(response.headers["Last-Modified"]).isoformat()


def collect(cache: Path, departments: list[str]) -> Data:
    """Fetch only the published resources of the pilot departments, into a new cache."""
    cache.mkdir(parents=True, exist_ok=True)
    with urlopen(CATALOG, timeout=60) as response:
        resources = json.load(response)["resources"]
    result: Data = {}
    for code in departments:
        for recent in (False, True):
            period = "latest-" if recent else "previous-1950-"
            prefix = f"{agroclimate.BASE}Q_{code}_{period}"
            (resource,) = (
                r
                for r in resources
                if r["url"].startswith(prefix) and r["url"].endswith("_RR-T-Vent.csv.gz")
            )
            url = resource["url"]
            # Once the historical file rolls forward, it covers 2025 directly.
            last_year = 2025 if recent else min(2025, int(url[len(prefix) : len(prefix) + 4]))
            if recent:
                url = f"https://hydra.s3.rbx.io.cloud.ovh.net/geojson/{resource['id']}.geojson"
                if url != resource["extras"]["analysis:parsing:geojson_url"]:
                    raise ValueError("Adresse de l’export national inattendue.")
            raw, stamp = _download(url)
            path = cache / url.rsplit("/", 1)[-1]
            with path.open("xb") as target:
                target.write(raw)
            result[path.name] = dict(
                url=url,
                resource=resource["id"],
                department=code,
                last_modified=stamp,
                sha256=_digest(raw),
                start=2025 if recent else 2018,
                end=last_year,
            )
            if last_year == 2025:
                break
    (cache / "sources.json").write_bytes(forecast._json(result))
    return result


def _rows(raw: bytes, recent: bool) -> Iterator[Data]:
    if recent:
        for feature in json.loads(raw)["features"]:
            props = feature["properties"]
            lon, lat = feature["geometry"]["coordinates"]
            # Hydra may infer a Boolean when every QTN value is 1.
            if isinstance(props["QTN"], bool):
                props["QTN"] = int(props["QTN"])
            yield props | {"LON": lon, "LAT": lat}
    else:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
            if next(z, b"").decode("utf-8-sig").rstrip().split(";")[:10] != COLUMNS:
                raise ValueError("Colonnes QUOT inattendues.")
            for line in z:
                cells = line.split(b";", 10)[:10]
                if len(cells) != len(COLUMNS):
                    raise ValueError("Ligne QUOT incomplète.")
                cells[-1] = cells[-1].rstrip()
                if cells[5][:4] >= b"2018" and b"03" <= cells[5][4:6] <= b"06":
                    yield dict(zip(COLUMNS, (s.decode() for s in cells), strict=True))


def _read(rows: Iterator[Data], name: str, src: Data) -> dict[int, list[Data]]:
    records: dict[tuple[int, str], Data] = {}
    seen = set()
    for r in rows:
        day = date.fromisoformat(r["AAAAMMJJ"])
        if not (src["start"] <= day.year <= src["end"] and 3 <= day.month <= 6):
            continue
        station = str(r["NUM_POSTE"])
        lat, lon = float(r["LAT"]), float(r["LON"])
        if (
            len(station) != 8
            or not station.isdigit()
            or not station.startswith(src["department"])
            or not (-90 <= lat <= 90 and -180 <= lon <= 180)
        ):
            raise ValueError("Coordonnées ou poste QUOT incompatibles.")
        if (day, station) in seen:
            raise ValueError("Date répétée pour une station.")
        seen.add((day, station))
        info = dict(
            id=station,
            name=r["NOM_USUEL"],
            lat=lat,
            lon=lon,
            altitude_m=int(r["ALTI"]),
            source=name,
        )
        row = records.setdefault((day.year, station), dict(info=info, samples={}))
        if info != row["info"]:
            raise ValueError("Station déplacée pendant la campagne.")
        quality = str(r["QTN"])
        if quality not in ("0", "1") or r["TN"] in (None, ""):
            continue
        tn = float(r["TN"])
        if not math.isfinite(tn) or isinstance(r["TN"], bool):
            raise ValueError("Température minimale invalide.")
        row["samples"][day.isoformat()] = (tn, quality)
    result: dict[int, list[Data]] = {}
    for (year, _), row in sorted(records.items()):
        samples = row["samples"]
        s = row["info"] | {"valid": len(samples)}
        if len(samples) == 122:
            dates = frost_stations.days(year)
            s["quality"] = "".join(samples[d][1] for d in dates)
            s["minima"] = [samples[d][0] for d in dates]
        result.setdefault(year, []).append(s)
    if set(result) != set(range(src["start"], src["end"] + 1)):
        raise ValueError(f"Campagne manquante dans le lot {name}.")
    return result


def build(cache: Path, output: Path, *, verify: bool = False, download: bool = False) -> None:
    calendar = wine_calendar.report()
    departments = sorted(s["code"] for s in calendar["sites"] if s["vineyard"])
    if download:
        sources = collect(cache, departments)
    elif (cache / "sources.json").is_file():
        sources = json.loads((cache / "sources.json").read_bytes())
    else:
        with ZipFile(output) as z:
            sources = json.loads(z.read("manifest.json"))["sources"]
    years = frost_stations.YEARS
    series: dict[int, list[Data]] = {y: [] for y in years}
    for name, src in sorted(sources.items()):
        if Path(name).name != name or not name.endswith((".geojson", ".csv.gz")):
            raise ValueError("Nom d’archive inattendu.")
        raw = (cache / name).read_bytes()
        if _digest(raw) != src["sha256"]:
            raise ValueError(f"Édition modifiée de {name}.")
        for year, sites in _read(_rows(raw, name.endswith(".geojson")), name, src).items():
            series[year].extend(sites)
    for year, sites in series.items():
        sites.sort(key=lambda s: s["id"])
        if (
            len({s["id"] for s in sites}) != len(sites)
            or sorted({s["id"][:2] for s in sites if s["valid"] == 122}) != departments
        ):
            raise ValueError(f"Couverture incomplète ou doublons en {year}.")
    payload = forecast._json(series)
    manifest = dict(
        schema=1,
        calendar_sha256=calendar["version"],
        series_sha256=_digest(payload),
        departments=departments,
        sources=sources,
        source="Météo-France · Données climatologiques de base quotidiennes · Licence Ouverte 2.0",
        url=agroclimate.PAGE,
        fields=agroclimate.BASE + "Q_descriptif_champs_RR-T-Vent.csv",
        candidates=sum(map(len, series.values())),
        complete=sum(s["valid"] == 122 for sites in series.values() for s in sites),
        policy=dict(
            parameter="TN",
            unit="°C",
            accepted_qtn=[0, 1],
            days=122,
            retrospective=True,
            order=["distance_wgs84", "id"],
        ),
    )
    contents = {"manifest.json": forecast._json(manifest), "series.json": payload}
    if verify:
        with ZipFile(output) as z:
            if z.namelist() != list(contents) or any(z.read(k) != v for k, v in contents.items()):
                raise ValueError("Écart avec l’archive des températures locales.")
    else:
        with TemporaryDirectory(dir=output.parent) as tmp:
            path = Path(tmp) / output.name
            with ZipFile(path, "w") as archive:
                for key, body in contents.items():
                    save(archive, key, body)
            path.replace(output)
        frost_stations.report.cache_clear()
        frost_stations.metadata.cache_clear()
    print(manifest["complete"], "séries complètes sur", manifest["candidates"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, default=CACHE)
    cli.add_argument("--output", type=Path, default=frost_stations.SNAPSHOT)
    cli.add_argument("--verify", action="store_true")
    cli.add_argument("--download", action="store_true", help="Récupérer dans un cache vide.")
    args = cli.parse_args()
    build(args.cache, args.output, verify=args.verify, download=args.download)
