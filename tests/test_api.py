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


def act(client, draft_id, action):
    return client.post(f"/api/drafts/{draft_id}/{action}", headers=KEY)


def test_a_draft_you_posted_yourself_can_be_moved_back(client):
    draft_id = make_draft()
    assert act(client, draft_id, "done").json()["draft"]["posted_at"]
    assert act(client, draft_id, "done").status_code == 200   # a second tap is harmless
    assert act(client, draft_id, "skip").status_code == 409
    restored = act(client, draft_id, "restore").json()["draft"]
    assert restored["status"] == "pending" and restored["posted_at"] is None


def test_a_draft_posted_by_the_app_is_never_offered_again(client):
    draft_id = make_draft()
    asyncio.run(draft_store.update_draft(draft_id, status="posting"))
    assert act(client, draft_id, "restore").status_code == 409
    assert act(client, draft_id, "skip").status_code == 409
    asyncio.run(draft_store.update_draft(draft_id, status="posted", post_url="https://x.com/a/status/1"))
    refused = act(client, draft_id, "restore")
    assert refused.status_code == 409 and "already on X" in refused.json()["detail"]


def test_unknown_draft_is_404(client):
    assert act(client, "nope", "skip").status_code == 404


def test_news_is_limited(client, monkeypatch):
    asked = []

    async def fake(limit, skip):
        asked.append((limit, skip))
        return []

    monkeypatch.setattr(main, "get_all_news", fake)
    assert client.get("/news", headers=KEY).status_code == 200
    assert client.get("/news?limit=5000", headers=KEY).status_code == 422
    assert asked == [(100, 0)]
