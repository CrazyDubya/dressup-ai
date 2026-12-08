"""Shared pytest setup.

The API rate-limits each client address to RATE_LIMIT_REQUESTS requests an
hour, and every TestClient request comes from the same address. A full run
sends thousands of requests, so later tests got 429s instead of the response
they check. Each test starts with an empty limiter and a limit high enough for
the bulk test; the limiter itself still runs on every request.
"""
import pytest


@pytest.fixture(autouse=True)
def _reset_rate_limit(monkeypatch):
    try:
        import api
    except Exception:
        yield
        return
    api.rate_limit_storage.clear()
    monkeypatch.setattr(api, "RATE_LIMIT_REQUESTS", 100_000)
    yield
    api.rate_limit_storage.clear()
