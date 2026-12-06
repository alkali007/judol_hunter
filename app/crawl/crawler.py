"""Public-page crawler.

Static BFS over same-site ``href`` links (stdlib regex + httpx). This is the
"crawling" half of discovery. The "network interception" half — capturing
XHR/fetch, tracker calls and redirect chains — lives in :func:`capture_har`
and needs Playwright (optional dependency).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlparse

import httpx

LINK_RE = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", re.IGNORECASE)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 JudolHunter/0.1 (hackathon research)"
)


@dataclass
class Page:
    url: str
    status: int
    html: str
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class CrawlResult:
    pages: dict[str, Page] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.pages)

    def by_class(self, klass: str) -> list[Page]:
        from .page_classify import classify

        return [p for p in self.pages.values() if classify(p.url, p.html) == klass]


def _norm(url: str) -> str:
    clean, _ = urldefrag(url)
    return clean.rstrip()


def _same_site(base: str, url: str) -> bool:
    return urlparse(base).netloc == urlparse(url).netloc


def crawl(
    start_url: str,
    *,
    max_depth: int = 2,
    max_pages: int = 50,
    timeout: float = 15.0,
    client: httpx.Client | None = None,
) -> CrawlResult:
    """Breadth-first crawl of same-site links starting at ``start_url``."""
    owns_client = client is None
    http = client or httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )
    result = CrawlResult()
    queue: list[tuple[str, int]] = [(start_url, 0)]
    seen: set[str] = set()
    try:
        while queue and len(result.pages) < max_pages:
            url, depth = queue.pop(0)
            url = _norm(url)
            if url in seen:
                continue
            seen.add(url)
            try:
                resp = http.get(url)
            except httpx.HTTPError:
                continue
            result.pages[url] = Page(
                url=url,
                status=resp.status_code,
                html=resp.text,
                headers=dict(resp.headers),
            )
            if depth >= max_depth or resp.status_code != 200:
                continue
            for href in LINK_RE.findall(resp.text):
                nxt = _norm(urljoin(url, href))
                scheme = urlparse(nxt).scheme
                if (
                    scheme in ("http", "https")
                    and _same_site(start_url, nxt)
                    and nxt not in seen
                ):
                    queue.append((nxt, depth + 1))
    finally:
        if owns_client:
            http.close()
    return result


def capture_har(
    start_url: str,
    *,
    out_dir: str | None = None,
    out_path: str | None = None,
    channel: str = "chrome",
) -> str:
    """Capture requests (redirects/XHR/trackers) via real Chrome.

    Thin wrapper over :func:`app.crawl.browser.capture`. Returns the HAR path.
    """
    from pathlib import Path

    from .browser import capture

    directory = Path(out_dir) if out_dir else (
        Path(out_path).parent if out_path else Path(".")
    )
    result = capture(start_url, out_dir=directory, channel=channel)
    if result.har_path is None:
        raise RuntimeError("HAR capture failed (no HAR written)")
    if out_path and Path(result.har_path) != Path(out_path):
        Path(out_path).write_bytes(Path(result.har_path).read_bytes())
        return out_path
    return result.har_path
