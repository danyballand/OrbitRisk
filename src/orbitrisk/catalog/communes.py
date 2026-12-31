"""Local index and original contours from the French administrative API."""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.request import urlopen

from shapely import make_valid
from shapely.geometry import mapping, shape

ROOT = Path("data/processed/france")
BASE = "https://geo.api.gouv.fr/communes"
INDEX = BASE + "?fields=nom,code,codeDepartement,centre,population"
CODE = r"(?:[0-9]{2}|2[AB])[0-9]{3}"
LOCK = Lock()


def fetch(url: str, path: Path) -> Any:
    with LOCK:
        if path.exists():
            return json.loads(path.read_bytes())
        with urlopen(url, timeout=45) as response:
            raw = response.read()
        result = json.loads(raw)
        if not result:
            raise ValueError("Réponse administrative vide.")
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_bytes(raw)
        temp.replace(path)
        return result


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("œ", "oe"))
    return " ".join(re.sub("[^a-z0-9]+", " ", text.encode("ascii", "ignore").decode()).split())


@lru_cache(maxsize=1)
def directory() -> dict[str, dict[str, Any]]:
    rows = fetch(INDEX, ROOT / "communes.json")
    return {
        r["code"]: dict(
            name=r["nom"],
            code=r["code"],
            department=r["codeDepartement"],
            center=r["centre"]["coordinates"],
            population=r.get("population") or 0,
            search=normalized(r["nom"]),
        )
        for r in rows
    }


def search(q: str) -> list[dict[str, Any]]:
    key = normalized(q)
    if not key:
        return []
    matches = [
        r for r in directory().values() if key in r["search"] or r["code"].startswith(key.upper())
    ]
    matches.sort(
        key=lambda r: (
            r["code"] != key.upper(),
            r["search"] != key,
            not r["search"].startswith(key),
            -r["population"],
        )
    )
    return [{k: r[k] for k in ("name", "code", "department", "center")} for r in matches[:15]]


def boundary(code: str) -> dict[str, Any]:
    if not re.fullmatch(CODE, code) or code not in directory():
        raise ValueError("Code INSEE inconnu.")
    url = f"{BASE}/{code}?fields=nom,code,contour"
    raw = fetch(url, ROOT / "contours" / f"{code}.json")
    if raw.get("code") != code or not raw.get("contour"):
        raise ValueError("Contour indisponible pour cette commune.")
    geom = shape(raw["contour"])
    if not geom.is_valid:
        geom = make_valid(geom)
    if geom.is_empty or geom.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Contour administratif non exploitable.")
    return dict(
        type="Feature",
        geometry=mapping(geom),
        properties=dict(name=raw["nom"], code=code, source=url),
    )
