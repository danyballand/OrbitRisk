from datetime import date
from pathlib import Path

import pytest

from orbitrisk.schemas.releases import ReleaseManifest

PILOT = Path(__file__).resolve().parents[2] / "examples/cadastre_pilot.json"


def test_cadastre_inventory():
    manifest = ReleaseManifest.model_validate_json(PILOT.read_text())
    counts = {(r.commune, r.edition, r.layer): r.feature_count for r in manifest.releases}
    assert len(counts) == 16
    for commune in ["33423", "33281"]:
        for edition in [date(y, 1, 1) for y in (2020, 2022, 2024)] + [date(2025, 12, 1)]:
            for layer in ("batiments", "parcelles"):
                assert counts[commune, edition, layer] > 0
    assert counts["33423", date(2020, 1, 1), "batiments"] == 1302
    assert counts["33423", date(2022, 1, 1), "batiments"] == 1298


def test_reject_duplicate_release_and_unexpected_file(tmp_path):
    manifest = ReleaseManifest.model_validate_json(PILOT.read_text())
    first = manifest.releases[0]
    with pytest.raises(ValueError, match="Duplicate"):
        ReleaseManifest(source="test", license="test", releases=(first, first))
    file = tmp_path / "release.gz"
    file.write_bytes(b"unexpected content")
    with pytest.raises(ValueError, match="digest"):
        first.verify_file(file)


def test_dated_boundary_pins_for_each_pilot_edition():
    masks = ReleaseManifest.model_validate_json(
        PILOT.with_name("cadastre_boundaries.json").read_text()
    )
    pilot = ReleaseManifest.model_validate_json(PILOT.read_text())
    assert {(r.commune, r.edition) for r in masks.releases} == {
        (r.commune, r.edition) for r in pilot.releases
    }
    assert all(r.layer == "communes" and r.feature_count == 1 for r in masks.releases)
    assert masks.source == pilot.source
