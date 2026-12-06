"""Legal claims / inconsistencies from footer + terms text.

Emits: LEGAL_CLAIM, LEGAL_INCONSISTENT.
"""

from __future__ import annotations

import re

from ..models import Evidence
from .context import CollectorContext
from .util import html_to_text, unique_html

_LICENSE_RE = re.compile(r"(pagcor|berlisensi|lisensi resmi|licensed|license)", re.I)
_BADGE_RE = re.compile(r"\b18\+")
_TOS_RE = re.compile(r"(syarat|ketentuan|terms of service|\btos\b|privacy|kebijakan)", re.I)
_LICENSE_NUM_RE = re.compile(
    r"(?:license|lisensi|nomor|no\.?)\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9\-]{3,})",
    re.I,
)


def _has_license_number(text: str) -> bool:
    for match in _LICENSE_NUM_RE.finditer(text):
        if any(ch.isdigit() for ch in match.group(1)):
            return True
    return False


def collect(ctx: CollectorContext) -> list[Evidence]:
    text = html_to_text("\n".join(unique_html(ctx.pages.pages))) if ctx.pages else ""
    if not text:
        return []

    found: list[str] = []
    if _LICENSE_RE.search(text):
        found.append("klaim lisensi")
    if _BADGE_RE.search(text):
        found.append("badge 18+")
    if _TOS_RE.search(text):
        found.append("ToS/kebijakan privasi")
    if not found:
        return []

    evidence = [
        Evidence(
            item_code="LEGAL_CLAIM",
            page_key="legal",
            summary="Klaim legal: " + ", ".join(found),
            data={"klaim": ", ".join(found)},
        )
    ]

    # Inconsistency: claims a licence (e.g. PAGCOR) but shows no licence number.
    if re.search(r"pagcor", text, re.I) and not _has_license_number(text):
        evidence.append(
            Evidence(
                item_code="LEGAL_INCONSISTENT",
                page_key="legal",
                summary="Klaim lisensi PAGCOR tanpa nomor lisensi",
                data={"inkonsistensi": "klaim 'PAGCOR' tanpa nomor lisensi terlihat"},
            )
        )

    return evidence
