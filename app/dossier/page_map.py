"""Map collected evidence to physical dossier pages (1-based).

Page 1 is the cover, page 2 is the verbatim ``claims.json`` block, then one
page per evidence section in a fixed order. The returned ``item_page`` dict
is exactly what goes into ``claims.json[*].evidence_page``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from ..models import Evidence
from .builder import DossierPage

PAGE_ORDER = [
    "active",
    "keyword",
    "cluster",
    "payment",
    "legal",
    "ads",
    "actions",
    "state",
    "misc",
]

SECTIONS = {
    "active": "Bukti situs aktif",
    "keyword": "Elemen judol",
    "cluster": "Klaster operator",
    "payment": "Instrumen pembayaran",
    "legal": "Klaim legal",
    "ads": "Jaringan iklan & pelacak",
    "actions": "Laporan & tindakan",
    "state": "Status efek",
    "misc": "Bukti lain",
}


@dataclass
class PageAssignment:
    item_page: dict[str, int] = field(default_factory=dict)
    pages: list[DossierPage] = field(default_factory=list)


def assign(
    evidence: list[Evidence],
    *,
    cover_lines: list[str] | None = None,
    claims_json_text: str = "",
    method_lines: list[str] | None = None,
    closing_lines: list[str] | None = None,
    screenshots: dict[str, list[dict]] | None = None,
) -> PageAssignment:
    # page 1: cover
    pages: list[DossierPage] = [
        DossierPage("Sampul", body=[escape(x) for x in (cover_lines or [])])
    ]
    # page 2: verbatim claims.json block (filled after page numbers are known)
    claims_index = len(pages)
    pages.append(DossierPage("Blok claims.json (disalin persis)"))

    groups: dict[str, list[Evidence]] = {}
    for ev in evidence:
        groups.setdefault(ev.page_key, []).append(ev)

    raw_keys = list(groups) + list((screenshots or {}).keys())
    order = [k for k in PAGE_ORDER if k in raw_keys]
    order += [k for k in dict.fromkeys(raw_keys) if k not in order]

    item_page: dict[str, int] = {}
    for key in order:
        evidence_rows = groups.get(key, [])
        if evidence_rows:
            physical_page = len(pages) + 1  # 1-based
            body: list[str] = []
            for ev in evidence_rows:
                body.append(f"<b>{escape(ev.item_code)}</b> — {escape(ev.summary)}")
                for k, v in ev.data.items():
                    body.append(f"{escape(str(k))}: {escape(str(v))}")
                item_page.setdefault(ev.item_code, physical_page)
            pages.append(DossierPage(SECTIONS.get(key, key), body=body))
        # screenshot pages go right after their section (judge reads ±1 page)
        for shot in (screenshots or {}).get(key, []):
            if shot.get("path"):
                pages.append(
                    DossierPage(shot.get("title") or "Screenshot", images=[shot])
                )

    if claims_json_text:
        pages[claims_index].body = [
            f'<font face="Courier" size="7">{escape(line)}</font>'
            for line in claims_json_text.splitlines()
        ]

    if method_lines:
        pages.append(
            DossierPage("Metode", body=[escape(line) for line in method_lines])
        )
    if closing_lines:
        pages.append(
            DossierPage(
                "Penutup dan kontak",
                body=[escape(line) for line in closing_lines],
            )
        )

    return PageAssignment(item_page=item_page, pages=pages)
