"""Rebuild departmental wine records from the DGDDI annual harvest workbooks.

The publication date belongs to the catalogue notice. It does not date the
exact revision downloaded (notably 2020–23). Pin each revision by SHA-256.
Read the published vineyard area in production (ha) and the last TOTAL (hl).
The latter includes non-marketable production explicitly from 2012 onwards.
Departments are reporting units, not parcel locations (see the 2019 heading).
The national total is never used: in 2022 it exceeds the departmental sum by
137,892.22 hl, despite each department's total agreeing with its subtotals.
"""

import hashlib
import math
import re
import time
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import quote
from urllib.request import urlopen

SOURCE = "https://www.douane.gouv.fr/la-douane/opendata/mots-cles/recolte"
BASE = "https://www.douane.gouv.fr/sites/default/files/"
ROOT = Path("data/cache/harvest/wine")
_LIMIT = 1_000_000

# Harvest year -> notice date, file path, expected SHA-256.
_TITLE = "Relevé par département de la production des vins"
_RELEASES = {
    2009: (
        "2014-03-28",
        "openData/files/2009-stats-recolte.xls",
        "69a9f6493be00ddfda75832609b8ade80fdce5d1f98f03e73edbff26137a64d1",
    ),
    2010: (
        "2014-03-28",
        "openData/files/2010-stats-recolte.xls",
        "35648824027b8cae033013bef025fcf1a6bb70b2c55bcacc6505a92366173161",
    ),
    2011: (
        "2014-03-28",
        "openData/files/2011-stats-recolte.xls",
        "21e5314b0736d10d21a4196f9219cb9fce49407e9e1204c6ea7d52e5be13ff88",
    ),
    2012: (
        "2014-03-28",
        "openData/files/2012-stats-recolte.xls",
        "25cf894ad5f0a3461fd7762dd5178a754d8d1424ef1384bfbf05383518b33b83",
    ),
    2013: (
        "2014-05-21",
        "openData/files/2013-stats-recolte.xls",
        "38f05e3386cb48deced9fd40d476103b9956d0324727ba5a6c1d143d92d04ffa",
    ),
    2014: (
        "2015-05-05",
        "openData/files/2014-stats-recolte.xls",
        "cbd10582490c661cd9e9811d6550207599a82de8f039adac6a2c8fac4a813d1a",
    ),
    2015: (
        "2016-05-12",
        "openData/files/2015-stats-recolte.xls",
        "ab34f67d56f8e7557179c712112769c47a5334dab56f7572bf4b4fe0cd207679",
    ),
    2016: (
        "2017-04-11",
        "openData/files/2016-stats-recolte.xls",
        "9c249732edf95d446f06b88f7cc078e55045c8f9f2e9ed8919e3ed5484828f41",
    ),
    2017: (
        "2018-06-14",
        "openData/files/2017-releve-par-departement-de-la-production-des-vins.xls",
        "d654037f462be3264d4bf6d8bf71a8c736e6d4ee0e103398fd313fe0183e52f0",
    ),
    2018: (
        "2019-02-22",
        "uploads/files/2019-06/2018-releve-par-departement-de-la-production-des-vins.xls",
        "0b19619c8681a079e205eaa16ac2785a50b57eaf33f3e5fbd134274241aa8cc3",
    ),
    2019: (
        "2020-03-10",
        f"uploads/files/2020-03/2019 - {_TITLE}.xlsx",
        "3412dc2d010173af64ef9a6dbd10355cf4a97b85571fb49b1f6bbeaf68077e06",
    ),
    2020: (
        "2021-03-19",
        f"2022-02/21/2020 - {_TITLE} rectifié.xls",
        "6b4ea985c845a42eb6f065ffefe6f26bbf8c7b5e657a3ec76aa11793b94f4057",
    ),
    2021: (
        "2022-02-28",
        f"2024-05/10/2021 - {_TITLE} dépt 32 rectifié.xlsx",
        "951085463622a947d121c0c6d890b59487b2e5357bf904720a90dc138d7dd71e",
    ),
    2022: (
        "2023-03-03",
        f"2024-05/10/2022 - {_TITLE} dépt 32 rectifié.xlsx",
        "7611adcfa07a201623ceb16b5abcf629dfa891a66678df75d592135670e71a4e",
    ),
    2023: (
        "2024-03-22",
        f"2024-07/08/2023 - {_TITLE} OPENDATA rectifié au 08-07-2024.xlsx",
        "a88a9fc13cc052c811c0532554fdc4257022334952146d448e58ef954e5be183",
    ),
    2024: (
        "2025-05-25",
        f"2025-05/25/2024 - {_TITLE} OPENDATA.xlsx",
        "3a2123796cdfff28053bad71443c35c89ba8d1f375d7c0143d8f844c23b50291",
    ),
    2025: (
        "2026-06-22",
        f"2026-06/22/2025 - {_TITLE} OPENDATA.xlsx",
        "56f08cf9000d439edad91a6a72442d6865002f2719c19bff2b093fe9b0f3d3b5",
    ),
}


def _read(year: int, url: str, expected: str) -> bytes:
    path = ROOT / f"{year}.{url.rsplit('.', 1)[1]}"
    if path.exists():
        with path.open("rb") as stream:
            raw = stream.read(_LIMIT + 1)
        if hashlib.sha256(raw).hexdigest() == expected:
            return raw
    time.sleep(0.5)
    with urlopen(url, timeout=45) as response:
        raw = bytes(response.read(_LIMIT + 1))
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Empreinte DGDDI {year} incorrecte. Vérifier la révision du relevé.")
    ROOT.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
        tmp.write(raw)
    Path(tmp.name).replace(path)
    return raw


def _amount(value: object) -> float | None:
    if value is None or value == "":
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"Montant DGDDI inattendu : {value!r}")
    # Discard only Excel's floating-point noise. Areas are reported down to 1 m².
    return round(float(value), 4)


def _records(year: int, rows: Sequence[Sequence[object]]) -> list[dict[str, Any]]:
    published, path, digest = _RELEASES[year]
    # The number of wine categories (and hence the last column) changes over time.
    if (
        len(rows) < 22
        or any(len(row) < 4 for row in rows)
        or not any(str(year) in str(cell) for row in rows[:10] for cell in row)
        or str(rows[18][2]).strip().lower() != "(ha)"
        or str(rows[18][-1]).strip().lower() != "(hl)"
        or not any(str(row[-1]).strip() == "TOTAL" for row in rows[10:18])
    ):
        raise ValueError(f"En-tête DGDDI {year} inattendu.")
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    url = BASE + quote(path)
    for row in rows[21:]:
        label = str(row[0]).strip()
        if label == "TOTAUX":
            return result
        if not label or (year == 2020 and label.startswith("67-68 ")):
            # One joint Alsace total cannot be assigned to either department.
            continue
        # The first nine department codes sometimes have a letter O for zero.
        code = label.split()[0].replace("O", "0")
        if not re.fullmatch(r"0[1-9]|1\d|2[A-B1-9]|[3-8]\d|9[0-5]", code) or code in seen:
            raise ValueError(f"Département DGDDI {year} inattendu ou répété : {label}")
        seen.add(code)
        area, production = _amount(row[2]), _amount(row[-1])
        if area is None and production is None:
            continue
        result.append(
            {
                "department": code,
                "year": year,
                "crop": "wine",
                "area": area,
                "production": production,
                "url": url,
                "sha256": digest,
                "published": published,
                "status": "final" if year == 2023 else "unknown",  # « Chiffres consolidés »
            }
        )
    raise ValueError(f"Relevé DGDDI {year} incomplet.")


def collect() -> list[dict[str, Any]]:
    """Read the fixed 2009–2025 editions, using the local cache when available."""
    from python_calamine import CalamineWorkbook

    result: list[dict[str, Any]] = []
    for year, (_, path, digest) in _RELEASES.items():
        raw = _read(year, BASE + quote(path), digest)
        with CalamineWorkbook.from_filelike(BytesIO(raw)) as workbook:
            sheet = workbook.get_sheet_by_index(0, load_merged_cells=False)
            result.extend(_records(year, sheet.to_python(skip_empty_area=False)))
    return result
