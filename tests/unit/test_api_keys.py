"""Exercise authentication without contacting a data provider."""

import pytest
from fastapi.testclient import TestClient

from orbitrisk.api import auth
from orbitrisk.api.main import app
from orbitrisk.config import Settings


@pytest.mark.parametrize(
    ("environment", "keys", "allowed"),
    [
        (None, None, set()),
        ("production", None, set()),
        ("staging", " dev-orbitrisk-key , custom-key ", {"custom-key"}),
        ("production", "dev-orbitrisk-key", set()),
        ("local", None, {"dev-orbitrisk-key"}),
        ("local", "", set()),
        ("local", "custom-key", {"custom-key"}),
    ],
)
def test_api_key_policy(monkeypatch, environment, keys, allowed):
    for name, value in (("ORBITRISK_ENV", environment), ("ORBITRISK_API_KEYS", keys)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    settings = Settings(_env_file=None)
    assert settings.api_key_set == allowed
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    monkeypatch.setattr(auth, "api_rate_limiter", auth.InMemoryRateLimiter())
    client = TestClient(app)
    for key in ("dev-orbitrisk-key", "custom-key"):
        response = client.get("/v1/risk/quote/jobs/absent", headers={"X-API-Key": key})
        # Only an authenticated request reaches the job lookup.
        assert response.status_code == (404 if key in allowed else 403)
