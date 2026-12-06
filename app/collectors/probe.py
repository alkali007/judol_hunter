"""HTTP / DNS / TLS / WHOIS-style fingerprinting.

Emits: EVID_BASIC, EVID_ACTIVE, EVID_FINGERPRINT.

Uses the captured browser result + a best-effort httpx header probe.
Network calls are wrapped so a failure never aborts the run.
"""

from __future__ import annotations

import hashlib
import re
import socket
from urllib.parse import urljoin, urlparse

from ..models import Evidence
from .context import CollectorContext
from .util import unique_html

UA = "Mozilla/5.0 (compatible; JudolHunter/0.1; hackathon research)"


def _headers(url: str) -> tuple[dict[str, str], int | None, bytes | None]:
    try:
        import httpx

        with httpx.Client(
            timeout=12, follow_redirects=True, headers={"User-Agent": UA}
        ) as client:
            resp = client.get(url)
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return headers, resp.status_code, None
    except Exception:
        return {}, None, None


def _favicon_hash(base: str) -> str:
    try:
        import httpx

        with httpx.Client(timeout=10, headers={"User-Agent": UA}) as client:
            resp = client.get(urljoin(base, "/favicon.ico"))
            if resp.status_code == 200 and resp.content:
                return hashlib.md5(resp.content).hexdigest()
    except Exception:
        pass
    return ""


def collect(ctx: CollectorContext) -> list[Evidence]:
    browser = ctx.browser
    pages = list(ctx.pages.pages.values()) if ctx.pages else []
    if not browser and not pages:
        return []

    final_url = (
        getattr(browser, "final_url", None)
        or (pages[0].url if pages else f"https://{ctx.seed}/")
    )
    status = getattr(browser, "status", None) or (pages[0].status if pages else None)
    title = getattr(browser, "title", "") or ""
    screenshot = getattr(browser, "screenshot_path", None)
    host = urlparse(final_url).hostname or ctx.seed

    ip = ""
    try:
        ip = socket.gethostbyname(host)
    except Exception:
        ip = ""

    headers, http_status, _ = _headers(final_url)
    # A plain httpx request is bot-blocked by Cloudflare on most judol sites
    # (403 + server: cloudflare) even when the real browser rendered the page
    # fine. Keep the browser's status in that case and only fall back to the
    # static probe when we have nothing better.
    cf_blocked = http_status in (403, 503) and "cloudflare" in headers.get(
        "server", ""
    ).lower()
    if http_status and not (status and cf_blocked):
        status = http_status
    server = headers.get("server", "")
    cf_ray = headers.get("cf-ray", "")
    html = "\n".join(unique_html(ctx.pages.pages)) if ctx.pages else ""

    evidence: list[Evidence] = []

    evidence.append(
        Evidence(
            item_code="EVID_BASIC",
            page_key="active",
            summary=f"Situs aktif: {title or host} (HTTP {status})",
            data={
                "domain": host,
                "status": status or "-",
                "judul": title or "-",
                "screenshot": screenshot or "(tersimpan di raw/)",
            },
        )
    )

    evidence.append(
        Evidence(
            item_code="EVID_ACTIVE",
            page_key="active",
            summary=f"Aktif saat diperiksa (HTTP {status})",
            data={
                "final_url": final_url,
                "ip": ip or "-",
                "server": server or "-",
                "cf_ray": cf_ray or "-",
            },
        )
    )

    generator = re.search(
        r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', html, re.I
    )
    favicon = re.search(
        r'<link[^>]+rel=["\'](?:shortcut )?icon["\'][^>]+href=["\']([^"\']+)', html, re.I
    )
    cdn = "cloudflare" if (cf_ray or "cloudflare" in server.lower()) else "-"
    fav_hash = _favicon_hash(final_url)
    fp = {
        "server": server or "-",
        "cdn": cdn,
        "generator": generator.group(1) if generator else "-",
        "favicon": favicon.group(1) if favicon else "-",
        "favicon_md5": fav_hash or "-",
    }
    if any(value not in ("-", "") for value in fp.values()):
        evidence.append(
            Evidence(
                item_code="EVID_FINGERPRINT",
                page_key="active",
                summary="Fingerprint server/framework/CDN",
                data=fp,
            )
        )

    return evidence
