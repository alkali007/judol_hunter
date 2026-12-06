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
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image as RLImage,
)
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    Preformatted,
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
    images: list[dict] = field(default_factory=list)  # {"path","caption"}
    # Verbatim monospace block (e.g. the copy of claims.json). Rendered as one
    # flowable so indentation survives and the block never spills per-line
    # spacers onto a second page.
    pre: str = ""


def code_style(line_count: int) -> ParagraphStyle:
    """Monospace style that keeps a block of ``line_count`` lines on one page."""
    if line_count <= 62:
        size = 7.2
    elif line_count <= 74:
        size = 6.6
    else:
        size = 6.0
    return ParagraphStyle(
        name="DossierCode",
        parent=getSampleStyleSheet()["Normal"],
        fontName="Courier",
        fontSize=size,
        leading=size * 1.16,
        spaceBefore=0,
        spaceAfter=0,
    )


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
        if page.pre:
            story.append(
                Preformatted(page.pre, code_style(len(page.pre.splitlines())))
            )
            story.append(Spacer(1, 2 * mm))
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
        for image in page.images:
            path = image.get("path")
            caption = image.get("caption", "")
            if not path or not Path(path).exists():
                continue
            try:
                reader = ImageReader(str(path))
                iw, ih = reader.getSize()
                # Force a full decode: a truncated/corrupt PNG passes getSize()
                # and only explodes on drawOn(), which would abort the whole
                # dossier build. Here a bad screenshot is skipped instead.
                reader.getRGBData()
                max_w = 174 * mm
                max_h = 225 * mm
                scale = min(max_w / iw, max_h / ih, 1.0)
                story.append(RLImage(str(path), width=iw * scale, height=ih * scale))
                if caption:
                    story.append(Spacer(1, 1 * mm))
                    story.append(Paragraph(f"<i>{caption}</i>", styles["Italic"]))
                story.append(Spacer(1, 2 * mm))
            except Exception:  # noqa: BLE001
                continue
        for note in page.notes:
            story.append(Paragraph(f"<i>{note}</i>", styles["Italic"]))
        if index != len(pages) - 1:
            story.append(PageBreak())

    doc.build(story)
    return out
