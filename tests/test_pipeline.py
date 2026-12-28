import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app import db
from app.services import draft_store, pipeline, x_poster

URL = "https://example.com/story"
FETCHERS = [name for name in vars(pipeline) if name.startswith("fetch_") and name.endswith(
    ("_news", "_press", "_trending", "_rss_sources"))]


@pytest.fixture
def cycle(monkeypatch):
    """Runs one cycle over a single article, with every source and the AI faked."""
    article = {
        "title": "Studio announces a new film", "url": URL + "?utm_source=rss", "source": "Deadline",
        "description": "", "published_at": datetime.now(timezone.utc) - timedelta(hours=1),
    }

    def returns(value):
        async def fake(*args, **kwargs):
            return value
        return fake

    for name in FETCHERS:
        monkeypatch.setattr(pipeline, name, returns([]))
    monkeypatch.setattr(pipeline, "fetch_all_rss_sources", returns([article]))
    monkeypatch.setattr(pipeline.trend_feed, "current_trends", returns([]))
    monkeypatch.setattr(pipeline, "fetch_html", returns(""))
    monkeypatch.setattr(pipeline, "fetch_full_article", returns("The whole article. " * 100))
    monkeypatch.setattr(pipeline, "generate_tweet", returns("A finished post"))
    monkeypatch.setattr(pipeline.asyncio, "sleep", returns(None))

    def run(category="Movies", failed=False):
        monkeypatch.setattr(pipeline, "classify_and_extract",
                            returns({"category": category, "entities": [], "failed": failed}))
        return asyncio.run(pipeline._run_pipeline_cycle())
    return run


def drafts():
    return asyncio.run(draft_store.list_drafts())


def test_article_becomes_one_draft_and_is_not_repeated(cycle):
    assert cycle() == 1
    assert [(d["account"], d["tweets"]) for d in drafts()] == [("hollywood", ["A finished post"])]
    assert db.url_seen_locally(URL)
    assert cycle() == 0
    assert len(drafts()) == 1


def test_article_is_kept_for_later_when_groq_fails(cycle):
    assert cycle(failed=True) == 0
    assert drafts() == []
    assert not db.url_seen_locally(URL)


def test_old_articles_are_dropped():
    now = datetime.now(timezone.utc)
    fresh = {"title": "new", "published_at": now - timedelta(hours=1)}
    old = {"title": "old", "published_at": now - timedelta(hours=25)}
    assert pipeline.filter_recent_articles([fresh, old, {"title": "no date"}]) == [fresh]


def test_links_are_removed_before_posting():
    assert x_poster.prepare_for_x(["Good news https://example.com/a", "https://example.com/b"]) == ["Good news"]


def test_one_broken_source_does_not_stop_the_cycle(cycle, monkeypatch):
    async def broken():
        raise RuntimeError("the site changed")

    async def hangs():
        await asyncio.Event().wait()

    monkeypatch.setattr(pipeline, "fetch_mal_news", broken)
    monkeypatch.setattr(pipeline, "fetch_imdb_news", hangs)
    monkeypatch.setattr(pipeline, "SOURCE_TIMEOUT_SECONDS", 0.05)
    assert cycle() == 1
