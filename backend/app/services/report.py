"""A PDF report of one view: what the data is, what stands out, unusual days, and the charts.

Built from the same analysis the page shows, so the PDF and the screen always agree.
Charts are drawn with matplotlib in the same colours as the app; the text uses DejaVu Sans,
which has the rupee sign (₹) that the PDF standard fonts lack.
"""

import io
from datetime import UTC, datetime
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")  # no screen on a server

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from app.models.analysis import Analysis, ChartSpec, ValueFormat  # noqa: E402
from app.services import storage  # noqa: E402
from app.services.analysis_service import ViewRequest, get_analysis  # noqa: E402
from app.services.context_service import get_context  # noqa: E402
from app.services.profile_service import get_profile  # noqa: E402
from app.services.wording import GRAIN_NOUNS, format_amount, format_percent  # noqa: E402

# The app's light theme: ink, muted ink, rules, and the checked series colours.
INK = "#14213d"
MUTED = "#51607a"
RULE = "#cfd8cc"
SERIES = ["#1f5fa8", "#f47230", "#00b894", "#f2a600"]
OTHER = "#8a94a6"
ROUTE = "#b5267b"
VERDICTS = {
    "data_problem": "Possible data problem",
    "likely_real": "Looks like a real change",
    "unclear": "Cause not clear from the data",
}

_FONT_DIR = Path(font_manager.findfont("DejaVu Sans")).parent
pdfmetrics.registerFont(TTFont("Body", str(_FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(_FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("Body-Italic", str(_FONT_DIR / "DejaVuSans-Oblique.ttf")))
pdfmetrics.registerFont(TTFont("Body-BoldItalic", str(_FONT_DIR / "DejaVuSans-BoldOblique.ttf")))
pdfmetrics.registerFontFamily(
    "Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-BoldItalic"
)

STYLES = {
    "title": ParagraphStyle("title", fontName="Body-Bold", fontSize=20, leading=25,
                            textColor=INK, spaceAfter=4),
    "lead": ParagraphStyle("lead", fontName="Body", fontSize=11, leading=15, textColor=MUTED,
                           spaceAfter=2),
    "h2": ParagraphStyle("h2", fontName="Body-Bold", fontSize=14, leading=18, textColor=INK,
                         spaceBefore=12, spaceAfter=6),
    "h3": ParagraphStyle("h3", fontName="Body-Bold", fontSize=10.5, leading=14, textColor=INK),
    "body": ParagraphStyle("body", fontName="Body", fontSize=9.5, leading=13.5, textColor=INK,
                           alignment=TA_LEFT),
    "muted": ParagraphStyle("muted", fontName="Body", fontSize=8.5, leading=12,
                            textColor=MUTED),
    "bullet": ParagraphStyle("bullet", fontName="Body", fontSize=9, leading=13, textColor=INK,
                             leftIndent=12, bulletIndent=2),
}  # fmt: skip


def _fmt(value: float, fmt: ValueFormat) -> str:
    if fmt.percent:
        return format_percent(value)
    return format_amount(value, fmt.currency, fmt.indian)


def chart_png(spec: ChartSpec, width_mm: float = 174) -> bytes:
    """One chart as a PNG, in the app's colours, labelled like the page."""
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
    horizontal_bars = spec.kind == "bar" and spec.horizontal
    height = max(1.8, 0.32 * len(spec.categories) + 0.6) if horizontal_bars else 2.6
    fig, ax = plt.subplots(figsize=(width_mm / 25.4, height), dpi=200)
    fmt = spec.value_format
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(RULE)
    ax.tick_params(colors=MUTED, length=0)

    if spec.kind == "waterfall":
        values = [v or 0.0 for v in spec.series[0].values]
        last = len(values) - 1
        running, bottoms, heights, colours = values[0], [], [], []
        for i, value in enumerate(values):
            if i in (0, last):
                bottoms.append(0.0)
                heights.append(value)
                colours.append(SERIES[0])
                continue
            bottoms.append(running if value >= 0 else running + value)
            heights.append(abs(value))
            colours.append(SERIES[2] if value >= 0 else SERIES[1])
            running += value
        ax.bar(range(len(values)), heights, bottom=bottoms, color=colours, width=0.6)
        low = min(b for b in bottoms[1:-1] + [values[0], values[-1]])
        high = max(b + h for b, h in zip(bottoms, heights, strict=True))
        pad = (high - low) * 0.15 or abs(high) * 0.05
        if low > 0:  # cut the scale so small steps show, as on screen
            ax.set_ylim(bottom=max(0, low - pad), top=high + pad)
        ax.set_xticks(range(len(values)))
        ax.set_xticklabels(spec.categories, rotation=20, ha="right", fontsize=7)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: _fmt(v, fmt)))
        ax.grid(axis="y", color=RULE, linewidth=0.6)
    elif spec.kind == "line":
        x = range(len(spec.categories))
        for index, series in enumerate(spec.series):
            color = OTHER if series.other else SERIES[index % len(SERIES)]
            style = {"linewidth": 1.6}
            if spec.id == "forecast" and index:  # likely path dashed, the range dotted
                color = SERIES[0] if index == 1 else MUTED
                style = {"linewidth": 1.6, "linestyle": "--"} if index == 1 else {
                    "linewidth": 1, "linestyle": ":"}  # fmt: skip
            values = [float("nan") if v is None else v for v in series.values]
            ax.plot(x, values, color=color, label=series.name, **style)
        for mark in spec.marks:  # unusual periods, circled as on the page
            if mark.category in spec.categories:
                i = spec.categories.index(mark.category)
                value = spec.series[0].values[i]
                if value is not None:
                    ax.scatter([i], [value], s=60, facecolors="none", edgecolors=ROUTE,
                               linewidths=1.5, zorder=3)  # fmt: skip
        step = max(1, len(spec.categories) // 8)
        ax.set_xticks(list(x)[::step])
        ax.set_xticklabels(spec.categories[::step])
        ax.grid(axis="y", color=RULE, linewidth=0.6)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: _fmt(v, fmt)))
        if not fmt.average:
            ax.set_ylim(bottom=min(0, ax.get_ylim()[0]))
        if len(spec.series) > 1:
            ax.legend(frameon=False, loc="upper left", ncol=len(spec.series), fontsize=7.5)
    elif horizontal_bars:
        values = [v or 0 for v in spec.series[0].values]
        y = range(len(values))
        bar_colors = [
            OTHER if name.endswith(" others") and i == len(values) - 1 else SERIES[0]
            for i, name in enumerate(spec.categories)
        ]
        ax.barh(y, values, color=bar_colors, height=0.6)
        ax.set_yticks(list(y))
        ax.set_yticklabels(spec.categories)
        ax.invert_yaxis()
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: _fmt(v, fmt)))
        ax.grid(axis="x", color=RULE, linewidth=0.6)
        top = max(values) if values else 0
        for i, value in enumerate(values):  # the value at the end of each bar
            ax.text(value + top * 0.01, i, _fmt(value, fmt), va="center", color=INK,
                    fontsize=7.5)  # fmt: skip
        ax.set_xlim(right=top * 1.18 if top > 0 else None)
    else:
        values = [v or 0 for v in spec.series[0].values]
        ax.bar(range(len(values)), values, color=SERIES[0], width=0.8)
        ax.set_xticks(range(len(values)))
        ax.set_xticklabels(spec.categories, rotation=30, ha="right", fontsize=6.5)
        ax.grid(axis="y", color=RULE, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    plt.close(fig)
    return buffer.getvalue()


def _p(text: str, style: str = "body") -> Paragraph:
    return Paragraph(escape(text), STYLES[style])


def _chart(spec: ChartSpec) -> KeepTogether:
    png = chart_png(spec)
    image = Image(io.BytesIO(png))
    scale = (174 * mm) / image.imageWidth
    image.drawWidth, image.drawHeight = image.imageWidth * scale, image.imageHeight * scale
    parts = [_p(spec.title, "h3")]
    if spec.caption:
        parts.append(_p(spec.caption, "muted"))
    parts += [Spacer(1, 3), image]
    if spec.note:
        parts.append(_p(spec.note, "muted"))
    parts.append(Spacer(1, 10))
    return KeepTogether(parts)


def _view_sentence(analysis: Analysis) -> str:
    view, controls = analysis.view, analysis.controls
    measure = next((m for m in controls.measures if m.id == view.measure), None)
    method = next((x for x in measure.methods if x.how == view.how), None) if measure else None
    parts = []
    if measure:
        how = f"{method.label.lower()} of " if method and len(measure.methods) > 1 else ""
        parts.append(f"Showing the {how}{measure.label}")
    if view.grain:
        parts.append(f"per {GRAIN_NOUNS.get(view.grain, view.grain)}")
    if view.start or view.end:
        first, last = view.start or controls.date_min, view.end or controls.date_max
        parts.append(f"from {_day(first)} to {_day(last)}")
    sentence = " ".join(parts)
    if view.filters:
        labels = {g.column: g.label for g in controls.groups}
        only = ", ".join(f"{labels.get(f.column, f.column)}: {f.value}" for f in view.filters)
        sentence += f", only including {only}"
    return sentence + "."


def _day(iso: str | None) -> str:
    """ "2019-01-01" -> "1 Jan 2019" (built by hand: "%-d" does not work on Windows)."""
    if not iso:
        return ""
    day = datetime.fromisoformat(iso[:10])
    return f"{day.day} {day.strftime('%b %Y')}"


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Body", 7.5)
    canvas.setFillColor(colors.HexColor(MUTED))
    canvas.drawString(18 * mm, 10 * mm, "InsightPilot · numbers computed exactly from your file")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_report(session_id: str, request: ViewRequest | None = None) -> tuple[bytes, str]:
    """The PDF and a file name for it."""
    analysis = get_analysis(session_id, request)
    context = get_context(session_id)
    profile = get_profile(session_id)
    metadata = storage.read_json(session_id, "metadata.json") or {}
    filename = str(metadata.get("filename") or "data.csv")

    title = context.domain_label if context.domain != "general" else "Your data"
    if context.region and context.region != "Global":
        title += f", {context.region}"
    time = profile.get("time") or {}
    span = f" from {_day(time['start'])} to {_day(time['end'])}" if time.get("start") else ""
    story: list = [
        _p(title, "title"),
        _p(f"{profile['rows']:,} records in {filename}{span}.", "lead"),
        *(
            [_p(f"This report uses {analysis.rows:,} of them.", "lead")]
            if analysis.rows < profile["rows"]
            else []
        ),
        _p(_view_sentence(analysis), "lead"),
        _p(f"Made on {_day(datetime.now(UTC).date().isoformat())}.", "muted"),
    ]
    if analysis.notes:
        story += [_p(note, "muted") for note in analysis.notes]

    if analysis.insights:
        story.append(_p("What stands out", "h2"))
        for card in analysis.insights:
            story.append(
                KeepTogether(
                    [
                        _p(card.headline, "h3"),
                        *([_p(card.detail, "body")] if card.detail else []),
                        Spacer(1, 5),
                    ]
                )
            )

    if analysis.anomalies:
        story.append(_p("Unusual days and months", "h2"))
        story.append(
            _p("Compared with what was usual around each one, and checked for causes.", "muted")
        )
        for anomaly in analysis.anomalies:
            block = [
                _p(f"{anomaly.headline} · {VERDICTS[anomaly.verdict]}", "h3"),
                _p(anomaly.detail, "body"),
            ]
            block += [
                Paragraph(escape(check.text), STYLES["bullet"], bulletText="•")
                for check in anomaly.checks
            ]
            block.append(Spacer(1, 6))
            story.append(KeepTogether(block))

    if analysis.charts:
        story.append(_p("Charts", "h2"))
        story += [_chart(spec) for spec in analysis.charts]

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"InsightPilot report: {title}",
        author="InsightPilot",
    )
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    stem = Path(filename).stem or "data"
    return buffer.getvalue(), f"InsightPilot report - {stem}.pdf"
