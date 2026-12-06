"""Real-browser capture with Google Chrome via Playwright.

Why a browser (not httpx): judol / hacked sites often **cloak** — a redirect
fires only for a real browser (JS, meta-refresh, user-agent, language,
referer, cookies) and/or an Indonesian IP. Headless Chrome reveals the
final destination and the request chain.

Runs headless in CI (GitHub Actions runner has Google Chrome preinstalled).
Use ``channel="chrome"`` for the *real* Chrome, not bundled Chromium.

Never point this at a target from your own machine — run it in the sandbox
(GitHub Actions, or a self-hosted runner on an Indonesian VPS for geo-cloaking).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Mobile Safari/537.36"
)

_CF_MARKERS = (
    "just a moment",
    "attention required",
    "cf-browser-verification",
    "cf_chl",
    "__cf_chl",
    "checking your browser",
)


@dataclass
class BrowserResult:
    requested_url: str
    final_url: str
    redirects: list[str] = field(default_factory=list)
    status: int = 0
    title: str = ""
    html: str = ""
    cloudflare: bool = False
    browser_channel: str = ""
    har_path: str | None = None
    screenshot_path: str | None = None

    @property
    def final_host(self) -> str:
        return (urlparse(self.final_url).hostname or "").lower()

    def to_dict(self) -> dict:
        return {
            "requested_url": self.requested_url,
            "final_url": self.final_url,
            "final_host": self.final_host,
            "redirects": self.redirects,
            "status": self.status,
            "title": self.title,
            "cloudflare": self.cloudflare,
            "browser_channel": self.browser_channel,
            "har_path": self.har_path,
            "screenshot_path": self.screenshot_path,
        }


def _looks_cloudflare(title: str, html: str) -> bool:
    haystack = f"{title}\n{html[:200000]}".lower()
    return any(marker in haystack for marker in _CF_MARKERS)


def _har_redirects(har_path: Path) -> list[str]:
    try:
        data = json.loads(har_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return []
    urls: list[str] = []
    for entry in data.get("log", {}).get("entries", []):
        loc = entry.get("response", {}).get("redirectURL")
        if loc:
            urls.append(loc)
    return urls


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def capture(
    url: str,
    *,
    out_dir: Path | str,
    mobile: bool = False,
    locale: str = "id-ID",
    timezone_id: str = "Asia/Jakarta",
    referer: str = "https://www.google.com/",
    channel: str = "chrome",
    allow_chromium_fallback: bool = True,
    headless: bool = True,
    nav_timeout_ms: int = 45000,
    settle_ms: int = 3000,
) -> BrowserResult:
    """Navigate ``url`` in real Chrome, capture redirects + HAR + screenshot."""
    try:
        from playwright.sync_api import sync_playwright
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "playwright is not installed. Run `pip install playwright` "
            "and ensure Google Chrome is available."
        ) from exc

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    har_path = out / "capture.har"
    screenshot_path = out / "screenshot.png"

    navigations: list[str] = [url]
    status = 0
    title = ""
    html = ""
    final_url = url

    with sync_playwright() as pw:
        launch_args = (
            ["--no-sandbox", "--disable-dev-shm-usage"]
            if sys.platform.startswith("linux")
            else []
        )
        # Prefer real Google Chrome (channel="chrome"); fall back to Playwright's
        # bundled Chromium if Chrome isn't found (handles runner image differences).
        attempts: list[str | None] = [channel] if channel else [None]
        if channel and allow_chromium_fallback:
            attempts.append(None)
        browser = None
        used_channel = channel or "chromium"
        last_exc: Exception | None = None
        for attempt in attempts:
            try:
                browser = pw.chromium.launch(
                    channel=attempt, headless=headless, args=launch_args
                )
                used_channel = attempt or "chromium"
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        if browser is None:
            raise RuntimeError(
                f"could not launch any browser (tried {attempts}): {last_exc}. "
                "Ensure Google Chrome is installed, or run "
                "`python -m playwright install --with-deps chromium` for the fallback."
            )

        context = browser.new_context(
            user_agent=MOBILE_UA if mobile else DESKTOP_UA,
            locale=locale,
            timezone_id=timezone_id,
            viewport=(
                {"width": 412, "height": 915}
                if mobile
                else {"width": 1366, "height": 900}
            ),
            record_har_path=str(har_path),
            record_har_content="embed",
            extra_http_headers={
                "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
            },
        )
        page = context.new_page()

        def _on_nav(frame) -> None:
            if frame == page.main_frame and frame.url:
                navigations.append(frame.url)

        page.on("framenavigated", _on_nav)

        try:
            response = page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=nav_timeout_ms,
                referer=referer,
            )
            if response is not None:
                status = response.status
            try:
                page.wait_for_load_state("networkidle", timeout=settle_ms)
            except PlaywrightTimeout:
                pass
            page.wait_for_timeout(1500)
        except PlaywrightTimeout:
            pass

        final_url = page.url
        try:
            html = page.content()
        except Exception:  # noqa: BLE001
            html = ""
        try:
            title = page.title()
        except Exception:  # noqa: BLE001
            title = ""
        try:
            page.screenshot(path=str(screenshot_path), full_page=True)
        except Exception:  # noqa: BLE001
            screenshot_path = None  # type: ignore[assignment]

        context.close()
        browser.close()

    server_redirects = _har_redirects(har_path)
    redirects = _unique([url] + server_redirects + navigations + [final_url])
    challenge_seen = any(
        "cf_chl" in (hop or "") or "challenge-platform" in (hop or "")
        for hop in redirects
    )

    return BrowserResult(
        requested_url=url,
        final_url=final_url,
        redirects=redirects,
        status=status,
        title=title,
        html=html,
        cloudflare=_looks_cloudflare(title, html) or challenge_seen,
        browser_channel=used_channel,
        har_path=str(har_path) if har_path.exists() else None,
        screenshot_path=(
            str(screenshot_path)
            if screenshot_path and Path(screenshot_path).exists()
            else None
        ),
    )
