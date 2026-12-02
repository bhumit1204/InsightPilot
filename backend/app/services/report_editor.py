"""The report people edit themselves, like a simple word processor, and its PDF.

A new report is written from the analysis (summary, what stands out, the main charts,
unusual days, notes about the data) so nobody starts from a blank page. From then on it is
the user's: every word can change, and charts can be added, moved or removed.

The editor's document is ProseMirror JSON. Only the node types listed here are drawn into
the PDF; anything else is skipped, so a crafted document cannot do more than add text.
"""

import base64
import io
from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from app.models.analysis import ChartSpec
from app.models.report_doc import ReportCover, ReportDocument
from app.services import storage
from app.services.analysis_service import get_analysis
from app.services.context_service import get_context
from app.services.profile_service import get_profile
from app.services.report import INK, MUTED, RULE, STYLES, _chart, _day, _footer

REPORT_DOC_FILE = "report-document.json"
VERDICTS = {
    "data_problem": "possible data problem",
    "likely_real": "looks like a real change",
    "unclear": "cause not clear from the data",
}
ALIGN = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT, "justify": TA_JUSTIFY}
HEADINGS = {
    1: ParagraphStyle("d-h1", parent=STYLES["h2"], fontSize=17, leading=22, spaceBefore=14),
    2: ParagraphStyle("d-h2", parent=STYLES["h2"], fontSize=14, leading=18),
    3: ParagraphStyle("d-h3", parent=STYLES["h3"], fontSize=11.5, leading=15, spaceBefore=8,
                      spaceAfter=4),
}  # fmt: skip
BODY = ParagraphStyle("d-body", parent=STYLES["body"], fontSize=10, leading=14.5, spaceAfter=6)
QUOTE = ParagraphStyle(
    "d-quote", parent=BODY, leftIndent=12, textColor=MUTED, borderPadding=(0, 0, 0, 8)
)


# --- the starter report --------------------------------------------------------------------


def _text(value: str, marks: list[str] | None = None) -> dict:
    node: dict = {"type": "text", "text": value}
    if marks:
        node["marks"] = [{"type": m} for m in marks]
    return node


def _para(*parts: dict) -> dict:
    return {"type": "paragraph", "content": list(parts)} if parts else {"type": "paragraph"}


def _heading(level: int, value: str) -> dict:
    return {"type": "heading", "attrs": {"level": level}, "content": [_text(value)]}


def _bullets(items: list[list[dict]]) -> dict:
    return {
        "type": "bulletList",
        "content": [{"type": "listItem", "content": [_para(*parts)]} for parts in items],
    }


def chart_node(spec: ChartSpec) -> dict:
    return {"type": "chart", "attrs": {"spec": spec.model_dump(mode="json")}}


def starter(session_id: str) -> ReportDocument:
    analysis = get_analysis(session_id)
    context = get_context(session_id)
    profile = get_profile(session_id)
    metadata = storage.read_json(session_id, "metadata.json") or {}
    title = context.domain_label if context.domain != "general" else "Data report"
    if context.region and context.region != "Global":
        title += f", {context.region}"
    time = profile.get("time") or {}
    span = f" from {_day(time['start'])} to {_day(time['end'])}" if time.get("start") else ""

    content: list[dict] = [
        _heading(1, "Summary"),
        _para(
            _text(
                f"This report covers {profile['rows']:,} records in "
                f"{metadata.get('filename') or 'the data'}{span}."
            )
        ),
    ]
    if analysis.insights:
        content.append(_heading(1, "What stands out"))
        content.append(
            _bullets(
                [
                    [
                        _text(card.headline, ["bold"]),
                        *([_text(f" {card.detail}")] if card.detail else []),
                    ]
                    for card in analysis.insights
                ]
            )
        )
    for spec in analysis.charts[:2]:
        content.append(chart_node(spec))
    if analysis.anomalies:
        content.append(_heading(1, "Unusual days and months"))
        content.append(
            _bullets(
                [
                    [
                        _text(a.headline, ["bold"]),
                        _text(f" ({VERDICTS[a.verdict]}). {a.detail}"),
                    ]
                    for a in analysis.anomalies
                ]
            )
        )
    content.append(_heading(1, "Notes"))
    content.append(_para(_text("Write your own notes and next steps here.", ["italic"])))

    return ReportDocument(
        cover=ReportCover(
            title=title,
            subtitle=f"What the data shows{span}",
            date=_day(datetime.now(UTC).date().isoformat()),
        ),
        doc={"type": "doc", "content": content},
    )


def get_document(session_id: str) -> ReportDocument:
    stored = storage.read_json(session_id, REPORT_DOC_FILE)
    return ReportDocument(**stored) if stored else starter(session_id)


def save_document(session_id: str, document: ReportDocument) -> ReportDocument:
    storage.write_json(session_id, REPORT_DOC_FILE, document.model_dump(mode="json"))
    return document


def reset_document(session_id: str) -> ReportDocument:
    storage.delete_file(session_id, REPORT_DOC_FILE)
    return get_document(session_id)


# --- the PDF -------------------------------------------------------------------------------

MARK_TAGS = {"bold": "b", "italic": "i", "underline": "u"}


def _inline(nodes: list[dict] | None) -> str:
    """Text with bold, italic and underline as reportlab's markup; everything else escaped."""
    parts: list[str] = []
    for node in nodes or []:
        if node.get("type") == "hardBreak":
            parts.append("<br/>")
            continue
        if node.get("type") != "text":
            continue
        text = escape(str(node.get("text", "")))
        for mark in node.get("marks") or []:
            tag = MARK_TAGS.get(mark.get("type"))
            if tag:
                text = f"<{tag}>{text}</{tag}>"
        parts.append(text)
    return "".join(parts)


def _style(base: ParagraphStyle, node: dict) -> ParagraphStyle:
    align = (node.get("attrs") or {}).get("textAlign")
    if align in ALIGN and align != "left":
        return ParagraphStyle(f"{base.name}-{align}", parent=base, alignment=ALIGN[align])
    return base


def _blocks(nodes: list[dict], depth: int = 0) -> list:
    flowables: list = []
    for node in nodes:
        kind = node.get("type")
        content = node.get("content") or []
        if kind == "paragraph":
            text = _inline(content)
            flowables.append(Paragraph(text, _style(BODY, node)) if text else Spacer(1, 8))
        elif kind == "heading":
            level = (node.get("attrs") or {}).get("level", 2)
            style = HEADINGS.get(level if level in HEADINGS else 3)
            flowables.append(Paragraph(_inline(content), _style(style, node)))
        elif kind in ("bulletList", "orderedList") and depth < 4:
            items = [
                ListItem(_blocks(item.get("content") or [], depth + 1) or [Spacer(1, 1)])
                for item in content
                if item.get("type") == "listItem"
            ]
            flowables.append(
                ListFlowable(
                    items,
                    bulletType="1" if kind == "orderedList" else "bullet",
                    start="1" if kind == "orderedList" else "•",
                    bulletFormat="%s." if kind == "orderedList" else None,
                    leftIndent=14,
                    bulletFontName="Body",
                    bulletFontSize=9,
                )
            )
        elif kind == "blockquote" and depth < 4:
            for inner in content:
                if inner.get("type") == "paragraph":
                    flowables.append(Paragraph(_inline(inner.get("content")), QUOTE))
        elif kind == "horizontalRule":
            flowables.append(HRFlowable(width="100%", color=colors.HexColor(RULE), spaceBefore=6,
                                        spaceAfter=8))  # fmt: skip
        elif kind == "pageBreak":
            flowables.append(PageBreak())
        elif kind == "chart":
            try:
                spec = ChartSpec(**((node.get("attrs") or {}).get("spec") or {}))
            except ValueError:
                continue  # a chart that does not read as one is left out
            flowables.append(_chart(spec))
    return flowables


def _logo(cover: ReportCover) -> Image | None:
    if not cover.logo:
        return None
    data = base64.b64decode(cover.logo.split(",", 1)[1])
    image = Image(io.BytesIO(data))
    scale = min(40 * mm / image.imageWidth, 22 * mm / image.imageHeight, 1.0)
    image.drawWidth, image.drawHeight = image.imageWidth * scale, image.imageHeight * scale
    image.hAlign = "LEFT"
    return image


COVER_ORG = ParagraphStyle(
    "cover-org", fontName="Body-Bold", fontSize=10, leading=14, textColor=MUTED, spaceAfter=10
)
COVER_TITLE = ParagraphStyle(
    "cover-title", fontName="Body-Bold", fontSize=30, leading=36, textColor=INK, spaceAfter=12
)
COVER_SUBTITLE = ParagraphStyle(
    "cover-subtitle", fontName="Body", fontSize=14, leading=19, textColor=MUTED
)
COVER_LABEL = ParagraphStyle("cover-label", fontName="Body-Bold", fontSize=8.5, textColor=MUTED)
COVER_VALUE = ParagraphStyle("cover-value", fontName="Body", fontSize=11, leading=15)


def _cover_flowables(cover: ReportCover) -> list:
    """A cover page of its own, laid out like the one in the editor."""
    if not any(
        (cover.logo, cover.organisation, cover.title, cover.subtitle, cover.prepared_by, cover.date)
    ):
        return []
    parts: list = [Spacer(1, 50 * mm)]
    logo = _logo(cover)
    if logo is not None:
        logo.hAlign = "LEFT"
        parts += [logo, Spacer(1, 14)]
    if cover.organisation:
        parts.append(Paragraph(escape(cover.organisation.upper()), COVER_ORG))
    if cover.title:
        parts.append(Paragraph(escape(cover.title), COVER_TITLE))
    if cover.subtitle:
        parts.append(Paragraph(escape(cover.subtitle), COVER_SUBTITLE))
    parts += [
        Spacer(1, 14),
        HRFlowable(width="100%", color=colors.HexColor(INK), thickness=1.2, spaceAfter=14),
    ]
    for label, value in (("Prepared by", cover.prepared_by), ("Date", cover.date)):
        if value:
            parts += [
                Paragraph(label, COVER_LABEL),
                Paragraph(escape(value), COVER_VALUE),
                Spacer(1, 8),
            ]
    return [KeepTogether(parts), PageBreak()]


def to_pdf(session_id: str, document: ReportDocument) -> tuple[bytes, str]:
    story = _cover_flowables(document.cover) + _blocks(document.doc.get("content") or [])
    if not story:
        story = [Paragraph("This report is empty.", BODY)]
    buffer = io.BytesIO()
    title = document.cover.title or "Report"
    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=title,
        author=document.cover.prepared_by or document.cover.organisation or "InsightPilot",
    )
    pdf.build(story, onFirstPage=_footer, onLaterPages=_footer)
    metadata = storage.read_json(session_id, "metadata.json") or {}
    stem = Path(str(metadata.get("filename") or "data")).stem or "data"
    name = f"{title} - {stem}.pdf" if document.cover.title else f"Report - {stem}.pdf"
    return buffer.getvalue(), name.replace("/", "-")


__all__ = ["chart_node", "get_document", "reset_document", "save_document", "to_pdf"]
