"""Render a CV as a one-or-two page A4 PDF with ReportLab.

SECURITY: ReportLab's Paragraph reads a small HTML-like markup, including tags that can pull in
images. Every piece of user text is therefore escaped before it reaches a Paragraph, and text the
PDF font cannot draw (outside Windows-1252) is replaced with '?'.
"""

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    CondPageBreak,
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from app.services.cv import CvData

_BLUE = colors.HexColor("#1d4ed8")
_GREY = colors.HexColor("#475569")
_NAME = ParagraphStyle(
    "Name", fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=_BLUE
)
_CONTACT = ParagraphStyle(
    "Contact", fontName="Helvetica", fontSize=10, leading=13, textColor=_GREY
)
_HEADING = ParagraphStyle(
    "Heading",
    fontName="Helvetica-Bold",
    fontSize=11.5,
    leading=14,
    textColor=_BLUE,
    spaceBefore=10,
    spaceAfter=2,
)
_BODY = ParagraphStyle(
    "Body", fontName="Helvetica", fontSize=10, leading=13.5, alignment=TA_LEFT
)
_ROW_TITLE = ParagraphStyle(
    "RowTitle", parent=_BODY, fontName="Helvetica-Bold", spaceBefore=4
)
_META = ParagraphStyle("Meta", parent=_BODY, textColor=_GREY, fontSize=9.5)


def safe(text) -> str:
    """Escape markup and replace characters Helvetica (Windows-1252) cannot draw."""
    cleaned = str(text or "").encode("cp1252", errors="replace").decode("cp1252")
    cleaned = "".join(
        ch for ch in cleaned if ch in "\n\t" or ord(ch) >= 32
    )  # drop control characters
    return escape(cleaned).replace("\n", "<br/>")


def _section(title: str, flowables: list) -> list:
    """A heading with a rule, kept with the start of its content (no heading stranded at a page bottom)."""
    if not flowables:
        return []
    heading = [
        CondPageBreak(35 * mm),
        Paragraph(safe(title.upper()), _HEADING),
        HRFlowable(
            width="100%", thickness=0.6, color=colors.HexColor("#cbd5e1"), spaceAfter=3
        ),
    ]
    return heading + flowables


def _entry(title: str, place: str, years: str, description: str = "") -> list:
    meta = "  |  ".join(part for part in (place, years) if part)
    parts = [Paragraph(safe(title), _ROW_TITLE)]
    if meta:
        parts.append(Paragraph(safe(meta), _META))
    if description:
        parts.append(Paragraph(safe(description), _BODY))
    return [KeepTogether(parts)]


def render_cv_pdf(data: CvData) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{data.name} - CV"[:100].encode("cp1252", "replace").decode("cp1252"),
        author="CareerGuide",
    )
    story = [Paragraph(safe(data.name), _NAME)]
    contact = " | ".join(part for part in (data.email, data.phone) if part)
    if contact:
        story.append(Paragraph(safe(contact), _CONTACT))
    story.append(Spacer(1, 4))

    if data.summary:
        story += _section("Career objective", [Paragraph(safe(data.summary), _BODY)])
    if data.education:
        story += _section(
            "Education",
            [
                x
                for e in data.education
                for x in _entry(e["title"], e["place"], e["years"])
            ],
        )
    if data.technical_skills or data.soft_skills:
        rows = []
        if data.technical_skills:
            rows.append(
                Paragraph(
                    "<b>Technical:</b> "
                    + ", ".join(safe(s) for s in data.technical_skills),
                    _BODY,
                )
            )
        if data.soft_skills:
            rows.append(
                Paragraph(
                    "<b>Soft skills:</b> "
                    + ", ".join(safe(s) for s in data.soft_skills),
                    _BODY,
                )
            )
        story += _section("Skills", rows)
    if data.experience:
        story += _section(
            "Work experience",
            [
                x
                for e in data.experience
                for x in _entry(e["title"], e["place"], e["years"], e["description"])
            ],
        )
    if data.projects:
        items = []
        for project in data.projects:
            items += _entry(
                project["title"], project["link"], "", project["description"]
            )
        story += _section("Projects", items)
    if data.certifications:
        story += _section(
            "Certifications",
            [
                x
                for c in data.certifications
                for x in _entry(c["title"], c["place"], c["years"])
            ],
        )
    if not data.has_content:
        story.append(Paragraph("This CV has no content yet.", _BODY))

    doc.build(story)
    return buffer.getvalue()
