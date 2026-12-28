import asyncio

import httpx
import pytest

from app.services import article_fetcher, safe_http

CLIENT = httpx.AsyncClient
ADDRESSES = {"site.example": "93.184.216.34", "internal.example": "10.0.0.5",
             "mapped.example": "::ffff:127.0.0.1", "127.0.0.1": "127.0.0.1"}


@pytest.fixture
def serve(monkeypatch):
    def getaddrinfo(host, port, **kwargs):
        return [(2, 1, 6, "", (ADDRESSES[host], port))]

    def use(handler):
        monkeypatch.setattr(safe_http.socket, "getaddrinfo", getaddrinfo)
        monkeypatch.setattr(httpx, "AsyncClient",
                            lambda **kwargs: CLIENT(transport=httpx.MockTransport(handler), **kwargs))
    return use


def get(url, **kwargs):
    return asyncio.run(safe_http.download(url, **{"max_bytes": 1000, **kwargs}))


def test_connects_to_the_checked_address_but_asks_for_the_site(serve):
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers["host"], request.extensions["sni_hostname"]))
        return httpx.Response(200, text="hello")

    serve(handler)
    assert get("https://site.example/a").text == "hello"
    assert seen == [("93.184.216.34", "site.example", "site.example")]


@pytest.mark.parametrize("url", ["http://internal.example/", "http://mapped.example/", "http://127.0.0.1/",
                                 "file:///etc/passwd"])
def test_internal_addresses_are_refused(serve, url):
    serve(lambda request: pytest.fail("must not be requested"))
    with pytest.raises(safe_http.BlockedAddress):
        get(url)


def test_a_redirect_to_an_internal_address_is_refused(serve):
    def handler(request):
        assert request.headers["host"] == "site.example"
        return httpx.Response(302, headers={"location": "http://internal.example/secret"})

    serve(handler)
    with pytest.raises(safe_http.BlockedAddress):
        get("http://site.example/")


def test_size_limit_applies_while_downloading(serve):
    async def endless():
        while True:
            yield b"a" * 400

    serve(lambda request: httpx.Response(200, content=endless()))
    with pytest.raises(safe_http.TooLarge):
        get("http://site.example/")
    page = get("http://site.example/", truncate=True)
    assert page.truncated and len(page.body) == 1000


def test_time_limit_covers_the_whole_download(serve):
    async def trickle():
        while True:
            await asyncio.sleep(0.02)
            yield b"a"

    serve(lambda request: httpx.Response(200, content=trickle()))
    with pytest.raises(safe_http.DownloadError, match="no complete answer"):
        get("http://site.example/", timeout=0.1)


def test_fetch_html_never_raises(serve):
    serve(lambda request: httpx.Response(200, text="<p>ok</p>"))
    assert asyncio.run(article_fetcher.fetch_html("http://site.example/")) == "<p>ok</p>"
    assert asyncio.run(article_fetcher.fetch_html("http://internal.example/")) == ""
    assert asyncio.run(article_fetcher.fetch_html("not a link")) == ""
