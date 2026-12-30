import pytest
from fastapi.testclient import TestClient

from orbitrisk.api.main import app


def test_catalog_parameters():
    client = TestClient(app)
    assert client.get("/v2/catalog").status_code == 401
    assert client.get("/v2/catalog/dataset-1/features").status_code == 401
    client.headers["X-API-Key"] = "dev-orbitrisk-key"
    for path in [
        "?start=2022-01-01&end=2021-01-01",
        "/dataset-1/features?bbox=1,2,0,3",
        "/dataset-1/features?limit=5001",
        "/dataset-1/features?bbox=nan,1,2,3",
    ]:
        assert client.get("/v2/catalog" + path).status_code == 422


@pytest.mark.parametrize(
    "line", ["2025-01-01,1,2,3", "2020-01-01,1,2,nan", "2020-01-01,181,2,0", "2020-01-01,1,2,"]
)
def test_invalid_measurement(line):
    pytest.importorskip("psycopg")
    from orbitrisk.catalog.ingest import Manifest, parse

    spec = Manifest.model_validate(
        dict(
            topic="rain",
            title="Synthetic",
            source="Test",
            source_url="https://example.org",
            license="test",
            territory="test",
            kind="measurement",
            start_date="2020-01-01",
            end_date="2022-12-31",
            unit="mm",
            files=["rain.csv"],
        )
    )
    with pytest.raises(ValueError):
        parse(("date,longitude,latitude,value\n" + line).encode(), spec)
