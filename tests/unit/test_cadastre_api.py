import csv
import io
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import cadastre
from orbitrisk.api.main import app

URL = "/v2/cadastre/compare"
HEADERS = {"X-API-Key": "dev-orbitrisk-key"}
REQUEST = {"commune": "33423", "before": "2020-01-01", "after": "2022-01-01"}


def test_cadastre_requires_api_key():
    assert TestClient(app).post(URL, json=REQUEST).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"before": "2022-01-01"},
        {"min_area_m2": -1},
        {"area": {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[]]}}},
        {"layer": "roads"},
    ],
)
def test_bad_request(change):
    assert TestClient(app).post(URL, headers=HEADERS, json=REQUEST | change).status_code == 422


def test_comparison_formats_and_coverage_error(monkeypatch):
    psycopg = pytest.importorskip("psycopg")

    class Session:
        def execute(self, query):
            pass

    monkeypatch.setattr(psycopg, "connect", lambda *a, **kw: nullcontext(Session()))

    def fake(conn, request):
        if request.commune == "00000":
            raise cadastre.CoverageError("Missing edition")
        return {
            "type": "FeatureCollection",
            "metadata": {"net_m2": 3, "sources": [], "area": None},
            "features": [],
        }

    monkeypatch.setattr(cadastre, "compare", fake)
    client = TestClient(app)
    response = client.post(URL, headers=HEADERS, json=REQUEST)
    assert response.headers["content-type"] == "application/geo+json"
    assert response.json()["metadata"]["net_m2"] == 3
    summary = client.post(URL + "?format=csv", headers=HEADERS, json=REQUEST)
    assert summary.headers["content-type"].startswith("text/csv")
    assert next(csv.DictReader(io.StringIO(summary.text)))["net_m2"] == "3"
    assert client.post(URL, headers=HEADERS, json=REQUEST | {"commune": "00000"}).status_code == 409
