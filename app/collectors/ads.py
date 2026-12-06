"""Advertising / tracker audit.

Emits: ADS_NETWORK, ADS_AUDIT, ADS_REDIRECT, ADS_STORE.

Reads the captured page HTML + the HAR (network requests / redirects).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

from ..models import Evidence
from .context import CollectorContext
from .util import unique_html

_TRACKERS = {
    "Google Analytics": r"(?:google-analytics\.com|googletagmanager\.com|\bgtag\()",
    "Meta Pixel": r"(?:connect\.facebook\.net|fbq\()",
    "Google AdSense": r"(?:adsbygoogle|pagead2\.googlesyndication\.com|ca-pub-\d+)",
    "Affiliate": r"[?&](?:aff|ref|refcode|partner|r)=[A-Za-z0-9]+",
}
_ID_PATTERNS = (
    r"UA-\d{4,}-\d+",
    r"G-[A-Z0-9]{6,}",
    r"GTM-[A-Z0-9]+",
    r"ca-pub-\d+",
    r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d+)",
)
_REDIRECT_EXTRA = ("Location",)


def _har_hosts(har_path: Path | None) -> tuple[set[str], list[str]]:
    if not har_path or not Path(har_path).exists():
        return set(), []
    try:
        data = json.loads(Path(har_path).read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return set(), []
    hosts: set[str] = set()
    redirect_targets: list[str] = []
    for entry in data.get("log", {}).get("entries", []):
        url = entry.get("request", {}).get("url", "")
        if url:
            try:
                host = urlparse(url).hostname
                if host:
                    hosts.add(host.lower())
            except Exception:
                pass
        redirect = entry.get("response", {}).get("redirectURL")
        if redirect:
            redirect_targets.append(redirect)
    return hosts, redirect_targets


def collect(ctx: CollectorContext) -> list[Evidence]:
    html = "\n".join(unique_html(ctx.pages.pages)) if ctx.pages else ""
    if not html:
        return []
    low = html.lower()

    detected = [name for name, pat in _TRACKERS.items() if re.search(pat, low)]
    ids: list[str] = []
    for pattern in _ID_PATTERNS:
        ids.extend(re.findall(pattern, html))
    ids = list(dict.fromkeys(ids))

    har_path = getattr(ctx.browser, "har_path", None)
    hosts, redirect_targets = _har_hosts(har_path)
    tracker_hosts = sorted(
        h for h in hosts
        if any(k in h for k in ("google-analytics", "googletagmanager", "doubleclick",
                                "facebook", "googlesyndication", "adsrvr", "scorecard"))
    )

    evidence: list[Evidence] = []

    if detected or tracker_hosts:
        evidence.append(
            Evidence(
                item_code="ADS_NETWORK",
                page_key="ads",
                summary="Jaringan iklan/pelacak teridentifikasi: "
                + ", ".join(detected or tracker_hosts[:4]),
                data={
                    "jaringan": ", ".join(detected) or "-",
                    "host_pelacak": ", ".join(tracker_hosts[:8]) or "-",
                },
            )
        )
    if ids or tracker_hosts:
        evidence.append(
            Evidence(
                item_code="ADS_AUDIT",
                page_key="ads",
                summary="Audit pelacak (ID + host)",
                data={
                    "id": ", ".join(ids) or "-",
                    "host": ", ".join(tracker_hosts[:8]) or "-",
                },
            )
        )

    chain = list(getattr(ctx.browser, "redirects", []) or []) + redirect_targets
    distinct_hosts: set[str] = set()
    for hop in chain:
        host = urlparse(hop).hostname
        if host:
            distinct_hosts.add(host.lower())
    if len(distinct_hosts) >= 2:
        evidence.append(
            Evidence(
                item_code="ADS_REDIRECT",
                page_key="ads",
                summary=f"Rantai redirect {len(chain)} hop ke {len(distinct_hosts)} host",
                data={"rantai": " -> ".join(dict.fromkeys(chain))[:500]},
            )
        )

    if re.search(r"\.apk\b|play\.google\.com/store", low):
        match = re.search(r"https?://[^\s\"']+\.apk|https?://play\.google\.com/store[^\s\"']*", html, re.I)
        evidence.append(
            Evidence(
                item_code="ADS_STORE",
                page_key="ads",
                summary="APK / Play Store listing teridentifikasi",
                data={"tautan": match.group(0) if match else "-"},
            )
        )

    return evidence
