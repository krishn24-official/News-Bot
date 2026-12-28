"""
Safe downloads
──────────────
For addresses that come from outside (articles posted on Reddit or Hacker News,
their og:image). Three rules:

  * Only public addresses. A link, or a page it redirects to, must not make the
    server read its own network. The connection goes to the address that was
    checked, so a second DNS answer cannot change it.
  * A size limit, applied while downloading. The free server has 512 MB.
  * A time limit for the whole download, not only for each chunk.
"""

import asyncio
import ipaddress
import socket
from dataclasses import dataclass

import httpx

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
MAX_REDIRECTS = 5


class DownloadError(Exception):
    pass


class BlockedAddress(DownloadError):
    pass


class TooLarge(DownloadError):
    pass


@dataclass
class Download:
    status: int
    content_type: str
    body: bytes
    encoding: str
    truncated: bool = False

    @property
    def text(self) -> str:
        try:
            return self.body.decode(self.encoding, errors="replace")
        except LookupError:   # the site names an encoding Python does not know
            return self.body.decode("utf-8", errors="replace")


def _public_address(host: str, port: int) -> str:
    """The address to connect to. Every address the name has must be public."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        addresses = [ipaddress.ip_address(info[4][0].split("%", 1)[0]) for info in infos]
    except (OSError, UnicodeError, ValueError) as e:
        raise BlockedAddress(f"cannot find {host}") from e
    if not addresses or not all((getattr(a, "ipv4_mapped", None) or a).is_global for a in addresses):
        raise BlockedAddress(f"{host} is not a public address")
    # IPv4 first: many hosts have no IPv6 route
    return str(next((a for a in addresses if a.version == 4), addresses[0]))


async def download(url: str, *, max_bytes: int, timeout: float = 15.0, truncate: bool = False) -> Download:
    """
    GETs a public URL, following redirects. Past max_bytes it raises TooLarge,
    or keeps the first part when truncate is on. Raises DownloadError or
    httpx.HTTPError.
    """
    try:
        async with asyncio.timeout(timeout):
            return await _download(url, max_bytes, timeout, truncate)
    except TimeoutError as e:
        raise DownloadError(f"no complete answer in {timeout:.0f} s") from e
    except httpx.InvalidURL as e:
        raise DownloadError("not a valid address") from e


async def _download(url: str, max_bytes: int, timeout: float, truncate: bool) -> Download:
    # trust_env=False: through a proxy the address check would not mean anything
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        target = httpx.URL(url)
        for _ in range(MAX_REDIRECTS + 1):
            if target.scheme not in {"http", "https"} or not target.host:
                raise BlockedAddress("only http and https links are allowed")
            port = target.port or (443 if target.scheme == "https" else 80)
            address = await asyncio.to_thread(_public_address, target.host, port)
            request = client.build_request(
                "GET", target.copy_with(host=address),
                headers={"Host": target.netloc.decode("ascii"), "User-Agent": USER_AGENT},
                # The certificate is still checked against the site's name.
                extensions={"sni_hostname": target.raw_host.decode("ascii")},
            )
            response = await client.send(request, stream=True)
            try:
                if response.is_redirect and response.headers.get("location"):
                    target = target.join(response.headers["location"])
                    continue
                kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        if not truncate:
                            raise TooLarge(f"more than {max_bytes} bytes")
                        return Download(response.status_code, kind, bytes(body[:max_bytes]),
                                        response.encoding or "utf-8", truncated=True)
                return Download(response.status_code, kind, bytes(body), response.encoding or "utf-8")
            finally:
                await response.aclose()
    raise DownloadError("too many redirects")
