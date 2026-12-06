"""Small text helpers for collectors (HTML -> text, snippets, dedupe)."""

from __future__ import annotations

import hashlib
import html as _html
import re

_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n\s*\n+")


def html_to_text(html: str) -> str:
    """Strip tags/scripts and unescape entities to selectable text."""
    text = _COMMENT.sub(" ", html or "")
    text = _SCRIPT.sub(" ", text)
    text = _TAG.sub(" ", text)
    text = _html.unescape(text)
    text = _WS.sub(" ", text)
    text = _NL.sub("\n", text)
    return text.strip()


def unique_html(pages) -> list[str]:
    """Return de-duplicated non-empty HTML from a CrawlResult.pages mapping."""
    seen: set[str] = set()
    out: list[str] = []
    for page in pages.values():
        html = page.html or ""
        if not html:
            continue
        key = hashlib.md5(html.encode("utf-8", "replace")).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        out.append(html)
    return out


def snippets(text: str, pattern: str, window: int = 70, limit: int = 3) -> list[str]:
    out: list[str] = []
    for match in re.finditer(pattern, text, re.IGNORECASE):
        start = max(0, match.start() - window)
        end = min(len(text), match.end() + window)
        snip = re.sub(r"\s+", " ", text[start:end]).strip()
        if snip and snip not in out:
            out.append(snip)
        if len(out) >= limit:
            break
    return out
