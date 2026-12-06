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
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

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
    "enable javascript and cookies to continue",
    "verifying you are human",
    "verify you are human",
)


@dataclass
class SiteCapture:
    result: BrowserResult
    pages: list[dict] = field(default_factory=list)  # {"url","html","kind"}
    deposit_screenshot: str | None = None


_DEPOSIT_RE = re.compile(r"deposit|payment|bayar|topup|isi-saldo|pembayaran", re.I)
_DEPOSIT_CLICK_RE = re.compile(r"deposit", re.I)
_DEPOSIT_SKIP_RE = re.compile(r"faq|help|bantuan|artikel|cara|panduan", re.I)


@dataclass
class BrowserResult:
    requested_url: str
    final_url: str
    redirects: list[str] = field(default_factory=list)
    status: int = 0
    title: str = ""
    html: str = ""
    cloudflare: bool = False
    challenge_solved: bool = False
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
            "challenge_solved": self.challenge_solved,
            "browser_channel": self.browser_channel,
            "har_path": self.har_path,
            "screenshot_path": self.screenshot_path,
        }


def _looks_cloudflare(title: str, html: str) -> bool:
    haystack = f"{title}\n{html[:200000]}".lower()
    return any(marker in haystack for marker in _CF_MARKERS)


def _har_redirects(har_path: Path) -> list[str]:
    """Main-document redirects only (ignores script/image sub-resource 3xx)."""
    try:
        data = json.loads(har_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return []
    urls: list[str] = []
    for entry in data.get("log", {}).get("entries", []):
        location = entry.get("response", {}).get("redirectURL")
        if not location:
            continue
        resource_type = entry.get("_resourceType")
        mime = (entry.get("response", {}).get("content", {}) or {}).get(
            "mimeType", ""
        )
        if resource_type is not None:
            if resource_type != "document":
                continue
        elif not mime.startswith("text/html"):
            continue
        urls.append(location)
    return urls


def _og_title(html: str) -> str:
    match = re.search(
        r"""<meta[^>]+property=["']og:title["'][^>]+content=["']([^"']+)""",
        html,
        re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else ""


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


# --- Cloudflare "Just a moment... / Tunggu sebentar..." handling -------------
# The Turnstile widget lives in a cross-origin iframe, so a mouse click from page
# JS cannot reach the checkbox. Keyboard navigation does: let the page load,
# press Tab until focus lands on the widget, then Space to tick "Verify you are
# human" and wait for Cloudflare to reload the real page.
_CF_CHALLENGE_URL_MARKERS = ("cf_chl", "challenge-platform", "/cdn-cgi/challenge")


def _is_challenge_url(url: str) -> bool:
    return any(marker in (url or "") for marker in _CF_CHALLENGE_URL_MARKERS)


def _page_looks_challenged(page) -> bool:
    """True while the current document is still the Cloudflare interstitial."""
    try:
        current = page.url
    except Exception:  # noqa: BLE001
        current = ""
    try:
        title = page.title()
    except Exception:  # noqa: BLE001
        title = ""
    try:
        html = page.content()[:200000]
    except Exception:  # noqa: BLE001
        html = ""
    if _is_challenge_url(current):
        return True
    if _looks_cloudflare(title, html):
        return not _has_real_content(html)
    return False


def _has_real_content(html: str) -> bool:
    """A cleared challenge has a real document (nav/main/body content), not just
    the spinner/snippet Cloudflare injects into the interstitial."""
    low = (html or "").lower()
    if any(tag in low for tag in ("<nav", "<main", "<article", "<footer", "<form")):
        return True
    return len(low) > 20000 and "challenge-platform" not in low[:5000]


def _focused_is_cf_widget(page) -> bool:
    """True when the focused element is the Turnstile iframe/checkbox."""
    try:
        return bool(
            page.evaluate(
                """() => {
                    const a = document.activeElement;
                    if (!a) return false;
                    const src = (a.src || '') + '';
                    if (a.tagName === 'IFRAME' && src.includes('challenges.cloudflare.com')) return true;
                    const id = (a.id || '').toLowerCase();
                    const cls = (a.className || '') + '';
                    return id.includes('cf-chl-widget') || cls.includes('cf-turnstile');
                }"""
            )
        )
    except Exception:  # noqa: BLE001
        return False


def _click_turnstile(page) -> bool:
    """Last resort: click the checkbox inside the cross-origin Turnstile frame.

    Playwright can drive cross-origin frames (unlike page JS), so this works on
    builds where the keyboard never lands on the widget.
    """
    selectors = (
        "iframe[src*='challenges.cloudflare.com']",
        "iframe[title*='challenge' i]",
        "iframe[title*='verify' i]",
    )
    for sel in selectors:
        try:
            frame = page.frame_locator(sel).first
            for inner in ("input[type='checkbox']", "#challenge-stage", "body"):
                try:
                    frame.locator(inner).first.click(timeout=2500)
                    return True
                except Exception:  # noqa: BLE001
                    continue
        except Exception:  # noqa: BLE001
            continue
    return False


def solve_cloudflare_challenge(
    page,
    *,
    tab_presses: int = 2,
    max_tabs: int = 14,
    load_wait_ms: int = 8000,
    solve_timeout_ms: int = 30000,
) -> bool:
    """Clear a Cloudflare Turnstile/interstitial via keyboard only.

    Sequence (as observed on real judol sites): let the challenge page finish
    loading -> Tab twice to focus the Turnstile checkbox -> Space to tick it ->
    wait until Cloudflare reloads the real page.

    Tab order differs per site (a footer link can steal focus), so after the
    scripted Tab x2 the widget is located by focus inspection, and a direct
    click inside the Turnstile frame is used as a last resort.

    Returns ``True`` when the page is no longer challenged. Never raises.
    """
    if not _page_looks_challenged(page):
        return True

    # 1) let the interstitial settle so the widget is actually focusable
    try:
        page.wait_for_load_state("domcontentloaded", timeout=load_wait_ms)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(load_wait_ms // 2)
    try:
        page.wait_for_selector(
            "iframe[src*='challenges.cloudflare.com'], "
            "#challenge-form, #challenge-stage, .cf-turnstile",
            timeout=load_wait_ms,
        )
    except Exception:  # noqa: BLE001
        pass

    solved = False
    for attempt in range(2):  # a second pass covers a re-served widget
        try:
            page.bring_to_front()
        except Exception:  # noqa: BLE001
            pass
        try:
            page.click("body")
        except Exception:  # noqa: BLE001
            pass
        page.wait_for_timeout(400)

        # 2) Tab to the Turnstile checkbox (Tab, Tab as observed).
        tabs = 0
        for _ in range(max(1, tab_presses)):
            page.keyboard.press("Tab")
            page.wait_for_timeout(250)
            tabs += 1
        if not _focused_is_cf_widget(page):
            # this site's tab order differs: walk focus until the widget is hit
            for _ in range(max(0, max_tabs - tabs)):
                page.keyboard.press("Tab")
                page.wait_for_timeout(200)
                if _focused_is_cf_widget(page):
                    break

        # 3) Space ticks "Verify you are human"; Enter submits the interstitial.
        page.keyboard.press("Space")
        page.wait_for_timeout(600)
        page.keyboard.press("Enter")

        # 4) wait for the challenge to clear and the real document to load
        waited = 0
        while waited < solve_timeout_ms // 2:
            page.wait_for_timeout(1000)
            waited += 1000
            if not _page_looks_challenged(page):
                solved = True
                break
        if solved:
            break

        # 5) keyboard did not land -> click inside the Turnstile frame instead
        if attempt == 0 and _click_turnstile(page):
            waited = 0
            while waited < solve_timeout_ms:
                page.wait_for_timeout(1000)
                waited += 1000
                if not _page_looks_challenged(page):
                    solved = True
                    break
            if solved:
                break

    # 6) let the real page finish loading (JS-heavy gambling front-ends)
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(1500)
    return solved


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
    solve_cf: bool = True,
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
    cf_solved = False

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

        if solve_cf and _page_looks_challenged(page):
            # Cloudflare interstitial: let it load, Tab x2 -> Space, wait for the
            # real page. Reload once afterwards so the capture reflects the real
            # document (status 200) rather than the 403 of the interstitial.
            cf_solved = solve_cloudflare_challenge(page)
            if cf_solved:
                try:
                    resp_after = page.reload(
                        wait_until="domcontentloaded", timeout=nav_timeout_ms
                    )
                    if resp_after is not None:
                        status = resp_after.status
                    try:
                        page.wait_for_load_state("networkidle", timeout=settle_ms)
                    except PlaywrightTimeout:
                        pass
                    page.wait_for_timeout(1200)
                except Exception:  # noqa: BLE001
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
        og_title = _og_title(html)
        if og_title:
            title = og_title
        try:
            page.screenshot(path=str(screenshot_path), full_page=True)
        except Exception:  # noqa: BLE001
            screenshot_path = None  # type: ignore[assignment]

        context.close()
        browser.close()

    server_redirects = _har_redirects(har_path)
    redirects = _unique([url] + server_redirects + navigations + [final_url])
    # ``cloudflare`` reflects the FINAL document: a cleared challenge is no
    # longer a blocker, so only an unrendered interstitial sets it.
    still_challenged = _looks_cloudflare(title, html) and not _has_real_content(html)

    return BrowserResult(
        requested_url=url,
        final_url=final_url,
        redirects=redirects,
        status=status,
        title=title,
        html=html,
        cloudflare=still_challenged,
        challenge_solved=cf_solved,
        browser_channel=used_channel,
        har_path=str(har_path) if har_path.exists() else None,
        screenshot_path=(
            str(screenshot_path)
            if screenshot_path and Path(screenshot_path).exists()
            else None
        ),
    )


def capture_site(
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
    max_deposit_pages: int = 2,
    solve_cf: bool = True,
) -> SiteCapture:
    """Capture the seed homepage AND the public deposit page(s)/modal.

    The deposit section is where bank/e-wallet/QRIS/VA numbers usually live;
    many sites render it via JS or a modal, so we click/navigate to it and
    capture the resulting DOM into ``pages`` so collectors can parse it.

    If the site answers with a Cloudflare interstitial ("Just a moment..."),
    ``solve_cloudflare_challenge`` lets it load, presses Tab twice + Space, and
    waits for the real page before any evidence is captured.
    """
    try:
        from playwright.sync_api import sync_playwright
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("playwright is not installed") from exc

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    har_path = out / "capture.har"
    screenshot_path = out / "screenshot.png"

    navigations: list[str] = [url]
    status = 0
    title = ""
    html = ""
    final_url = url
    pages: list[dict] = []
    deposit_shot: str | None = None
    home_navs: list[str] = [url]
    used_channel = channel or "chromium"
    cf_solved = False

    with sync_playwright() as pw:
        launch_args = (
            ["--no-sandbox", "--disable-dev-shm-usage"]
            if sys.platform.startswith("linux")
            else []
        )
        attempts: list[str | None] = [channel] if channel else [None]
        if channel and allow_chromium_fallback:
            attempts.append(None)
        browser = None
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
            raise RuntimeError(f"could not launch any browser: {last_exc}")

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
            extra_http_headers={"Accept-Language": "id-ID,id;q=0.9,en;q=0.8"},
        )
        page = context.new_page()

        def _on_nav(frame) -> None:
            if frame == page.main_frame and frame.url:
                navigations.append(frame.url)

        page.on("framenavigated", _on_nav)

        try:
            response = page.goto(
                url, wait_until="domcontentloaded", timeout=nav_timeout_ms, referer=referer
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

        if solve_cf and _page_looks_challenged(page):
            # Let the Cloudflare challenge load, Tab x2 -> Space, then wait for
            # the real page to replace the interstitial before capturing.
            cf_solved = solve_cloudflare_challenge(page)
            if cf_solved:
                try:
                    resp_after = page.goto(
                        page.url, wait_until="domcontentloaded", timeout=nav_timeout_ms
                    )
                    if resp_after is not None and resp_after.status:
                        status = resp_after.status
                    try:
                        page.wait_for_load_state("networkidle", timeout=settle_ms)
                    except PlaywrightTimeout:
                        pass
                    page.wait_for_timeout(1500)
                except Exception:  # noqa: BLE001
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
        og_title = _og_title(html)
        if og_title:
            title = og_title
        try:
            page.screenshot(path=str(screenshot_path), full_page=True)
        except Exception:  # noqa: BLE001
            screenshot_path = None  # type: ignore[assignment]

        pages.append({"url": final_url, "html": html, "kind": "home"})
        if final_url != url:
            pages.append({"url": url, "html": html, "kind": "home"})
        home_navs = list(navigations)

        captured_deposit = False

        # 1) click a "Deposit" menu/button on the homepage (usually opens a modal)
        for role in ("button", "link"):
            try:
                page.get_by_role(role, name=_DEPOSIT_CLICK_RE).first.click(timeout=4000)
                page.wait_for_timeout(1800)
                pages.append(
                    {"url": page.url, "html": page.content(), "kind": "deposit-modal"}
                )
                modal_shot = out / "deposit_modal.png"
                try:
                    page.screenshot(path=str(modal_shot), full_page=True)
                    deposit_shot = str(modal_shot)
                except Exception:  # noqa: BLE001
                    pass
                captured_deposit = True
                break
            except Exception:  # noqa: BLE001
                continue

        # return to homepage if the click navigated away
        if page.url != final_url:
            try:
                page.goto(final_url, wait_until="domcontentloaded", timeout=nav_timeout_ms)
            except Exception:  # noqa: BLE001
                pass

        # 2) navigate to deposit pages linked on the homepage (skip FAQ/help pages)
        dep_urls: list[str] = []
        for href in re.findall(r"""href\s*=\s*["']([^"'#]+)["']""", html, re.I):
            if not _DEPOSIT_RE.search(href) or _DEPOSIT_SKIP_RE.search(href):
                continue
            absolute = urljoin(final_url, href)
            if (
                urlparse(absolute).netloc == urlparse(final_url).netloc
                and absolute not in dep_urls
            ):
                dep_urls.append(absolute)

        for idx, dep in enumerate(dep_urls[:max_deposit_pages], start=1):
            try:
                page.goto(dep, wait_until="domcontentloaded", timeout=nav_timeout_ms)
                if solve_cf and _page_looks_challenged(page):
                    # deposit pages are protected by the same rule set
                    solve_cloudflare_challenge(page)
                try:
                    page.wait_for_load_state("networkidle", timeout=settle_ms)
                except PlaywrightTimeout:
                    pass
                page.wait_for_timeout(1200)
                pages.append(
                    {"url": page.url, "html": page.content(), "kind": f"deposit{idx}"}
                )
                nav_shot = out / f"deposit_{idx}.png"
                try:
                    page.screenshot(path=str(nav_shot), full_page=True)
                    if not deposit_shot:
                        deposit_shot = str(nav_shot)
                except Exception:  # noqa: BLE001
                    pass
                captured_deposit = True
            except PlaywrightTimeout:
                continue

        # 3) last resort: click any element containing "Deposit"
        if not captured_deposit:
            try:
                page.get_by_text(_DEPOSIT_CLICK_RE).first.click(timeout=5000)
                page.wait_for_timeout(1500)
                pages.append(
                    {"url": page.url, "html": page.content(), "kind": "deposit-modal"}
                )
                modal_shot = out / "deposit_modal.png"
                try:
                    page.screenshot(path=str(modal_shot), full_page=True)
                    deposit_shot = str(modal_shot)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass

        context.close()
        browser.close()

    server_redirects = _har_redirects(har_path)
    redirects = _unique([url] + server_redirects + home_navs + [final_url])
    still_challenged = _looks_cloudflare(title, html) and not _has_real_content(html)

    result = BrowserResult(
        requested_url=url,
        final_url=final_url,
        redirects=redirects,
        status=status,
        title=title,
        html=html,
        cloudflare=still_challenged,
        challenge_solved=cf_solved,
        browser_channel=used_channel,
        har_path=str(har_path) if har_path.exists() else None,
        screenshot_path=(
            str(screenshot_path)
            if screenshot_path and Path(screenshot_path).exists()
            else None
        ),
    )
    return SiteCapture(result=result, pages=pages, deposit_screenshot=deposit_shot)
