"""
Every outside service is off in tests. The variables are set before the app is
imported, and load_dotenv() never overrides them, so a real .env is not used.
"""

import os
import sys

os.environ.update({
    "GROQ_API_KEY": "test-key",
    "MONGO_URI": "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=1",
    "DASHBOARD_PASSWORD": "test-password",
    "TELEGRAM_ENABLED": "false",
    "TELEGRAM_TOKEN": "",
    "TWITTER_API_KEY": "",
    "TWITTER_API_SECRET": "",
    "REDDIT_CLIENT_ID": "",
    "REDDIT_CLIENT_SECRET": "",
})
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import feedparser
import httpx
import pytest
import tweepy

from app import db
from app.services import draft_store


@pytest.fixture(autouse=True)
def no_outside_services(monkeypatch, tmp_path):
    def blocked(*args, **kwargs):
        raise AssertionError("A test tried to reach an outside service")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(feedparser, "parse", blocked)
    monkeypatch.setattr(tweepy.Client, "create_tweet", blocked)

    # MongoDB counts as down, so the app uses its file fallback, in a temp folder.
    monkeypatch.setattr(db, "_db_retry_at", float("inf"))
    monkeypatch.setattr(db, "_local_seen", set())
    monkeypatch.setattr(db, "_SEEN_PATH", str(tmp_path / "seen_urls.txt"))
    monkeypatch.setattr(draft_store, "_mongo_retry_at", float("inf"))
    monkeypatch.setattr(draft_store, "_FILE_PATH", str(tmp_path / "drafts.json"))
