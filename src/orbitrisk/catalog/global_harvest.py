"""FAOSTAT QCL crop yields joined to current UN M49 territories, frozen for offline use."""

import argparse
import csv
import gzip
import hashlib
import html
import json
import math
import re
from decimal import Decimal
from functools import cache
from io import BytesIO, TextIOWrapper
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.request import urlopen
from zipfile import ZipFile

from orbitrisk.timeseries.forecast import _json

Data = dict[str, Any]
SNAPSHOT = Path(__file__).with_name("global_harvest.json.gz")
FAO = "https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_All_Data.zip"
FILENAME = "Production_Crops_Livestock_E_All_Data.csv"
ARCHIVE = "d951a54f6b2853a4afdc2db84a056de30f78c0291b1983c898335867bdb266f4"
UN = "https://unstats.un.org/unsd/methodology/m49/overview/"
DIGEST = "880222012f157f473467911ae2dc97f5c13c1c53660f14e2b788cb8c1bd78c1a"
YEARS = range(1981, 2026)
ITEMS = {
    "15": ("wheat", "Wheat"),
    "56": ("maize", "Maize (corn)"),
    "27": ("rice", "Rice"),
    "236": ("soy", "Soya beans"),
    "116": ("potato", "Potatoes"),
}
FLAGS = {
    "A": "Chiffre officiel",
    "E": "Estimation",
    "X": "Organisme externe",
    "L": "Données non collectées",
    "": "Case vide",
}


def _territories(source: str) -> dict[str, tuple[str, str]]:
    """Only keep areas with both a current M49 number and an ISO alpha-3 code."""
    table = source.partition('downloadTableFR"')[2].partition("</table>")[0]
    matches = re.findall(
        r"<td>([^<>]+)</td>\s*<td>(\d{3})</td>\s*<td>[A-Z]{2}</td>\s*<td>([A-Z]{3})</td>",
        table,
    )
    mapped = {k: (iso, html.unescape(name).strip()) for name, k, iso in matches}
    if (
        not mapped
        or len(mapped) != len(matches)
        or len({v[0] for v in mapped.values()}) != len(mapped)
    ):
        raise ValueError("Correspondance M49 / ISO3 illisible ou ambiguë.")
    return mapped


def _extract(row: dict[str, str], iso: str) -> list[Data]:
    crop, label = ITEMS[row["Item Code"]]
    if (row["Item"], row["Element"], row["Unit"]) != (label, "Yield", "kg/ha"):
        raise ValueError("Produit, élément ou unité FAOSTAT incompatible.")
    records = []
    for year in YEARS:
        key = f"Y{year}"
        raw, flag = row[key], row[key + "F"]
        if row[key + "N"] or flag not in FLAGS or bool(raw) != (flag in {"A", "E", "X"}):
            raise ValueError("Note, valeur ou statut FAOSTAT à vérifier.")
        value = float(Decimal(raw) / 1000) if raw else None
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError("Rendement FAOSTAT invalide.")
        records.append(dict(iso=iso, crop=crop, year=year, value=value, flag=flag))
    return records


def collect(archive: bytes, un_table: str) -> Data:
    if hashlib.sha256(archive).hexdigest() != ARCHIVE:
        raise ValueError("L’édition FAOSTAT a changé. Vérifier la révision avant de l’intégrer.")
    mapped = _territories(un_table)
    records, countries, codes = [], {}, {}
    skipped, seen = set(), set()
    with ZipFile(BytesIO(archive)) as z, z.open(FILENAME) as file:
        for row in csv.DictReader(TextIOWrapper(file, encoding="utf-8-sig")):
            item = row["Item Code"]
            if item not in ITEMS or row["Element Code"] != "5412" or int(row["Area Code"]) >= 5000:
                continue
            m49 = row["Area Code (M49)"].removeprefix("'")
            if m49 not in mapped:
                skipped.add(m49)
                continue
            iso, name = mapped[m49]
            if (iso, item) in seen:
                raise ValueError("Série nationale dupliquée.")
            seen.add((iso, item))
            countries[iso] = "Chine continentale" if iso == "CHN" else name
            codes[iso] = dict(m49=m49, area=row["Area Code"], name=row["Area"])
            records.extend(_extract(row, iso))
    records.sort(key=lambda r: (r["iso"], r["crop"], r["year"]))
    meta = dict(
        source="FAOSTAT QCL",
        url=FAO,
        sha256=ARCHIVE,
        updated="2026-12-31",
        citation=(
            "FAO. 2026. FAOSTAT: Production: Crops and livestock products. "
            "Accessed on 02 January 2027. https://www.fao.org/faostat/en/#data/QCL "
            "Licence: CC BY 4.0."
        ),
        terms="https://www.fao.org/contact-us/terms/db-terms-of-use/en",
        licence="https://creativecommons.org/licenses/by/4.0/",
        source_unit="kg/ha",
        unit="t/ha",
        element=5412,
        years=list(YEARS),
        flags=FLAGS,
        items={crop: dict(code=code, name=label) for code, (crop, label) in ITEMS.items()},
        territories=UN,
        areas=codes,
        excluded_m49=sorted(skipped),
        retrospective=True,
        changes="Sélection par pays et produit, rapprochement M49 et conversion en t/ha.",
    )
    return dict(meta=meta, records=records, names=countries)


@cache
def load() -> Data:
    raw = gzip.decompress(SNAPSHOT.read_bytes())
    version = hashlib.sha256(raw).hexdigest()
    if version != DIGEST:
        raise ValueError("L’extrait des rendements internationaux est incompatible.")
    data: Data = json.loads(raw)
    return data | dict(version=version)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="Copie locale du ZIP QCL.")
    cli.add_argument("--territories", type=Path, help="Copie HTML locale du référentiel M49.")
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if args.archive:
        archive = args.archive.read_bytes()
    else:
        with urlopen(FAO, timeout=120) as stream:
            archive = stream.read(50_000_000)
    if args.territories:
        table = args.territories.read_text(encoding="utf-8")
    else:
        with urlopen(UN, timeout=60) as stream:
            table = stream.read(4_000_000).decode("utf-8")
    raw = _json(collect(archive, table))
    digest = hashlib.sha256(raw).hexdigest()
    print(digest)
    if digest != DIGEST:
        raise ValueError("L’extrait a changé. Contrôler les sources et la correspondance M49.")
    with NamedTemporaryFile(dir=args.output.parent, delete=False) as tmp:
        tmp.write(gzip.compress(raw, mtime=0))
    Path(tmp.name).chmod(0o644)
    Path(tmp.name).replace(args.output)
