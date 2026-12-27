import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.services import draft_store

KEY = {"X-Dashboard-Key": "test-password"}


@pytest.fixture
def client():
    return TestClient(main.app)   # not used as a context manager: startup jobs must not run


def make_draft():
    return asyncio.run(draft_store.create_draft("anime", ["A post"], title="A title"))


def test_ping_is_public(client):
    assert client.get("/ping").json()["status"] == "alive"


@pytest.mark.parametrize("headers", [{}, {"X-Dashboard-Key": "wrong"}])
def test_api_needs_the_password(client, headers):
    assert client.get("/api/drafts", headers=headers).status_code == 401
    assert client.post("/api/run", headers=headers).status_code == 401


def test_api_is_closed_when_no_password_is_set(client, monkeypatch):
    monkeypatch.setattr(main, "DASHBOARD_PASSWORD", "")
    assert client.get("/api/drafts", headers=KEY).status_code == 503


def test_draft_moves_from_pending_to_skipped(client):
    draft_id = make_draft()
    assert [d["id"] for d in client.get("/api/drafts", headers=KEY).json()["drafts"]] == [draft_id]
    assert client.post(f"/api/drafts/{draft_id}/skip", headers=KEY).json()["draft"]["status"] == "skipped"
    assert client.get("/api/drafts", headers=KEY).json()["drafts"] == []


def test_posting_is_refused_without_x_tokens(client):
    draft_id = make_draft()
    assert client.post(f"/api/drafts/{draft_id}/post", headers=KEY).status_code == 400
