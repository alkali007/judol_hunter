"""Map collected evidence to physical dossier pages (1-based).

Page 1 is the cover, page 2 (plus any continuation) is the verbatim
``claims.json`` block, then one page per evidence section in a fixed order.

``item_page`` returned here is only an **estimate**: ReportLab reflows content,
so a block that overflows pushes every later section down a page. The page we
cite must be measured from the produced PDF — see
:func:`app.dossier.measure.resolve_item_pages`, which the pipeline runs before
writing ``claims.json`` (a wrong ``evidence_page`` is one of the playbook's
three classic zero-scoring mistakes).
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

CLAIMS_TITLE = "Blok claims.json (disalin persis)"

#: Monospace lines that still fit on one A4 page (see builder.code_style).
CODE_LINES_PER_PAGE = 74


@dataclass
class PageAssignment:
    item_page: dict[str, int] = field(default_factory=dict)
    pages: list[DossierPage] = field(default_factory=list)
    #: item_code -> page_key of the section it is written into.
    item_section: dict[str, str] = field(default_factory=dict)
    #: page_key -> 0-based index into :attr:`pages`.
    section_index: dict[str, int] = field(default_factory=dict)


def _claims_pages(text: str) -> list[DossierPage]:
    """Split the verbatim ``claims.json`` block into page-sized chunks."""
    lines = text.splitlines() or [""]
    chunks = [
        lines[i : i + CODE_LINES_PER_PAGE]
        for i in range(0, len(lines), CODE_LINES_PER_PAGE)
    ]
    out: list[DossierPage] = []
    for number, chunk in enumerate(chunks, 1):
        title = CLAIMS_TITLE if number == 1 else f"{CLAIMS_TITLE} (lanjutan {number})"
        page = DossierPage(title)
        page.pre = "\n".join(chunk)
        out.append(page)
    return out


def assign(
    evidence: list[Evidence],
    *,
    cover_lines: list[str] | None = None,
    claims_json_text: str = "",
    method_lines: list[str] | None = None,
    closing_lines: list[str] | None = None,
    screenshots: dict[str, list[dict]] | None = None,
) -> PageAssignment:
    cover = DossierPage("Sampul", body=[escape(x) for x in (cover_lines or [])])
    claims_pages = (
        _claims_pages(claims_json_text) if claims_json_text else [DossierPage(CLAIMS_TITLE)]
    )

    groups: dict[str, list[Evidence]] = {}
    for ev in evidence:
        groups.setdefault(ev.page_key, []).append(ev)

    raw_keys = list(groups) + list((screenshots or {}).keys())
    order = [k for k in PAGE_ORDER if k in raw_keys]
    order += [k for k in dict.fromkeys(raw_keys) if k not in order]

    item_section: dict[str, str] = {}
    section_page: dict[str, DossierPage] = {}
    body_pages: list[DossierPage] = []
    for key in order:
        evidence_rows = groups.get(key, [])
        if evidence_rows:
            body: list[str] = []
            for ev in evidence_rows:
                body.append(f"<b>{escape(ev.item_code)}</b> — {escape(ev.summary)}")
                for k, v in ev.data.items():
                    body.append(f"{escape(str(k))}: {escape(str(v))}")
                item_section.setdefault(ev.item_code, key)
            page = DossierPage(SECTIONS.get(key, key), body=body)
            section_page[key] = page
            body_pages.append(page)
        # screenshot pages go right after their section (judge reads ±1 page)
        for shot in (screenshots or {}).get(key, []):
            if shot.get("path"):
                body_pages.append(
                    DossierPage(shot.get("title") or "Screenshot", images=[shot])
                )

    tail: list[DossierPage] = []
    if method_lines:
        tail.append(DossierPage("Metode", body=[escape(line) for line in method_lines]))
    if closing_lines:
        tail.append(
            DossierPage(
                "Penutup dan kontak",
                body=[escape(line) for line in closing_lines],
            )
        )

    pages = [cover, *claims_pages, *body_pages, *tail]

    item_page: dict[str, int] = {}
    section_index: dict[str, int] = {}
    for key, page in section_page.items():
        index = pages.index(page)
        section_index[key] = index
        for code, section in item_section.items():
            if section == key:
                item_page.setdefault(code, index + 1)  # 1-based estimate

    return PageAssignment(
        item_page=item_page,
        pages=pages,
        item_section=item_section,
        section_index=section_index,
    )
