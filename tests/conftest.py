"""The API fixtures exercise the local pilot with its public development key."""

import pytest

from orbitrisk.config import get_settings


@pytest.fixture(scope="session", autouse=True)
def local_pilot():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("ORBITRISK_ENV", "local")
        env.setenv("ORBITRISK_API_KEYS", "dev-orbitrisk-key")
        get_settings.cache_clear()
        yield
    get_settings.cache_clear()
