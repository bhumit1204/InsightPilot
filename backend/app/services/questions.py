"""Answers to everyday questions about the data, worked out by rules. No AI.

Four kinds of question cover most of what people ask a sales or expenses sheet:
- top:     Which region has the most revenue (in 2025)?
- growth:  Which region grew the most from 2024 to 2025?
- compare: How did 2025 compare with 2024?
- peak:    When was revenue highest?
Each answer is one plain sentence, a chart that shows it, and follow-up questions.
"""

from dataclasses import dataclass

import pandas as pd

from app.core.errors import AppError
from app.models.analysis import ChartSeries, ChartSpec
from app.models.questions import Answer, PeriodOption, Question, QuestionOptions, Suggestion
from app.services.analysis_inputs import (
    FREQ,
    Grouping,
    Inputs,
    build_inputs,
    clean_number,
    full_periods,
    group_totals,
    grouping_columns,
    series_by_period,
    time_column,
)
from app.services.analysis_service import apply_filters, parse_filters
from app.services.charts import breakdown_chart, trend_chart, value_format
from app.services.context_service import get_context
from app.services.measures import Measure, build_measure
from app.services.profile_service import get_profile, load_typed_data
from app.services.wording import (
    GRAIN_NOUNS,
    format_percent,
    humanize_column,
    period_label,
    plural_label,
    singular_label,
)

MIN_SHARE_FOR_GROWTH = 0.05  # going from 2 to 5 sales is +150% but means nothing
VAGUE_NOUNS = {"amount", "total", "value", "sum", "net", "gross", "spend"}
SAME = 0.01  # under 1%: "about the same"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass
class Data:
    """Everything a question needs, loaded once."""

    df: pd.DataFrame  # after filters
    profile: dict
    context: dict
    measure: Measure
    time: str | None
    grain: str | None  # the grain questions compare: year, else quarter, else month
    periods: pd.PeriodIndex
    groups: list[str]
    best_group: str | None  # the grouping that tells the most, for suggestions


def _period_axis(df: pd.DataFrame, profile: dict, time: str | None):
    """Complete years if there are two or more, else quarters, else months."""
    if time is None:
        return None, pd.PeriodIndex([], freq="Y")
    dates = df[time].dropna()
    if dates.nunique() < 2:
        return None, pd.PeriodIndex([], freq="Y")
    info = profile.get("time") or {}
    regular = bool(info.get("regular")) and time == info.get("column")
    details = next((c["details"] for c in profile["column_details"] if c["name"] == time), {})
    whole_years = bool(details.get("from_year"))
    for grain in ("yearly", "quarterly", "monthly"):
        periods, _ = full_periods(dates, grain, regular, whole_years)
        observed = set(dates.dt.to_period(FREQ[grain]).unique())
        periods = pd.PeriodIndex([p for p in periods if p in observed], freq=FREQ[grain])
        if len(periods) >= 2:
            return grain, periods
        if whole_years:
            break
    return None, pd.PeriodIndex([], freq="Y")


def _load(session_id: str, question: Question | None = None) -> Data:
    profile = get_profile(session_id)
    context = get_context(session_id).model_dump()
    full = load_typed_data(session_id)
    time = time_column(full, profile, context)
    groups = grouping_columns(full, profile)
    filters = parse_filters(question.filters if question else [], groups)
    df = apply_filters(full, filters)
    measure, _ = build_measure(
        full,
        profile,
        context,
        question.measure if question else None,
        question.how if question else None,
        time,
    )
    grain, periods = _period_axis(full, profile, time)
    ranked = build_inputs(full, profile, context, measure).groupings
    return Data(
        df=df,
        profile=profile,
        context=context,
        measure=measure,
        time=time,
        grain=grain,
        periods=periods,
        groups=groups,
        best_group=ranked[0].column if ranked else (groups[0] if groups else None),
    )


# --- words ---------------------------------------------------------------------------------


def _amount(m: Measure, order: str) -> str:
    """ "the most revenue (INR)", "the highest average salary", "the fewest records"."""
    most = order == "most"
    if m.how == "count":
        return "the most records" if most else "the fewest records"
    if m.how in ("sum", "latest"):
        # "the most amount" reads wrong: vague nouns get "the highest total amount".
        if m.noun.split(" (")[0] in VAGUE_NOUNS:
            total = "" if m.noun.startswith("total") else "total "
            return f"the {'highest' if most else 'lowest'} {total}{m.noun}"
        return f"the {'most' if most else 'least'} {m.noun}"
    return f"the {'highest' if most else 'lowest'} {m.what_lower}"


def _label(data: Data, key: str | None) -> str:
    if not key or data.grain is None:
        return ""
    return period_label(pd.Period(key, freq=FREQ[data.grain]), data.grain)


def _focus(question: Question) -> str:
    """ " for South" when the question is about one group."""
    values = [f.partition("=")[2] for f in question.filters]
    return f" for {' and '.join(values)}" if values else ""


def question_text(data: Data, q: Question) -> str:
    m = data.measure
    one = singular_label(q.group) if q.group else ""
    focus = _focus(q)
    if q.kind == "top":
        when = f" in {_label(data, q.period)}" if q.period else ""
        return f"Which {one} has {_amount(m, q.order)}{when}{focus}?"
    if q.kind == "growth":
        verb = "grew the most" if q.order == "most" else "fell the most"
        what = "" if m.how in ("sum", "count") else f" in {m.what_lower}"
        span = f"from {_label(data, q.before)} to {_label(data, q.after)}"
        return f"Which {one} {verb}{what} {span}{focus}?"
    if q.kind == "compare":
        return f"How did {_label(data, q.after)} compare with {_label(data, q.before)}{focus}?"
    if m.how == "count":
        return f"When were there the {'most' if q.order == 'most' else 'fewest'} records{focus}?"
    word = "highest" if q.order == "most" else "lowest"
    return f"When was {m.what_lower} {word}{focus}?"


# --- the four answers ----------------------------------------------------------------------


def _in_period(data: Data, frame: pd.DataFrame, key: str) -> pd.DataFrame:
    assert data.time and data.grain
    period = pd.Period(key, freq=FREQ[data.grain])
    return frame[frame[data.time].dt.to_period(FREQ[data.grain]) == period]


def _check_group(data: Data, q: Question) -> str:
    group = q.group or data.best_group
    if group not in data.groups:
        raise AppError("INVALID_QUESTION", "Pick a column to compare, like region or product.")
    return group


def _check_periods(data: Data, q: Question) -> tuple[str, str]:
    keys = [str(p) for p in data.periods]
    if len(keys) < 2:
        raise AppError(
            "INVALID_QUESTION", "This data does not cover two complete periods to compare."
        )
    before = q.before or keys[-2]
    after = q.after or keys[-1]
    if before not in keys or after not in keys:
        raise AppError("INVALID_QUESTION", "Pick periods from the list.")
    if before == after:
        raise AppError("INVALID_QUESTION", "Pick two different periods to compare.")
    if keys.index(before) > keys.index(after):
        before, after = after, before
    return before, after


def _top(data: Data, q: Question) -> Answer:
    group = _check_group(data, q)
    q = q.model_copy(update={"group": group})
    frame = data.df
    if q.period:
        if q.period not in [str(p) for p in data.periods]:
            raise AppError("INVALID_QUESTION", "Pick a period from the list.")
        frame = _in_period(data, frame, q.period)
    m = data.measure
    totals = group_totals(frame, group, m).sort_values(ascending=q.order == "least")
    if totals.empty:
        raise AppError("INVALID_QUESTION", "There is no data for that choice.")
    name, value = str(totals.index[0]), float(totals.iloc[0])
    when = f" in {_label(data, q.period)}" if q.period else ""
    headline = f"{name} has {_amount(m, q.order)}{when}: {m.fmt(value)}."
    detail = None
    if m.shares_make_sense and (totals >= 0).all() and totals.sum() > 0:
        detail = f"That is {format_percent(value / float(totals.sum()))} of the total."
    if len(totals) > 1:
        second, second_value = str(totals.index[1]), float(totals.iloc[1])
        detail = f"{detail + ' ' if detail else ''}Next is {second}, at {m.fmt(second_value)}."

    grouping = Grouping(group, humanize_column(group), len(totals), 1.0)
    chart = breakdown_chart(Inputs(frame, m, None, [grouping]), grouping, "answer")
    chart.title += when
    follow = []
    if len(data.periods) >= 2:
        before, after = str(data.periods[-2]), str(data.periods[-1])
        follow.append(
            Question(
                kind="compare", measure=m.id, how=m.how, before=before, after=after,
                filters=[*q.filters, f"{group}={name}"],
            )
        )  # fmt: skip
        follow.append(
            Question(kind="growth", measure=m.id, how=m.how, group=group, before=before,
                     after=after, filters=q.filters)
        )  # fmt: skip
    return _answer(data, q, headline, detail, chart, follow)


def _growth(data: Data, q: Question) -> Answer:
    group = _check_group(data, q)
    before, after = _check_periods(data, q)
    q = q.model_copy(update={"group": group, "before": before, "after": after})
    m = data.measure
    b = group_totals(_in_period(data, data.df, before), group, m)
    a = group_totals(_in_period(data, data.df, after), group, m)
    both = pd.concat({"before": b, "after": a}, axis=1).dropna()
    if m.shares_make_sense and both["before"].sum() > 0:
        both = both[both["before"] >= MIN_SHARE_FOR_GROWTH * both["before"].sum()]
    both = both[both["before"] != 0]
    if both.empty:
        raise AppError("INVALID_QUESTION", "No group has data in both periods.")
    change = ((both["after"] - both["before"]) / both["before"].abs()).sort_values(ascending=False)
    one, many = singular_label(group), plural_label(group)
    span_b, span_a = _label(data, before), _label(data, after)
    pick = change.index[0] if q.order == "most" else change.index[-1]
    value = float(change[pick])
    if q.order == "most":
        if value >= 0:
            headline = (
                f"{pick} grew the most from {span_b} to {span_a}: up {format_percent(value)}."
            )
        else:
            headline = (
                f"All {many} fell from {span_b} to {span_a}. "
                f"{pick} fell the least: down {format_percent(value)}."
            )
    elif value < 0:
        headline = f"{pick} fell the most from {span_b} to {span_a}: down {format_percent(value)}."
    else:
        headline = (
            f"No {one} fell from {span_b} to {span_a}. "
            f"{pick} grew the least: up {format_percent(value)}."
        )
    detail = (
        f"{m.fmt(both.loc[pick, 'after'])} in {span_a}, against "
        f"{m.fmt(both.loc[pick, 'before'])} in {span_b}."
    )
    fmt = value_format(Inputs(data.df, m, None, []))
    chart = ChartSpec(
        id="answer",
        kind="bar",
        horizontal=True,
        title=f"Change from {span_b} to {span_a}, by {humanize_column(group).lower()}",
        caption=f"{m.what} in {span_a} against {span_b}.",
        reading="Bars to the right grew; bars to the left fell.",
        value_label="Change",
        value_format=fmt.model_copy(update={"percent": True, "currency": None}),
        categories=[str(n) for n in change.index],
        series=[ChartSeries(name="Change", values=[clean_number(v) for v in change])],
    )
    follow = [
        Question(kind="top", measure=m.id, how=m.how, group=group, period=after,
                 filters=q.filters),
        Question(kind="compare", measure=m.id, how=m.how, before=before, after=after,
                 filters=[*q.filters, f"{group}={pick}"]),
    ]  # fmt: skip
    return _answer(data, q, headline, detail, chart, follow)


def _parts(data: Data, frame: pd.DataFrame, key: str) -> tuple[list[str], pd.Series]:
    """A period split into its months (of a year or quarter) or days (of a month)."""
    part = _in_period(data, frame, key)
    dates = part[data.time]
    if data.grain == "yearly":
        return MONTHS, data.measure.aggregate_by(part, dates.dt.month).reindex(range(1, 13))
    if data.grain == "quarterly":
        position = (dates.dt.month - 1) % 3 + 1
        labels = ["1st month", "2nd month", "3rd month"]
        return labels, data.measure.aggregate_by(part, position).reindex(range(1, 4))
    labels = [f"Day {d}" for d in range(1, 32)]
    return labels, data.measure.aggregate_by(part, dates.dt.day).reindex(range(1, 32))


def _compare(data: Data, q: Question) -> Answer:
    before, after = _check_periods(data, q)
    q = q.model_copy(update={"before": before, "after": after})
    m = data.measure
    span_b, span_a = _label(data, before), _label(data, after)
    vb = m.total(_in_period(data, data.df, before))
    va = m.total(_in_period(data, data.df, after))
    if pd.isna(va) or pd.isna(vb):
        raise AppError("INVALID_QUESTION", "There is no data for one of those periods.")
    change = (va - vb) / abs(vb) if vb else None
    focus = _focus(q)
    if change is None or abs(change) < SAME:
        moved = f"about the same as {m.fmt(vb)}"
    else:
        moved = f"{'up' if change > 0 else 'down'} {format_percent(change)} from {m.fmt(vb)}"
    headline = f"{m.what}{focus} was {m.fmt(va)} in {span_a}, {moved} in {span_b}."

    labels, after_parts = _parts(data, data.df, after)
    _, before_parts = _parts(data, data.df, before)
    both = pd.concat([before_parts, after_parts], axis=1).dropna()
    detail = None
    if len(both) >= 2:
        higher = int((both.iloc[:, 1] > both.iloc[:, 0]).sum())
        part = {"yearly": "months", "quarterly": "months", "monthly": "days"}[data.grain or ""]
        detail = f"{span_a} was higher in {higher} of {len(both)} {part}."
    chart = ChartSpec(
        id="answer",
        kind="line",
        title=f"{m.what}{focus}: {span_a} against {span_b}",
        reading="One line per period, side by side. Where the lines part, the periods differ.",
        value_label=m.what,
        value_format=value_format(Inputs(data.df, m, None, [])),
        categories=labels,
        series=[
            ChartSeries(name=span_b, values=[clean_number(v) for v in before_parts]),
            ChartSeries(name=span_a, values=[clean_number(v) for v in after_parts]),
        ],
    )
    follow = []
    if data.best_group:
        follow.append(
            Question(kind="growth", measure=m.id, how=m.how, group=data.best_group,
                     before=before, after=after, filters=q.filters)
        )  # fmt: skip
    follow.append(Question(kind="peak", measure=m.id, how=m.how, filters=q.filters))
    return _answer(data, q, headline, detail, chart, follow)


def _peak(data: Data, q: Question) -> Answer:
    if data.time is None:
        raise AppError("INVALID_QUESTION", "This data has no dates.")
    inputs = build_inputs(data.df, data.profile, data.context, data.measure)
    if inputs.time is None:
        raise AppError("INVALID_QUESTION", "There are not enough dates to answer that.")
    values = series_by_period(inputs).dropna()
    if values.empty:
        raise AppError("INVALID_QUESTION", "There is no data for that choice.")
    pick = values.idxmax() if q.order == "most" else values.idxmin()
    m = data.measure
    word = "highest" if q.order == "most" else "lowest"
    focus = _focus(q)
    noun = GRAIN_NOUNS[inputs.time.grain]
    headline = (
        f"{m.what}{focus} was {word} in {inputs.time.label(pick)}: {m.fmt(float(values[pick]))}."
    )
    detail = f"A typical {noun} was {m.fmt(float(values.median()))}."
    chart = trend_chart(inputs)
    if chart:
        chart = chart.model_copy(update={"id": "answer"})
    follow = []
    if data.best_group:
        follow.append(
            Question(kind="top", measure=m.id, how=m.how, group=data.best_group,
                     filters=q.filters)
        )  # fmt: skip
    if len(data.periods) >= 2:
        follow.append(Question(kind="compare", measure=m.id, how=m.how, filters=q.filters))
    return _answer(data, q, headline, detail, chart, follow)


def _answer(data, q, headline, detail, chart, follow: list[Question]) -> Answer:
    q = q.model_copy(update={"measure": data.measure.id, "how": data.measure.how})
    return Answer(
        question=q,
        text=question_text(data, q),
        headline=headline,
        detail=detail,
        chart=chart,
        follow_ups=[_suggest(data, f) for f in follow],
    )


def _suggest(data: Data, q: Question) -> Suggestion:
    filled = q
    if q.kind in ("growth", "compare") and not (q.before and q.after) and len(data.periods) > 1:
        filled = q.model_copy(
            update={"before": str(data.periods[-2]), "after": str(data.periods[-1])}
        )
    return Suggestion(label=question_text(data, filled), question=filled)


# --- entry points --------------------------------------------------------------------------

ANSWERS = {"top": _top, "growth": _growth, "compare": _compare, "peak": _peak}


def answer(session_id: str, question: Question) -> Answer:
    data = _load(session_id, question)
    if data.df.empty:
        raise AppError("INVALID_QUESTION", "No rows match that choice.")
    return ANSWERS[question.kind](data, question)


def options(session_id: str) -> QuestionOptions:
    """Ready-made questions that suit this data, and the periods to pick from."""
    data = _load(session_id)
    m = data.measure
    suggestions: list[Question] = []
    best = data.best_group
    two_periods = len(data.periods) >= 2
    if best:
        suggestions.append(Question(kind="top", group=best))
    if best and two_periods:
        suggestions.append(Question(kind="growth", group=best))
    if two_periods:
        suggestions.append(Question(kind="compare"))
    if data.time:
        suggestions.append(Question(kind="peak"))
    others = [g for g in data.groups if g != best]
    if others:
        suggestions.append(Question(kind="top", group=others[0]))
    if data.time:
        suggestions.append(Question(kind="peak", order="least"))
    filled = [
        _suggest(data, s.model_copy(update={"measure": m.id, "how": m.how})) for s in suggestions
    ]
    grain = data.grain
    return QuestionOptions(
        suggestions=filled,
        periods=[PeriodOption(key=str(p), label=period_label(p, grain)) for p in data.periods]
        if grain
        else [],
        period_noun=GRAIN_NOUNS[grain] if grain else None,
    )
