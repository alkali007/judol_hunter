"""Harvest candidate operator domains from a captured page + HAR.

Hacked sites often serve judol content *on the same URL* (parasite SEO) and
only reference the real gambling brand via links/scripts/canonical/redirects.
This module walks the captured HTML and the HAR to surface those hosts,
excluding the seed's own domain and common infrastructure noise, and
classifying each host as an operator (judol brand) or an asset/CDN host.
"""

from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urljoin, urlparse

HREF_RE = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", re.IGNORECASE)
SRC_RE = re.compile(r"""src\s*=\s*["']([^"'#]+)["']""", re.IGNORECASE)
CANONICAL_RE = re.compile(
    r"""<link[^>]+rel=["']canonical["'][^>]+href=["']([^"']+)["']""", re.IGNORECASE
)
OG_URL_RE = re.compile(
    r"""<meta[^>]+property=["']og:url["'][^>]+content=["']([^"']+)["']""",
    re.IGNORECASE,
)
META_REFRESH_RE = re.compile(
    r"""<meta[^>]+http-equiv=["']refresh["'][^>]+content=["'][^"']*url=([^"';>]+)""",
    re.IGNORECASE,
)
ABS_URL_RE = re.compile(r"""https?://[^\s"'<>)\]]+""", re.IGNORECASE)

_MULTI_TLDS = {
    "co.id", "ac.id", "go.id", "or.id", "web.id", "my.id", "biz.id", "sch.id",
    "ponpes.id", "desa.id", "net.id", "co.uk", "org.uk", "ac.uk", "gov.uk",
    "co.jp", "com.au", "net.au", "org.au", "com.br", "com.sg", "com.my",
    "com.ph", "com.vn", "co.in", "co.kr", "com.tr", "com.cn",
}

# Common infra / non-operator hosts to ignore entirely.
_DENY_EXACT = {
    "w3.org", "schema.org", "jquery.com", "bootstrapcdn.com", "unpkg.com",
    "jsdelivr.net", "cdnjs.cloudflare.com", "google.com", "googleapis.com",
    "gstatic.com", "googletagmanager.com", "google-analytics.com",
    "doubleclick.net", "facebook.com", "facebook.net", "fbcdn.net",
    "instagram.com", "twitter.com", "x.com", "tiktok.com", "youtube.com",
    "ytimg.com", "t.me", "telegram.org", "telegram.me", "whatsapp.com",
    "wa.me", "tawk.to", "rawgit.com", "jsdelivr.net", "w3.or",
    "cloudflare.com", "cloudflareinsights.com", "ampproject.org",
    "googleusercontent.com", "ggpht.com", "microsoft.com", "apple.com",
}
_DENY_SUFFIX = (
    ".google.com", ".googleapis.com", ".gstatic.com", ".google-analytics.com",
    ".googletagmanager.com", ".doubleclick.net", ".cloudflare.com",
    ".facebook.com", ".fbcdn.net", ".amazonaws.com", ".akamaihd.net",
    ".ampproject.org", ".gstatic.cn", ".mxpnl.com", ".cloudflareinsights.com",
    ".tawk.to", ".rawgit.com", ".jsdelivr.net", ".whatsapp.com",
    ".telegram.org", ".telegram.me",
)

# Payment / wallet infrastructure (useful for PAY_* leads, not the operator).
_PAY_HINTS = (
    "bayar", "payment", "pay", "wallet", "dompet", "tripay", "midtrans",
    "xendit", "duitku", "qris",
)

# Hosts whose URL path looks like static media -> asset/CDN, not operator.
_IMG_EXT = (
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".ico", ".bmp", ".avif",
)
_ASSET_PATH_HINTS = (
    "/gmb/", "/img/", "/image", "/images/", "/assets/", "/static/",
    "/uploads/", "/media/", "/logo", "/thumbnail", "/banner",
)

# Gambling-brand keywords: strong operator signal in a hostname.
_JUDOL_KEYWORDS = {
    "slot", "gacor", "togel", "toto", "rtp", "jackpot", "maxwin", "hoki",
    "bos", "bandar", "agen", "judi", "casino", "kasino", "poker", "domino",
    "scatter", "mahjong", "zeus", "olympus", "jitu", "jp", "4d", "qq",
    "deposit", "bonus", "wd", "senang", "hoki",
}

_BRAND_STOP = {
    "situs", "slot", "gacor", "malam", "ini", "terpercaya", "maxwin", "login",
    "link", "daftar", "resmi", "online", "indonesia", "judi", "website", "yang",
    "untuk", "dengan", "bandar", "agen", "taruhan", "deposit", "bonus", "masuk",
    "alternatif", "terbaru", "terbaik", "hari", "jackpot", "rtp", "pasti",
}

_ROLE_RANK = {"operator": 3, "payment": 2, "unknown": 1, "asset": 0}


@dataclass
class Candidate:
    host: str
    registrable: str
    likely: bool = False
    role: str = "unknown"
    refs: int = 0
    image_hits: int = 0
    sources: set[str] = field(default_factory=set)
    examples: list[str] = field(default_factory=list)


@dataclass
class HarvestResult:
    primary_host: str
    title: str
    candidates: list[Candidate] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "primary_host": self.primary_host,
            "title": self.title,
            "candidates": [
                {
                    "host": c.host,
                    "registrable": c.registrable,
                    "likely": c.likely,
                    "role": c.role,
                    "refs": c.refs,
                    "sources": sorted(c.sources),
                    "examples": c.examples,
                }
                for c in self.candidates
            ],
        }


def registrable(host: str) -> str:
    parts = host.split(".")
    if len(parts) <= 2:
        return host
    if ".".join(parts[-2:]) in _MULTI_TLDS:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _brand_tokens(title: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]{4,}", title.lower())
    return [t for t in tokens if t not in _BRAND_STOP]


def _is_denied(host: str) -> bool:
    if host in _DENY_EXACT:
        return True
    return host.endswith(_DENY_SUFFIX)


def is_denied_host(host: str) -> bool:
    return _is_denied(host)


def _host_of(url: str) -> str:
    try:
        host = (urlparse(url).hostname or "").lower().strip(".")
    except ValueError:
        return ""
    if not host or " " in host:
        return ""
    try:
        ipaddress.ip_address(host)
        return ""  # skip raw IPs
    except ValueError:
        pass
    if host.startswith("www."):
        host = host[4:]
    if "." not in host or host in {"localhost", "example.com"}:
        return ""
    return host


def _kind_from_url(url: str) -> str:
    path = urlparse(url).path.lower()
    if path.endswith(_IMG_EXT) or any(h in path for h in _ASSET_PATH_HINTS):
        return "image"
    return "page"


def _har_refs(har_path: Path) -> list[tuple[str, str, str]]:
    try:
        data = json.loads(har_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return []
    refs: list[tuple[str, str, str]] = []
    for entry in data.get("log", {}).get("entries", []):
        req = entry.get("request", {}) or {}
        resp = entry.get("response", {}) or {}
        mime = (resp.get("content", {}) or {}).get("mimeType", "") or ""
        url = req.get("url", "")
        kind = "image" if mime.startswith("image/") else _kind_from_url(url)
        if url:
            refs.append((url, "har-request", kind))
        if resp.get("redirectURL"):
            refs.append((resp["redirectURL"], "har-redirect", "page"))
    return refs


def _html_refs(html: str, base_url: str) -> list[tuple[str, str, str]]:
    refs: list[tuple[str, str, str]] = []
    for pattern, source in (
        (HREF_RE, "href"),
        (SRC_RE, "src"),
        (CANONICAL_RE, "canonical"),
        (OG_URL_RE, "og:url"),
        (META_REFRESH_RE, "meta-refresh"),
        (ABS_URL_RE, "text-url"),
    ):
        for match in pattern.findall(html):
            url = urljoin(base_url, match.strip())
            refs.append((url, source, _kind_from_url(url)))
    return refs


def _is_likely(host: str, brand: list[str]) -> bool:
    if any(token in host for token in brand):
        return True
    # substring match for keywords of length >= 3 ("slot" in "slotgacor", "bos" in "muliabos")
    if any(kw in host for kw in _JUDOL_KEYWORDS if len(kw) >= 3):
        return True
    labels = re.split(r"[.\-]", host)
    return any(label in _JUDOL_KEYWORDS for label in labels)


def harvest_domains(
    html: str,
    *,
    base_url: str = "",
    title: str = "",
    primary_host: str = "",
    har_path: Path | str | None = None,
) -> HarvestResult:
    primary_host = (primary_host or _host_of(base_url)).lower()
    primary_reg = registrable(primary_host) if primary_host else ""
    brand = _brand_tokens(title)

    refs = _html_refs(html, base_url or (f"https://{primary_host}/" if primary_host else ""))
    if har_path:
        refs.extend(_har_refs(Path(har_path)))

    agg: dict[str, Candidate] = {}
    for url, source, kind in refs:
        host = _host_of(url)
        if not host or _is_denied(host):
            continue
        reg = registrable(host)
        if primary_reg and reg == primary_reg:
            continue  # same registered domain -> subdomain/domain-farm, not a candidate
        cand = agg.setdefault(host, Candidate(host=host, registrable=reg))
        cand.refs += 1
        if kind == "image":
            cand.image_hits += 1
        cand.sources.add(source)
        if len(cand.examples) < 3 and url not in cand.examples:
            cand.examples.append(url)

    for cand in agg.values():
        cand.likely = _is_likely(cand.host, brand)
        is_pay = any(h in cand.host for h in _PAY_HINTS if len(h) >= 3)
        if cand.refs and cand.image_hits >= max(2, int(cand.refs * 0.6)):
            cand.role = "asset"
        elif cand.likely:
            cand.role = "operator"
        elif is_pay:
            cand.role = "payment"
        else:
            cand.role = "unknown"

    candidates = sorted(
        agg.values(),
        key=lambda c: (_ROLE_RANK.get(c.role, 0), c.likely, c.refs),
        reverse=True,
    )
    return HarvestResult(primary_host=primary_host, title=title, candidates=candidates)


def format_summary(result: HarvestResult, *, limit: int = 12) -> str:
    if not result.candidates:
        return "no candidate operator domains found"
    lines = []
    for cand in result.candidates[:limit]:
        flag = "*" if cand.role == "operator" else ("$" if cand.role == "payment" else " ")
        lines.append(
            f" {flag} {cand.host:<28} role={cand.role:<8} refs={cand.refs:<3} "
            f"[{','.join(sorted(cand.sources))}]"
        )
    return "\n".join(lines)
