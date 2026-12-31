"""Authenticated local retrieval and job lifecycle, with no external requests."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import atlas as api
from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.timeseries import atlas

JOB = "/v2/atlas/job"
REPORTS = "/v2/atlas/reports"
QUERY = dict(
    name="Vallée",
    start=2018,
    end=2021,
    land=True,
    zone=dict(
        type="Feature",
        geometry=dict(type="Polygon", coordinates=[[[2, 45], [2.5, 45], [2, 46], [2, 45]]]),
    ),
)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITRISK_LOCAL_WORLD", "1")
    monkeypatch.setattr(atlas, "ROOT", tmp_path)
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    monkeypatch.setattr(api, "job", {})
    monkeypatch.setattr(api, "Thread", Mock())
    return TestClient(
        app,
        base_url="http://localhost",
        client=("127.0.0.1", 12345),
        headers={"X-API-Key": "dev-orbitrisk-key"},
    )


def test_atlas_local_authorization_and_invalid_requests(client, monkeypatch):
    assert TestClient(app).get(JOB).status_code == 401
    assert client.get(REPORTS, headers={"host": "example.org"}).status_code == 403
    assert client.post(JOB, json=QUERY | dict(start=2021)).status_code == 422
    assert client.get(JOB).json() == {}
    monkeypatch.delenv("ORBITRISK_LOCAL_WORLD")
    assert client.post(JOB, json=QUERY).status_code == 403
    assert client.get(REPORTS).status_code == 403


def test_atlas_queued_job_can_be_stopped(client):
    started = client.post(JOB, json=QUERY)
    assert started.status_code == 202
    assert client.post(JOB, json=QUERY).status_code == 409
    assert client.delete(JOB + "/wrong").status_code == 409
    assert client.delete(JOB + "/" + started.json()["id"]).json()["stopping"]
    api.process(atlas.Study(**QUERY))
    assert client.get(JOB).json()["state"] == "cancelled"
    assert client.get(REPORTS).json() == []


def test_atlas_history_reopens_json(client, monkeypatch):
    def collect(study, notify):
        notify(5, "Calcul")
        return {"query": study.model_dump(), "cells": [{"value": 57}], "land": None}

    monkeypatch.setattr(atlas, "collect", collect)
    client.post(JOB, json=QUERY)
    api.process(atlas.Study(**QUERY))
    state = client.get(JOB).json()
    assert state["state"] == "finished"
    (summary,) = client.get(REPORTS).json()
    assert summary["id"] == state["report"] and summary["count"] == 1
    url = REPORTS + "/" + summary["id"]
    assert client.get(url).json()["cells"] == [{"value": 57}]
    assert client.get(REPORTS + "/unknown").status_code == 404
    with atlas.archive() as db:
        db.execute("UPDATE reports SET data=?", (b"bad",))
    assert client.get(url).status_code == 500


def test_atlas_missing_observations_do_not_create_empty_archives(client, monkeypatch):
    monkeypatch.setattr(atlas, "collect", Mock(side_effect=ValueError("Indisponible")))
    client.post(JOB, json=QUERY)
    api.process(atlas.Study(**QUERY))
    state = client.get(JOB).json()
    assert state["state"] == "error" and state["detail"] == "Indisponible"
    assert client.get(REPORTS).json() == []
