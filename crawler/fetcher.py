import random
import time
import urllib.robotparser
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

import httpx

from .config import USER_AGENT


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    status: int = 0
    content_type: str = ""
    body: bytes = b""
    etag: Optional[str] = None
    last_modified: Optional[str] = None
    not_modified: bool = False
    error: Optional[str] = None


class Fetcher:
    """Polite fetcher: custom UA, robots.txt, per-request delay, retries with backoff, conditional GET."""

    def __init__(self, client=None, delay=1.0, retries=3, respect_robots=True, ua=USER_AGENT):
        self.client = client or httpx.Client(headers={"User-Agent": ua, "Accept-Language": "en-IN,en;q=0.9"},
                                             follow_redirects=True, timeout=25)
        self.ua, self.delay, self.retries, self.respect_robots = ua, delay, retries, respect_robots
        self._last = 0.0
        self._robots = {}

    def _sleep(self, s):
        time.sleep(s)

    def _throttle(self):
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            self._sleep(wait)
        self._last = time.monotonic()

    def _allowed(self, url):
        if not self.respect_robots:
            return True
        host = urlsplit(url).netloc
        if host not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(f"https://{host}/robots.txt", headers={"User-Agent": self.ua})
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self._robots[host] = rp
        return self._robots[host].can_fetch(self.ua, url)

    def get(self, url, etag=None, last_modified=None) -> FetchResult:
        if not self._allowed(url):
            return FetchResult(url, error="blocked_by_robots")
        headers = {"User-Agent": self.ua}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        err = None
        for attempt in range(self.retries + 1):
            self._throttle()
            try:
                r = self.client.get(url, headers=headers)
            except httpx.HTTPError as e:
                err = f"{type(e).__name__}: {e}"
            else:
                if r.status_code in (429, 500, 502, 503, 504):
                    err = f"http_{r.status_code}"
                    ra = r.headers.get("Retry-After", "")
                    if ra.isdigit():
                        self._sleep(min(int(ra), 30))
                else:
                    return FetchResult(url, str(r.url), r.status_code, r.headers.get("content-type", ""), r.content,
                                       r.headers.get("etag"), r.headers.get("last-modified"), r.status_code == 304)
            if attempt < self.retries:
                self._sleep(self.delay * (2 ** attempt) + random.random() * 0.3)   # exponential backoff + jitter
        return FetchResult(url, error=err or "unknown")
