from __future__ import annotations

from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

import main
import shortage_store
from origin_guard import OriginGuardMiddleware

ALLOWED = "http://localhost:3000"
FOREIGN = "http://evil.example"
LOCAL = "http://127.0.0.1"
AGENT_PATH = "/copilotkit/agents/pharma_shortage_agent"
RESET_PATH = "/api/shortages/reset"


class _SpyStore:
    """Counts resets, so a refused request is told from an applied one."""

    def __init__(self) -> None:
        self.resets = 0

    def reset(self) -> None:
        self.resets += 1


def _client(monkeypatch):
    store = _SpyStore()
    monkeypatch.setattr(shortage_store, "_store", store)
    return TestClient(main.app, base_url=LOCAL), store


def test_reset_with_a_foreign_origin_is_refused_and_changes_nothing(monkeypatch):
    client, store = _client(monkeypatch)
    response = client.post(RESET_PATH, headers={"Origin": FOREIGN, "Content-Type": "text/plain"})
    assert response.status_code == 403
    assert response.json() == {"detail": "Origin not allowed"}
    assert store.resets == 0


def test_reset_with_the_allowed_origin_goes_through(monkeypatch):
    client, store = _client(monkeypatch)
    assert client.post(RESET_PATH, headers={"Origin": ALLOWED}).status_code == 200
    assert store.resets == 1


def test_reset_without_an_origin_goes_through(monkeypatch):
    client, store = _client(monkeypatch)
    assert client.post(RESET_PATH).status_code == 200
    assert store.resets == 1


def test_a_read_with_a_foreign_origin_is_unchanged(monkeypatch):
    client, _ = _client(monkeypatch)
    assert client.get("/health", headers={"Origin": FOREIGN}).status_code == 200


def test_a_foreign_origin_is_refused_on_the_run_endpoint_before_any_model_call(monkeypatch):
    client, _ = _client(monkeypatch)
    response = client.post(AGENT_PATH, json={}, headers={"Origin": FOREIGN})
    assert response.status_code == 403


def test_preflight_from_the_allowed_origin_still_works():
    response = TestClient(main.app, base_url=LOCAL).options(
        RESET_PATH,
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


def test_the_guard_is_installed_with_the_same_origins_as_cors():
    guard = next(m for m in main.app.user_middleware if m.cls is OriginGuardMiddleware)
    assert guard.kwargs["allowed_origins"] == main.ALLOWED_ORIGINS
    cors = next(m for m in main.app.user_middleware if m.cls is CORSMiddleware)
    assert cors.kwargs["allow_origins"] == main.ALLOWED_ORIGINS


def test_foreign_host_is_refused(monkeypatch):
    _client(monkeypatch)
    # The spy store cannot serve signals: a 500 still shows the request got past the host check.
    client = TestClient(main.app, base_url=LOCAL, raise_server_exceptions=False)
    path = "/api/shortages/signals"
    assert client.get(path, headers={"host": "evil.example"}).status_code == 400
    assert client.get(path, headers={"host": "localhost:8123"}).status_code != 400
    assert client.get(path, headers={"host": "127.0.0.1:8123"}).status_code != 400


def test_docs_are_not_served(monkeypatch):
    client, _ = _client(monkeypatch)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
