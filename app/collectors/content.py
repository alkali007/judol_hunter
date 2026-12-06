"""Judol element extraction (EVID_KEYWORD).

Reads the captured public page text and records gambling indicators:
RTP, deposit/WD, bonus, pasaran, providers, min deposit, etc.
"""

from __future__ import annotations

import re

from ..models import Evidence
from .context import CollectorContext
from .util import html_to_text, snippets, unique_html

KEYWORDS = (
    "rtp", "deposit", "withdraw", "bonus", "pasaran", "slot", "gacor",
    "togel", "live casino", "scatter", "maxwin", "jackpot", "pulsa",
    "e-wallet", "ewallet", "qris", "virtual account", "minimal deposit",
    "provider", "pragmatic", "pg soft", "habanero", "joker gaming",
    "sportsbook", "tembak ikan", "1g p2p", "mahjong", "zeus", "olympus",
)

_MIN_DEP_RE = re.compile(
    r"(minimal|min\.?|minimum)\s*(deposit|dp|top\s?up)?\s*[:\-]?\s*"
    r"(rp\.?\s*)?([\d.,]+)",
    re.IGNORECASE,
)
_RTP_RE = re.compile(r"\brtp\b\s*[:\-]?\s*(\d{1,3})\s*%", re.IGNORECASE)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def collect(ctx: CollectorContext) -> list[Evidence]:
    html = "\n".join(unique_html(ctx.pages.pages)) if ctx.pages else ""
    text = html_to_text(html)
    low = text.lower()
    found = {kw: low.count(kw) for kw in KEYWORDS if low.count(kw)}
    if not found:
        return []

    title_match = _TITLE_RE.search(html)
    title = (
        re.sub(r"\s+", " ", title_match.group(1)).strip()
        if title_match
        else ""
    )
    min_dep = _MIN_DEP_RE.search(text)
    rtp = _RTP_RE.search(text)

    top = sorted(found.items(), key=lambda item: item[1], reverse=True)[:8]
    quote = (snippets(text, r"\b(rtp|deposit|bonus|pasaran|slot gacor)\b", 60, 1) or [""])[0]
    data = {
        "judul": title or "-",
        "kata_kunci": ", ".join(f"{kw} x{n}" for kw, n in top),
        "min_deposit": min_dep.group(4) if min_dep else "-",
        "rtp": f"{rtp.group(1)}%" if rtp else "-",
        "kutipan": quote,
    }
    summary = "Elemen judol: " + ", ".join(kw for kw, _ in top[:5])
    return [Evidence(item_code="EVID_KEYWORD", page_key="keyword", summary=summary, data=data)]
