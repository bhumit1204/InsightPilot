"""Turn a sentence ("average salary of IT dept from 1 Nov to 1 Dec") into a request the app
already knows how to answer, then answer it with the app's own code.

The AI only fills in a form: which measure, how, which dates, which group. It sees the
question, the column names and the date range, never rows, values or results. Everything it
returns is checked here: unknown columns are dropped, and values like "IT" are matched
against the real data on this server, so the AI never needs to see them.
"""

import difflib
import re
from datetime import date

import pandas as pd

from app.core.errors import AppError
from app.models.analysis import Controls, Question
from app.models.dashboard import Tile
from app.models.interpret import Interpretation
from app.services import llm, questions
from app.services.analysis_inputs import group_labels, grouping_columns
from app.services.analysis_service import ViewRequest, get_analysis, load_view
from app.services.dashboard import render_tile
from app.services.focus import phrase
from app.services.measures import HOW_LABELS
from app.services.profile_service import get_profile, load_typed_data
from app.services.wording import humanize_column

SHOWS = ["number", "line", "lines", "bars", "table"]
KINDS = ["top", "growth", "compare", "peak", "why", "day"]
GRAINS = ["daily", "weekly", "monthly", "quarterly", "yearly"]
MAX_VALUES_PER_COLUMN = 5000

FUNCTION = {
    "name": "make_request",
    "description": "Turn the user's request into a card or a question the app can answer.",
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["card", "question", "clarify", "unsupported"],
                "description": "card: a number, chart or table. question: top, growth, "
                "compare, peak or why. clarify: one detail is missing. unsupported: the "
                "measures, methods and columns listed cannot answer it.",
            },
            "measure": {"type": "string", "description": "A measure id from the list."},
            "how": {"type": "string", "enum": list(HOW_LABELS)},
            "show": {"type": "string", "enum": SHOWS},
            "by": {"type": "string", "description": "A group column, for bars, tables, top."},
            "grain": {"type": "string", "enum": GRAINS},
            "start": {"type": "string", "description": "YYYY-MM-DD, first day included."},
            "end": {"type": "string", "description": "YYYY-MM-DD, last day included."},
            "filters": {
                "type": "array",
                "description": "Only rows with these values, exactly as the user wrote them.",
                "items": {
                    "type": "object",
                    "properties": {
                        "column": {"type": "string", "description": "Group column, if known."},
                        "value": {"type": "string"},
                    },
                    "required": ["value"],
                },
            },
            "question": {"type": "string", "enum": KINDS},
            "order": {"type": "string", "enum": ["most", "least"]},
            "period": {
                "type": "string",
                "description": "For day: the day YYYY-MM-DD, or a few days as "
                "YYYY-MM-DD..YYYY-MM-DD.",
            },
            "compare_start": {"type": "string", "description": "For day: compare with from"},
            "compare_end": {"type": "string", "description": "For day: compare with to"},
            "before": {"type": "string", "description": "Earlier period: 2024, 2024Q3, 2024-07"},
            "after": {"type": "string", "description": "Later period, same format."},
            "message": {"type": "string", "description": "For clarify and unsupported."},
            "choices": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["action"],
    },
}

RULES = """You turn a request about a table of data into one call to make_request.
You never see the data and you never calculate anything: the app does that.

Cards:
- One number over a period or group ("average salary of IT in November"): show=number.
- Over time: show=line, or show=lines with by=<group column> for one line per group.
- Compared across groups ("salary by department"): show=bars, or show=table if asked.
Questions (action=question):
- top: which group has the most/least (by=<group column>, order).
- growth: which group grew the most between two periods (by, before, after).
- compare: one period against another (before, after).
- peak: when it was highest or lowest (order).
- why: why it changed between two periods (before, after).
- day: why one day (or a few days) was high or low: period=YYYY-MM-DD, order=least for
  low, most for high. If the user says what to compare with ("than earlier in January",
  "than 1-12 Jan"), give compare_start and compare_end; otherwise leave them out.
Periods are years (2025), quarters (2025Q3) or months (2025-07). Leave them out to let
the app pick the last two.

Use only the measure ids, methods and group columns listed. "average" is how=mean,
"total" is sum, "number of"/"how many" is the measure __rows__ with how=count, "highest"
is max, "lowest" is min, "typical" is median. Put values the user names ("IT", "North")
in filters exactly as written; give the column only if you are sure. Dates are YYYY-MM-DD;
"from 1 Nov to 1 Dec" means start 1 Nov, end 1 Dec. Years left out mean the latest year
in the data that makes sense. If something essential is missing, use clarify with a
short question and up to 4 choices. If the listed measures and columns cannot answer it
(a calculation between two columns, a forecast, data that is not there), use
unsupported and say what is missing in one short sentence."""


# --- what the AI is told about the data ------------------------------------------------------


def _schema_text(controls: Controls, today: date) -> str:
    lines = [f"Today is {today.isoformat()}."]
    if controls.date_min and controls.date_max:
        lines.append(f"The data runs from {controls.date_min} to {controls.date_max}.")
    else:
        lines.append("The data has no dates.")
    lines.append("Measures (id: label; methods, recommended first):")
    for m in controls.measures:
        methods = sorted(m.methods, key=lambda x: not x.recommended)
        lines.append(f"- {m.id}: {m.label}; {', '.join(x.how for x in methods)}")
    if controls.groups:
        lines.append("Group columns (column: label):")
        lines += [f"- {g.column}: {g.label}" for g in controls.groups]
    available = [g.grain for g in controls.grains if g.available]
    if available:
        lines.append(f"Time scales: {', '.join(available)}.")
    return "\n".join(lines)


# --- checking what came back ---------------------------------------------------------------


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _pick(value: str | None, options: dict[str, str]) -> str | None:
    """Match an id or label the AI gave to one of `options` (id -> label)."""
    if not value:
        return None
    if value in options:
        return value
    wanted = _norm(value)
    for key, label in options.items():
        if wanted in (_norm(key), _norm(label)):
            return key
    names = {_norm(label): key for key, label in options.items()}
    names.update({_norm(key): key for key in options})
    close = difflib.get_close_matches(wanted, list(names), n=1, cutoff=0.75)
    return names[close[0]] if close else None


def _values(session_id: str) -> dict[str, list[str]]:
    df = load_typed_data(session_id)
    columns = grouping_columns(df, get_profile(session_id))
    out = {}
    for column in columns:
        labels = group_labels(df[column]).dropna().unique()
        out[column] = [str(v) for v in labels[:MAX_VALUES_PER_COLUMN]]
    return out


def _match_value(value: str, column: str | None, values: dict[str, list[str]]):
    """Find "it dept" among the real values. Returns (column, value) or close guesses."""
    columns = [column] if column in values else list(values)
    wanted = _norm(value)
    trimmed = re.sub(r"\b(dept|department|team|region|city|state|store|category)\b", "", wanted)
    trimmed = trimmed.strip() or wanted
    for target in (wanted, trimmed):
        hits = [(c, v) for c in columns for v in values[c] if _norm(v) == target]
        if len(hits) == 1:
            return hits[0], []
        if hits:  # the same value in two columns: ask which
            return None, [f"{v} ({humanize_column(c).lower()})" for c, v in hits]
    # "Information Technology" for "IT": initials, then words inside a longer name.
    hits = [
        (c, v)
        for c in columns
        for v in values[c]
        if len(trimmed) >= 2
        and (
            "".join(w[0] for w in _norm(v).split()) == trimmed.replace(" ", "")
            or (len(trimmed) >= 3 and re.search(rf"\b{re.escape(trimmed)}\b", _norm(v)))
        )
    ]
    if len(hits) == 1:
        return hits[0], []
    # Short forms: "engg" for Engineering, "mktg" for Marketing (letters in order, same start).
    if not hits and len(trimmed) >= 3 and " " not in trimmed:
        hits = [
            (c, v)
            for c in columns
            for v in values[c]
            if _norm(v).startswith(trimmed[0]) and _in_order(trimmed, _norm(v))
        ]
        if len(hits) == 1:
            return hits[0], []
    pool = {_norm(v): (c, v) for c in columns for v in values[c]}
    close = difflib.get_close_matches(trimmed, list(pool), n=4, cutoff=0.6)
    if len(close) == 1 and not hits:
        return pool[close[0]], []
    guesses = hits[:4] or [pool[k] for k in close]
    return None, [v for _, v in guesses]


def _in_order(short: str, long: str) -> bool:
    letters = iter(long)
    return all(ch in letters for ch in short)


def _day(value: str | None, notes: list[str]) -> str | None:
    if not value:
        return None
    try:
        return pd.Timestamp(value).date().isoformat()
    except (ValueError, TypeError):
        notes.append(f"“{value}” is not a date I could use, so it was left out.")
        return None


def _filters(raw, values: dict[str, list[str]]) -> tuple[list[str], Interpretation | None]:
    found: list[str] = []
    for item in raw or []:
        if not isinstance(item, dict) or not str(item.get("value", "")).strip():
            continue
        value = str(item["value"]).strip()
        column = item.get("column")
        if column not in values:
            column = _pick(column, {c: humanize_column(c) for c in values}) if column else None
        match, guesses = _match_value(value, column, values)
        if match:
            found.append(f"{match[0]}={match[1]}")
            continue
        if guesses:
            return found, Interpretation(
                kind="clarify",
                message=f"I could not find “{value}” exactly. Which one did you mean?",
                choices=guesses,
            )
        return found, Interpretation(
            kind="clarify",
            message=f"I could not find “{value}” in your data. Check the spelling, or name "
            "the column it is in.",
        )
    return list(dict.fromkeys(found)), None


# --- the result ------------------------------------------------------------------------------


def _card(session_id: str, args: dict, controls: Controls, values, notes) -> Interpretation:
    measures = {m.id: m.label for m in controls.measures}
    measure = _pick(args.get("measure"), measures)
    if args.get("measure") and not measure:
        notes.append(f"There is no “{args['measure']}” here, so the main measure is used.")
    methods = next((m.methods for m in controls.measures if m.id == measure), [])
    how = args.get("how") if args.get("how") in {x.how for x in methods} else None
    if args.get("how") and measure and not how:
        notes.append(f"{HOW_LABELS.get(args['how'], args['how'])} does not suit this measure.")
    groups = {g.column: g.label for g in controls.groups}
    by = _pick(args.get("by"), groups)
    show = args.get("show") if args.get("show") in SHOWS else None
    if show in ("bars", "table") and not by:
        show = "number"
    if show == "lines" and not by:
        show = "line"
    if show is None:
        show = "bars" if by else "number"
    grain = args.get("grain") if args.get("grain") in GRAINS else None

    filters, problem = _filters(args.get("filters"), values)
    if problem:
        return problem
    start, end = _day(args.get("start"), notes), _day(args.get("end"), notes)
    if start and end and start > end:
        start, end = end, start
    if show in ("line", "lines") and not controls.date_max:
        return Interpretation(kind="unsupported", message="This data has no dates to draw over.")

    tile = Tile(
        id="ask",
        measure=measure,
        how=how,
        show=show,
        by=by if show in ("bars", "table") else None,
        split=by if show == "lines" else None,
        grain=grain,
        over="all",
        start=start,
        end=end,
        filters=filters,
    )
    view = load_view(session_id, ViewRequest(measure=measure, how=how, start=start, end=end,
                                             filters=filters))  # fmt: skip
    notes += view.notes
    if show != "number" and (filters or start or end):
        # The chart's own title leaves out filters and dates.
        tile.title = phrase(view, by if show in ("bars", "table") else None)[:120]
    render = render_tile(session_id, tile, None, None, [])
    group = humanize_column(by).lower() if by else ""
    how_shown = {
        "number": "as one number",
        "line": "over time",
        "lines": f"over time, one line per {group}",
        "bars": f"by {group}",
        "table": f"as a table by {group}",
    }[show]
    return Interpretation(
        kind="card",
        sentence=f"{phrase(view)}, {how_shown}",
        tile=tile,
        start=start,
        end=end,
        filters=filters,
        render=render,
        notes=notes,
    )


def _question(session_id: str, args: dict, controls: Controls, values, notes) -> Interpretation:
    kind = args.get("question")
    if kind not in KINDS:
        return Interpretation(kind="clarify", message="What would you like to know about it?")
    measures = {m.id: m.label for m in controls.measures}
    groups = {g.column: g.label for g in controls.groups}
    filters, problem = _filters(args.get("filters"), values)
    if problem:
        return problem
    measure = _pick(args.get("measure"), measures)
    methods = next((m.methods for m in controls.measures if m.id == measure), [])
    if kind == "day":
        period = _day(args.get("period") or args.get("start"), notes)
        last = _day(args.get("end"), notes) if not args.get("period") else None
        if not period:
            return Interpretation(kind="clarify", message="Which day do you mean?")
        if last and last != period:
            period = f"{period}..{last}"
        b0 = _day(args.get("compare_start"), notes)
        b1 = _day(args.get("compare_end"), notes)
        compare = f"{b0}..{b1 or b0}" if b0 else None
        question = Question(
            kind="day",
            measure=measure,
            how=args.get("how") if args.get("how") in {x.how for x in methods} else None,
            group=_pick(args.get("by"), groups),
            order=args.get("order") if args.get("order") in ("most", "least") else "most",
            period=period,
            before=compare,
            filters=filters,
        )
        answer = questions.answer(session_id, question)
        return Interpretation(kind="question", sentence=answer.text,
                              question=answer.question, answer=answer, notes=notes)  # fmt: skip
    question = Question(
        kind=kind,
        measure=measure,
        how=args.get("how") if args.get("how") in {x.how for x in methods} else None,
        group=_pick(args.get("by"), groups) if kind in ("top", "growth") else None,
        order=args.get("order") if args.get("order") in ("most", "least") else "most",
        before=args.get("before") or None,
        after=args.get("after") or None,
        filters=filters,
    )
    if question.before and question.after:
        # "2025-07" means months, "2025Q3" quarters, "2025" years.
        key = str(question.after)
        question.grain = "monthly" if "-" in key else "quarterly" if "Q" in key else "yearly"
    try:
        answer = questions.answer(session_id, question)
    except AppError:
        if not (question.before or question.after):
            raise
        notes.append("Those periods could not be used, so the latest two are compared.")
        question = question.model_copy(update={"before": None, "after": None, "grain": None})
        answer = questions.answer(session_id, question)
    return Interpretation(
        kind="question", sentence=answer.text, question=answer.question, answer=answer,
        notes=notes,
    )  # fmt: skip


def interpret(session_id: str, text: str, transport=None) -> Interpretation:
    controls = get_analysis(session_id, ViewRequest()).controls
    system = f"{RULES}\n\n{_schema_text(controls, date.today())}"
    args = llm.call_function(system, text.strip(), FUNCTION, transport=transport)
    action = args.get("action") or ("question" if args.get("question") else "card")
    notes: list[str] = []
    if action in ("clarify", "unsupported"):
        message = str(args.get("message") or "").strip()[:300]
        return Interpretation(
            kind=action,
            message=message
            or ("Could you say a bit more?" if action == "clarify" else "I cannot do that yet."),
            choices=[str(c)[:80] for c in (args.get("choices") or [])[:4]],
        )
    values = _values(session_id)
    try:
        if action == "question":
            return _question(session_id, args, controls, values, notes)
        return _card(session_id, args, controls, values, notes)
    except AppError as error:
        return Interpretation(kind="clarify", message=error.message)
