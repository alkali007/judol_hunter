"""Measure where each dossier section really lands in the built PDF.

``page_map.assign`` can only estimate page numbers. The submission is scored on
the physical page we cite, so after rendering we read the PDF back and locate
the heading of every section. This is the guard against the playbook's third
classic zero-cause: an ``evidence_page`` that points at the claims block or at a
neighbouring section.
"""

from __future__ import annotations

import re
from pathlib import Path

from .page_map import CLAIMS_TITLE, PageAssignment

_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015]")


def normalize(text: str) -> str:
    """Collapse whitespace and unify dashes so headings/codes match reliably."""
    return "".join(_DASHES.sub("-", text or "").split()).lower()


def page_texts(pdf_path: Path | str) -> list[str]:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    return [(page.extract_text() or "") for page in reader.pages]


def locate_start_pages(
    pdf_path: Path | str, assignment: PageAssignment
) -> list[int]:
    """Return the 1-based physical page where each logical page starts."""
    needles = [normalize(page.title) for page in assignment.pages]
    haystack = [normalize(text) for text in page_texts(pdf_path)]

    starts: list[int] = []
    cursor = 0
    for needle in needles:
        found = None
        if needle:
            # Prefer the page whose text *starts* with the heading (each section
            # begins with its Heading2 title); fall back to "anywhere after the
            # previous section" so a header inside body text cannot steal it.
            for index in range(cursor, len(haystack)):
                if haystack[index].startswith(needle):
                    found = index
                    break
            if found is None:
                for index in range(cursor, len(haystack)):
                    if needle in haystack[index]:
                        found = index
                        break
        if found is None:
            found = min(cursor, max(len(haystack) - 1, 0))
        starts.append(found + 1)
        cursor = found
    return starts


def resolve_item_pages(
    pdf_path: Path | str, assignment: PageAssignment
) -> dict[str, int]:
    """item_code -> real physical page, measured from the built PDF."""
    starts = locate_start_pages(pdf_path, assignment)
    resolved: dict[str, int] = {}
    for code, key in assignment.item_section.items():
        index = assignment.section_index.get(key)
        if index is not None and index < len(starts):
            resolved[code] = starts[index]
    return resolved


def check_item_pages(
    pdf_path: Path | str,
    assignment: PageAssignment,
    claimed: dict[str, int],
) -> list[str]:
    """Problems where a cited page does not hold its evidence section."""
    haystack = [normalize(text) for text in page_texts(pdf_path)]
    problems: list[str] = []
    for code, key in assignment.item_section.items():
        cited = claimed.get(code)
        if cited is None:
            continue
        index = assignment.section_index.get(key)
        if index is None or index >= len(assignment.pages):
            continue
        title = normalize(assignment.pages[index].title)
        if title and 1 <= cited <= len(haystack) and title in haystack[cited - 1]:
            continue
        near = [
            page
            for page in (cited - 1, cited + 1)
            if 1 <= page <= len(haystack) and title in haystack[page - 1]
        ]
        if near:
            problems.append(
                f"{code}: cited page {cited}, but its section heading "
                f"'{assignment.pages[index].title}' is on page {near[0]} "
                f"(off by {near[0] - cited:+d})"
            )
        else:
            problems.append(
                f"{code}: cited page {cited} does not contain its section "
                f"heading '{assignment.pages[index].title}'"
            )
    return problems


def is_pipeline_dossier(pdf_path: Path | str) -> bool:
    """True when the PDF was rendered by this pipeline (has the claims block).

    Hand-made or official example dossiers have their own layout, so the
    ``CODE — summary`` row check below simply does not apply to them.
    """
    marker = normalize(CLAIMS_TITLE)
    return any(marker in normalize(text) for text in page_texts(pdf_path))


def corrected_item_pages(
    pdf_path: Path | str, claims: dict[str, int]
) -> dict[str, int]:
    """Re-point each claim at the page that really holds its evidence row.

    Used by ``python -m app repair`` to fix a claims.json whose pages were
    estimated before the PDF was measured: the evidence row ``CODE — summary``
    is unique in the text layer, so the first page containing the normalized
    ``code-`` token is the physical page to cite.
    """
    if not claims:
        return {}
    haystack = [normalize(text) for text in page_texts(pdf_path)]
    marker = normalize(CLAIMS_TITLE)
    if not any(marker in text for text in haystack):
        return dict(claims)  # not our layout -> leave untouched
    fixed: dict[str, int] = {}
    for code, page in claims.items():
        needle = normalize(code) + "-"
        pages = [index + 1 for index, text in enumerate(haystack) if needle in text]
        fixed[code] = pages[0] if pages else page
    return fixed


def find_claim_page_problems(
    pdf_path: Path | str, claims: dict[str, int]
) -> list[str]:
    """Check standalone claims (no layout info) against the PDF text layer.

    Evidence rows are rendered as ``CODE — summary``, so a page that really
    holds the item contains the normalized ``code-`` token. The claims block
    only ever contains ``"item_code": "CODE"``, which never matches, so a
    block page is correctly reported as a mismatch.
    """
    if not claims:
        return []
    haystack = [normalize(text) for text in page_texts(pdf_path)]
    marker = normalize(CLAIMS_TITLE)
    if not any(marker in text for text in haystack):
        return []  # not our layout -> nothing to verify
    problems: list[str] = []
    for code, page in claims.items():
        needle = normalize(code) + "-"
        if not needle.strip("-"):
            continue
        if 1 <= page <= len(haystack) and needle in haystack[page - 1]:
            continue
        pages = [i + 1 for i, text in enumerate(haystack) if needle in text]
        if not pages:
            problems.append(
                f"{code}: evidence row not found in the PDF text layer "
                f"(page {page} may only show an image)"
            )
        elif page in pages:
            continue
        else:
            problems.append(
                f"{code}: cited page {page} has no evidence row for this code; "
                f"it appears on page(s) {pages}"
            )
    return problems
