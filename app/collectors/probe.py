"""HTTP / DNS / TLS fingerprinting.

Emits: EVID_BASIC, EVID_ACTIVE, EVID_FINGERPRINT.

Uses the captured browser result, a best-effort httpx header probe, our own TLS
handshake (:mod:`app.discovery.infra`, the crt.sh replacement) and a scan record
we assemble ourselves (the urlscan.io replacement). Network calls are wrapped so
a failure never aborts the run.
"""

from __future__ import annotations

import hashlib
import re
import socket
from urllib.parse import urljoin, urlparse

from ..discovery.infra import scan_record, tls_certificate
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
    ctx.add_source("socket/DNS (resolusi IP)")

    headers, http_status, _ = _headers(final_url)
    ctx.add_source("httpx (probe header HTTP)")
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

    # Own TLS handshake: the certificate (issuer/SAN/validity) is our crt.sh
    # replacement — no third-party scanner has to learn about the target.
    cert = tls_certificate(host)
    ctx.tls = cert
    ctx.add_source("Python ssl (handshake TLS + daftar SAN sertifikat)")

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

    # Scan record assembled from our own artefacts + handshake (urlscan.io
    # replacement); every row is reproducible from submissions/<seed>/raw/.
    evidence.append(
        Evidence(
            item_code="EVID_ACTIVE",
            page_key="active",
            summary=f"Aktif saat diperiksa (HTTP {status})",
            data=scan_record(
                final_url=final_url,
                title=title,
                status=status if status else "-",
                ip=ip,
                server=server,
                redirects=getattr(browser, "redirects", None),
                tls=cert,
                har_path=getattr(browser, "har_path", None),
                screenshot_path=screenshot,
            )
            | {"cf_ray": cf_ray or "-"},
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
        "tls_penerbit": cert.get("issuer") or "-",
        "tls_berlaku_sampai": (cert.get("not_after") or "-")
        + (
            f" ({cert['days_left']} hari)"
            if isinstance(cert.get("days_left"), int)
            else ""
        ),
        "tls_sha256": cert.get("sha256") or "-",
        # SAN list == what crt.sh would show: every hostname on this cert
        "tls_san": ", ".join(cert.get("sans", [])) or "-",
        "tls_validasi": "lolos" if cert.get("valid") else f"gagal ({cert.get('error') or '-'})",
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
