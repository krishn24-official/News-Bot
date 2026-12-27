import asyncio
from datetime import datetime, timezone
from http.client import RemoteDisconnected

import feedparser
import pytest

from app.services.listicle_extractor import extract_list_items
from app.sources import animecorner, animenewsnetwork, rss, studio_press

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>The Verge</title>
<entry><title>An old story</title><link href="https://example.com/old"/><id>1</id>
<published>2020-01-02T03:04:05-05:00</published><updated>2020-01-02T03:04:05-05:00</updated></entry></feed>"""

real_parse = feedparser.parse   # conftest blocks it inside tests


def test_atom_dates_are_read_instead_of_counting_as_now(monkeypatch):
    monkeypatch.setattr(feedparser, "parse", lambda url: real_parse(ATOM))
    articles = asyncio.run(rss.fetch_single_rss_source({"name": "The Verge", "url": "https://example.com/feed"}))
    assert articles[0]["published_at"] == datetime(2020, 1, 2, 8, 4, 5, tzinfo=timezone.utc)


@pytest.mark.parametrize("fetch", [
    animecorner.fetch_animecorner_news, animenewsnetwork.fetch_ann_news, studio_press.fetch_studio_press,
])
def test_a_dropped_connection_does_not_stop_the_cycle(monkeypatch, fetch):
    def dropped(url):
        raise RemoteDisconnected("Remote end closed connection without response")
    monkeypatch.setattr(feedparser, "parse", dropped)
    assert asyncio.run(fetch()) == []


def test_list_numbering_is_stripped():
    html = "<article><h2>16. Naruto</h2><h2>#15 - Bleach</h2><h2>14) Monster</h2></article>"
    assert asyncio.run(extract_list_items("https://example.com", raw_html=html)) == ["Naruto", "Bleach", "Monster"]
