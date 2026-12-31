import hashlib
from io import BytesIO
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from orbitrisk.catalog import harvest
from orbitrisk.catalog import harvest_grain as saa

WHEAT = "03 - Total blé tendre (01 + 02)"
IRRIGATED = "14 - Maïs grain irrigué"
RAINFED = "15 - Maïs grain non irrigué"
POTATO = "06 - Pommes de terre de consommation (04 + 05)"
CARROT = "46 - Total carottes (44 + 45)"


def line(name, area, production, code="033"):
    # A deliberately different REND value verifies that only SURF and PROD are used.
    return (
        ("region", f"{code} - Département", name, "1")
        + (area,) * 16
        + (999,) * 16
        + (production,) * 16
    )


def test_departmental_grain_sum_in_quintals_excludes_seed_and_durum():
    rows = [
        saa.HEADERS,
        line(WHEAT, 4600, 234600),
        line("06 - Total blé dur (04 + 05)", 100, 6000),
        line(IRRIGATED, 12140, 1396100),
        line(RAINFED, 8270, 578900),
        line("17 - Maïs semence", 3330, 113220),
        line(WHEAT, 0, 0, "974"),
    ]
    data = harvest.normalize(saa._parse("COP", rows))
    assert len(data.records) == 32
    assert {r.department for r in data.records} == {"33"}
    maize, wheat = [r for r in data.records if r.year == 2025]
    assert (maize.crop, maize.area, maize.production) == ("maize", 20410, 197500)
    assert (wheat.crop, wheat.area, wheat.production) == ("wheat", 4600, 23460)
    (source,) = data.sources.values()
    assert source.status == "final" and source.published is None
    assert source.sha256 == saa.SHA256 and source.url == saa.URL


def test_total_carrots_even_when_components_unavailable_and_consumption_potato():
    carrots = saa._parse(
        "LEG",
        [
            saa.HEADERS,
            line("44 - Carottes pour le frais", 0, 0),
            line("45 - Carottes pour l'industrie", 0, 0),
            line(CARROT, 2595, 1012050),
        ],
    )
    assert carrots[0]["year"] == 2010 and carrots[0]["production"] == 101205
    potatoes = saa._parse(
        "PDT",
        [
            saa.HEADERS,
            line("03 - Pommes de terre de féculerie", 100, 9000),
            line(POTATO, 10, 555, "02A"),
            line(POTATO, 0, 0, "001"),
        ],
    )
    assert {r["department"] for r in potatoes} == {"01", "2A"}
    assert potatoes[0]["area"] == potatoes[0]["production"] == 0
    assert potatoes[-1]["production"] == 55.5


def test_blank_component_is_not_a_zero_and_layout_is_checked():
    rows = [saa.HEADERS, line(WHEAT, 3, 200), line(IRRIGATED, 10, None), line(RAINFED, 2, 80)]
    data = saa._parse("COP", rows)
    assert all(r["area"] == 12 and r["production"] is None for r in data if r["crop"] == "maize")
    with pytest.raises(ValueError, match="incomplète"):
        saa._parse("COP", rows[:-1])
    with pytest.raises(ValueError, match="répété"):
        saa._parse("COP", rows + [rows[-1]])
    with pytest.raises(ValueError, match="Colonnes"):
        saa._parse("COP", rows[1:])
    for bad in (True, -3, float("nan"), "s"):
        with pytest.raises(ValueError, match="Mesure"):
            saa._parse("PDT", [saa.HEADERS, line(POTATO, bad, 30)])


def test_import_archive_pinned_integrity_and_offline_reuse(monkeypatch, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook(write_only=True)
    for sheet, names in {
        "COP": [WHEAT, IRRIGATED, RAINFED],
        "PDT": [POTATO],
        "LEG": [CARROT],
    }.items():
        tab = book.create_sheet(sheet)
        for _ in range(5):
            tab.append(["note"])
        tab.append(saa.HEADERS)
        for name in names:
            tab.append(line(name, 3, 100, "001"))
    content = BytesIO()
    book.save(content)
    zipped = BytesIO()
    with ZipFile(zipped, "w") as archive:
        archive.writestr(saa.WORKBOOK, content.getvalue())
    raw = zipped.getvalue()
    opener = Mock(return_value=BytesIO(raw))
    monkeypatch.setattr(saa, "ROOT", tmp_path)
    monkeypatch.setattr(saa, "SHA256", hashlib.sha256(raw).hexdigest())
    monkeypatch.setattr(saa, "urlopen", opener)
    with pytest.raises(ValueError, match="Couverture"):
        saa.collect()
    monkeypatch.setattr(saa, "DEPARTMENTS", {"01", "75"})
    assert len(saa.collect()) == 64
    opener.assert_called_once()
    path = next(tmp_path.glob("*.zip"))
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="Empreinte"):
        saa.collect()
