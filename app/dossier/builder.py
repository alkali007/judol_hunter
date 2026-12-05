"""Render a dossier PDF with ReportLab.

All body text is real, selectable text (via ``Paragraph``) so the judge's
AI can read each referenced page. Screenshots should be added as *supplement*
flowables later; they are not required for the text layer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


@dataclass
class DossierPage:
    title: str
    body: list[str] = field(default_factory=list)
    table: list[list[str]] | None = None
    notes: list[str] = field(default_factory=list)


def build_pdf(
    out_path: Path | str,
    pages: list[DossierPage],
    *,
    title: str = "Dossier Temuan",
    author: str = "",
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
        title=title,
        author=author,
    )
    styles = getSampleStyleSheet()
    story: list = []

    for index, page in enumerate(pages):
        story.append(Paragraph(page.title, styles["Heading2"]))
        story.append(Spacer(1, 2 * mm))
        for line in page.body:
            story.append(Paragraph(line, styles["Normal"]))
            story.append(Spacer(1, 1.5 * mm))
        if page.table:
            table = Table(page.table, repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(table)
            story.append(Spacer(1, 2 * mm))
        for note in page.notes:
            story.append(Paragraph(f"<i>{note}</i>", styles["Italic"]))
        if index != len(pages) - 1:
            story.append(PageBreak())

    doc.build(story)
    return out
