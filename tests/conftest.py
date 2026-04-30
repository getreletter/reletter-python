import os

import pytest


@pytest.fixture(autouse=True)
def isolate_env(monkeypatch):
    """Don't let an ambient RELETTER_API_KEY in the user's shell leak into
    tests that explicitly want it absent."""
    monkeypatch.delenv("RELETTER_API_KEY", raising=False)


@pytest.fixture
def api_key():
    return "test_key_abc"
