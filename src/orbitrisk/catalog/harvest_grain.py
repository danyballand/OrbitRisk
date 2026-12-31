"""Reproduce the Agreste SAA departmental crop series for mainland France and Corsica.

The final workbook was frozen on 2026-10-16. Its 2010–2019 figures have been
backcast against the 2020 census. The freeze date is not a publication date.
The source reports developed areas in hectares and harvested quantities in
quintals (excluding gardens for vegetables). The published yield is rounded.
https://agreste.agriculture.gouv.fr/agreste-web/disaron/SAA-SeriesLongues/detail/
"""

import hashlib
import math
import re
from collections.abc import Iterable
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import quote
from urllib.request import urlopen
from zipfile import ZipFile

from orbitrisk.catalog.harvest import DEPARTMENTS

ROOT = Path("data/cache/harvest/grain")
URL = (
    "https://agreste.agriculture.gouv.fr/agreste-web/download/publication/publie/SAA-SeriesLongues/"
    + quote("SériesLongues_2010-2025_DonneesDefintives-DépartementalesRégionales.zip")
)
SHA256 = "31d722a75458addfabdea1512068c006eb2c4807f00c92546cf9842a494669f0"
WORKBOOK = "SAA_2010-2025_definitives_donnees_departementales_AGRESTE.xlsx"
YEARS = range(2010, 2026)
HEADERS = ("LIB_REG2", "LIB_DEP", "LIB_SAA", "STATUT_QUALITE") + tuple(
    f"{key}_{year}" for key in ("SURF", "REND", "PROD") for year in YEARS
)
# COP 03 includes spelt. Maize grain excludes seed maize (17) and silage.
# LEG 44 and 45 both read zero before 2017, even where 46 has positive values.
CROPS: dict[str, dict[str, tuple[str, ...]]] = {
    "COP": {
        "wheat": ("03 - Total blé tendre (01 + 02)",),
        "maize": ("14 - Maïs grain irrigué", "15 - Maïs grain non irrigué"),
    },
    "PDT": {"potato": ("06 - Pommes de terre de consommation (04 + 05)",)},
    "LEG": {"carrot": ("46 - Total carottes (44 + 45)",)},
}
Row = tuple[Any, ...]


def _archive() -> bytes:
    path = ROOT / f"{SHA256}.zip"
    if path.exists():
        raw = path.read_bytes()
    else:
        with urlopen(URL, timeout=60) as response:
            raw = bytes(response.read(10_000_001))
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Empreinte Agreste SAA différente de l’édition vérifiée.")
    if not path.exists():
        ROOT.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                tmp.write(raw)
                tmp.close()
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
    return raw


def _total(rows: list[Row], index: int) -> float | None:
    values = [r[index] for r in rows]
    if any(v is None for v in values):
        return None
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("Mesure Agreste SAA invalide.")
    return math.fsum(values)


def _parse(sheet: str, rows: Iterable[Row]) -> list[dict[str, Any]]:
    source = iter(rows)
    if next(source, None) != HEADERS:
        raise ValueError(f"Colonnes Agreste SAA inattendues pour {sheet}.")
    keys = {name for names in CROPS[sheet].values() for name in names}
    departments: dict[str, dict[str, Row]] = {}
    for row in source:
        name = row[2]
        if name not in keys:
            continue
        match = re.fullmatch(r"(\d{3}|02[AB]) - .+", str(row[1]))
        if not match:
            raise ValueError(f"Département Agreste SAA invalide pour {sheet}.")
        code = match[1]
        if code.startswith("97"):
            continue
        department = code.removeprefix("0")
        parts = departments.setdefault(department, {})
        if department not in DEPARTMENTS or name in parts:
            raise ValueError(f"Département inconnu ou répété dans {sheet} pour {name}.")
        parts[name] = row
    results = []
    for dep, parts in sorted(departments.items()):
        if set(parts) != keys:
            raise ValueError(f"Série Agreste SAA incomplète pour {dep} ({sheet}).")
        for crop, names in CROPS[sheet].items():
            lines = [parts[k] for k in names]
            for year in YEARS:
                area = _total(lines, HEADERS.index(f"SURF_{year}"))
                quintals = _total(lines, HEADERS.index(f"PROD_{year}"))
                results.append(
                    dict(
                        department=dep,
                        year=year,
                        crop=crop,
                        area=area,
                        production=quintals / 10 if quintals is not None else None,
                        url=URL,
                        sha256=SHA256,
                        status="final",
                        published=None,
                    )
                )
    return results


def collect() -> list[dict[str, Any]]:
    """Return one observation per SAA department, crop and year. Paris is absent."""
    from openpyxl import load_workbook

    with ZipFile(BytesIO(_archive())) as archive:
        raw = archive.read(WORKBOOK)
    result = []
    with closing(load_workbook(BytesIO(raw), read_only=True, data_only=True)) as book:
        for sheet in CROPS:
            tab = book[sheet]
            # Agreste's workbook advertises a used range of only A1 for every sheet.
            tab.reset_dimensions()
            rows = tab.iter_rows(min_row=6, max_col=len(HEADERS), values_only=True)
            records = _parse(sheet, rows)
            if {r["department"] for r in records} != DEPARTMENTS - {"75"}:
                raise ValueError(f"Couverture départementale incomplète pour {sheet}.")
            result.extend(records)
    return result
