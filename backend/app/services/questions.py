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

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.analysis import ChartMark, ChartSeries, ChartSpec
from app.models.questions import (
    Answer,
    NewsWindow,
    PeriodOption,
    Question,
    QuestionOptions,
    Suggestion,
)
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
from app.services.drivers import EXPLAINABLE, MIX, by_group, price_volume
from app.services.measures import Measure, build_measure, find_ratio, numeric_metrics
from app.services.profile_service import get_profile, load_typed_data
from app.services.wording import (
    GRAIN_NOUNS,
    format_percent,
    humanize_column,
    lower_label,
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
        verb = "grew the most" if q.order == "most" else "grew the least or fell the most"
        what = "" if m.how in ("sum", "count") else f" in {m.what_lower}"
        span = f"from {_label(data, q.before)} to {_label(data, q.after)}"
        return f"Which {one} {verb}{what} {span}{focus}?"
    if q.kind == "why":
        span = f"from {_label(data, q.before)} to {_label(data, q.after)}"
        return f"Why did {m.what_lower} change {span}{focus}?"
    if q.kind == "compare":
        return f"How did {_label(data, q.after)} compare with {_label(data, q.before)}{focus}?"
    if q.kind == "day":
        try:
            when = _span_label(*_range(q.period or ""))
        except ValueError:
            when = q.period or "that day"
        return f"Why was {m.what_lower} {'low' if q.order == 'least' else 'high'} on {when}{focus}?"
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
    if m.how in EXPLAINABLE and data.groups:
        follow.append(
            Question(kind="why", measure=m.id, how=m.how, before=before, after=after,
                     filters=q.filters)
        )  # fmt: skip
    if data.best_group:
        follow.append(
            Question(kind="growth", measure=m.id, how=m.how, group=data.best_group,
                     before=before, after=after, filters=q.filters)
        )  # fmt: skip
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


def _answer(
    data, q, headline, detail, chart, follow: list[Question], points: list[str] | None = None
) -> Answer:
    q = q.model_copy(update={"measure": data.measure.id, "how": data.measure.how})
    # Follow-ups about the same periods keep their grain (months stay months).
    follow = [
        f.model_copy(update={"grain": q.grain}) if f.before and q.grain and not f.grain else f
        for f in follow
    ]
    return Answer(
        question=q,
        text=question_text(data, q),
        headline=headline,
        detail=detail,
        points=points or [],
        chart=chart,
        follow_ups=[_suggest(data, f) for f in follow],
    )


def _suggest(data: Data, q: Question) -> Suggestion:
    filled = q
    if (
        q.kind in ("growth", "compare", "why")
        and not (q.before and q.after)
        and len(data.periods) > 1
    ):
        filled = q.model_copy(
            update={"before": str(data.periods[-2]), "after": str(data.periods[-1])}
        )
    return Suggestion(label=question_text(data, filled), question=filled)


TOP_STEPS = 6  # waterfall bars before the rest are combined
TINY = 0.005  # steps under 0.5% of the change are too small to show


def _signed(m: Measure, value: float) -> str:
    return f"{'+' if value >= 0 else '−'}{m.fmt(abs(value))}"


def _why(data: Data, q: Question) -> Answer:
    m = data.measure
    if m.how not in EXPLAINABLE:
        raise AppError(
            "INVALID_QUESTION",
            "“Why” works for totals, counts and averages. Switch the measure to one of those.",
        )
    before, after = _check_periods(data, q)
    q = q.model_copy(update={"before": before, "after": after, "grain": q.grain})
    fb, fa = _in_period(data, data.df, before), _in_period(data, data.df, after)
    vb, va = m.total(fb), m.total(fa)
    if pd.isna(vb) or pd.isna(va):
        raise AppError("INVALID_QUESTION", "There is no data for one of those periods.")
    change = va - vb
    span_b, span_a = _label(data, before), _label(data, after)
    focus = _focus(q)
    pct = f" ({format_percent(change / abs(vb))})" if vb else ""
    if abs(change) < 1e-9 or (vb and abs(change / vb) < SAME):
        headline = f"{m.what}{focus} hardly changed from {span_b} to {span_a}: {m.fmt(va)}."
        return _answer(data, q, headline, None, None, [])

    rose = change > 0
    # Columns already narrowed to one value explain nothing.
    fixed = {f.partition("=")[0] for f in q.filters}
    columns = [q.group] if q.group else [g for g in data.groups if g not in fixed]
    if q.group and q.group not in data.groups:
        raise AppError("INVALID_QUESTION", "Pick a column to explain by, like region or product.")
    # A column where one value covers nearly every row (Active / Exited) explains nothing.
    if not q.group:
        varied = [c for c in columns if fa[c].value_counts(normalize=True).max() <= 0.85]
        columns = varied or columns
    breakdowns = [by_group(m, fb, fa, c) for c in columns]
    breakdowns = [b for b in breakdowns if len(b.effects) >= 2]
    if not breakdowns:
        raise AppError("INVALID_QUESTION", "There is nothing to break this change down by.")
    best = max(breakdowns, key=lambda b: b.score(change))
    # The grouping the overview already leads with is easier to follow: keep it unless
    # another explains the change clearly better.
    usual = next((b for b in breakdowns if b.column == data.best_group), None)
    if usual is not None and best.score(change) - usual.score(change) < 0.15:
        best = usual
    effects = best.effects
    # Anything the groups do not account for (rows with no date match, say) is shown too.
    rest = change - float(effects.sum())
    if abs(rest) > abs(change) * 1e-6:
        effects = pd.concat([effects, pd.Series({"Not explained by groups": rest})])

    group_noun = singular_label(best.column)
    averaging = m.how in ("mean", "ratio")
    verb = "rose" if rose else "fell"
    if averaging:
        headline = (
            f"{m.what}{focus} {verb} from {m.fmt(vb)} in {span_b} to {m.fmt(va)} in {span_a}."
        )
    else:
        headline = f"{m.what}{focus} {verb} by {m.fmt(abs(change))}{pct} from {span_b} to {span_a}."

    named = effects.drop(MIX, errors="ignore")
    lead = named[named * change > 0]
    points: list[str] = []
    detail = None
    if averaging:
        mix = float(effects.get(MIX, 0.0))
        within = float(named.sum())
        if abs(mix) > abs(within):
            # The group whose bigger (or smaller) share moved the average the most.
            pull = (best.weights_after - best.weights_before) * (best.before - vb)
            grew_name = str((pull if mix > 0 else -pull).idxmax())
            detail = (
                f"Mostly because the mix changed: {grew_name} went from "
                f"{format_percent(float(best.weights_before[grew_name]))} to "
                f"{format_percent(float(best.weights_after[grew_name]))} of all records, "
                f"and its {m.what_lower} is {'higher' if best.before[grew_name] > vb else 'lower'} "
                "than average."
            )
        elif not lead.empty:
            name = str(lead.abs().idxmax())
            detail = (
                f"Mostly because values changed within each {group_noun}: {name} went from "
                f"{m.fmt(float(best.before[name]))} to {m.fmt(float(best.after[name]))}."
            )
        points.append(f"Changes within each {group_noun}: {_signed(m, within)}")
        if abs(mix) >= TINY * abs(change):
            points.append(
                f"Change in mix (more or fewer rows in each {group_noun}): {_signed(m, mix)}"
            )
    elif not lead.empty:
        name = str(lead.abs().idxmax())
        share = float(lead[name] / change)
        verb = "added" if rose else "took away"
        if name == "Not given":
            detail = (
                f"Most of the {'rise' if rose else 'fall'} is in rows with no "
                f"{group_noun} filled in: {m.fmt(abs(float(lead[name])))}."
            )
        elif share > 1:
            detail = (
                f"{name} {verb} {m.fmt(abs(float(lead[name])))}, more than the whole "
                f"{'rise' if rose else 'fall'}: other {plural_label(best.column)} went the "
                "other way."
            )
        else:
            detail = (
                f"{name} {verb} the most: {m.fmt(abs(float(lead[name])))}, "
                f"{format_percent(share)} of the {'rise' if rose else 'fall'}."
            )

    if not averaging:
        for name in named.abs().sort_values(ascending=False).head(3).index:
            effect = float(named[name])
            if name in best.before.index:
                points.append(
                    f"{name}: {_signed(m, effect)} ({m.fmt(float(best.before[name]))} → "
                    f"{m.fmt(float(best.after[name]))})"
                )
            else:
                points.append(f"{name}: {_signed(m, effect)}")
        # Revenue with a units column: was it selling more, or charging more?
        if m.how == "sum" and m.column:
            metrics = numeric_metrics(data.df, data.profile)
            pairs = [
                r for r in find_ratio(data.df, metrics) if r[0] == m.column and r[3] == "money"
            ]
            split = price_volume(m, fb, fa, pairs[0][1]) if pairs else None
            if split:
                units = lower_label(split.units_column)
                unit_change = split.units_after / split.units_before - 1
                price_change = split.price_after / split.price_before - 1
                points.append(
                    f"{'More' if unit_change >= 0 else 'Fewer'} {units} "
                    f"({'+' if unit_change >= 0 else '−'}{format_percent(unit_change)}): "
                    f"{_signed(m, split.volume)}"
                )
                points.append(
                    f"{'Higher' if price_change >= 0 else 'Lower'} {m.noun} per unit "
                    f"({'+' if price_change >= 0 else '−'}{format_percent(price_change)}): "
                    f"{_signed(m, split.price)}"
                )

    # Waterfall: start, the biggest steps, the rest combined, end. Steps too small to see
    # are folded into the rest.
    ordered = effects.reindex(effects.abs().sort_values(ascending=False).index)
    big = ordered[ordered.abs() >= TINY * abs(change)]
    shown = big.head(TOP_STEPS)
    steps = [(str(n), float(v)) for n, v in shown.items()]
    leftover = ordered.drop(shown.index)
    if len(leftover) and abs(float(leftover.sum())) >= TINY * abs(change):
        steps.append((f"{len(leftover)} others", float(leftover.sum())))
    steps.sort(key=lambda item: item[1], reverse=True)
    chart = ChartSpec(
        id="answer",
        kind="waterfall",
        title=f"What changed {m.what_lower}{focus}, by {humanize_column(best.column).lower()}",
        caption=f"From {m.fmt(vb)} in {span_b} to {m.fmt(va)} in {span_a}.",
        reading=(
            "The first and last bars are the two totals. Each bar between shows how much one "
            f"{group_noun} added (up) or took away (down). The scale does not start at zero, "
            "so small changes stay visible."
        ),
        value_label=m.what,
        value_format=value_format(Inputs(data.df, m, None, [])),
        categories=[span_b, *[str(n) for n, _ in steps], span_a],
        series=[
            ChartSeries(
                name=m.what,
                values=[clean_number(vb), *[clean_number(v) for _, v in steps], clean_number(va)],
            )
        ],
    )

    follow: list[Question] = []
    if not lead.empty and not averaging:
        name = str(lead.abs().idxmax())
        if len([c for c in columns if c != best.column]) >= 1:
            follow.append(
                Question(kind="why", measure=m.id, how=m.how, before=before, after=after,
                         filters=[*q.filters, f"{best.column}={name}"])
            )  # fmt: skip
    follow.append(
        Question(kind="growth", measure=m.id, how=m.how, group=best.column, before=before,
                 after=after, filters=q.filters)
    )  # fmt: skip
    q = q.model_copy(update={"group": q.group})
    return _answer(data, q, headline, detail, chart, follow, points)


# --- one day against the days before it ----------------------------------------------------

DAY_BASELINE_DAYS = 14
DAY_POINTS = 4
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ONE_DAY = pd.Timedelta(days=1)


def _range(text: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    """ "2019-01-13" or "2019-01-01..2019-01-12" -> first and last day."""
    first, _, last = text.partition("..")
    start = pd.Timestamp(first.strip()).normalize()
    end = pd.Timestamp((last or first).strip()).normalize()
    return (start, end) if start <= end else (end, start)


def _day_text(day: pd.Timestamp) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


def _span_label(start: pd.Timestamp, end: pd.Timestamp) -> str:
    if start == end:
        return _day_text(start)
    if start.year == end.year and start.month == end.month:
        return f"{start.day}–{_day_text(end)}"
    return f"{_day_text(start)} – {_day_text(end)}"


def _rows_between(data: Data, frame: pd.DataFrame, start, end) -> pd.DataFrame:
    dates = frame[data.time]
    return frame[(dates >= start) & (dates < end + ONE_DAY)]


def _per_day(data: Data, frame: pd.DataFrame) -> float:
    """Totals and counts: the average day. Averages and rates: over all the rows."""
    m = data.measure
    if frame.empty:
        return float("nan")
    if m.additive:
        days = frame[data.time].dt.normalize().nunique()
        return m.total(frame) / max(days, 1)
    return m.total(frame)


def _day(data: Data, q: Question) -> Answer:
    if data.time is None:
        raise AppError("INVALID_QUESTION", "This data has no dates.")
    try:
        start, end = _range(q.period or "")
        b_start, b_end = _range(q.before) if q.before else (None, None)
    except ValueError as exc:
        raise AppError("INVALID_QUESTION", "Pick a day, like 2019-01-13.") from exc
    if b_start is None:
        b_end = start - ONE_DAY
        b_start = b_end - pd.Timedelta(days=DAY_BASELINE_DAYS - 1)
    m = data.measure
    rows = _rows_between(data, data.df, start, end)
    when = _span_label(start, end)
    if rows.empty:
        raise AppError("INVALID_QUESTION", f"There are no rows on {when}.")
    base = _rows_between(data, data.df, b_start, b_end)
    usual_label = _span_label(b_start, b_end)
    if base.empty:
        raise AppError("INVALID_QUESTION", f"There are no rows in {usual_label} to compare with.")

    value, usual = _per_day(data, rows), _per_day(data, base)
    a_day = " a day" if m.additive else ""
    several = start != end
    if pd.isna(usual) or not usual:
        change = 0.0
    else:
        change = (value - usual) / abs(usual)
    low = change < 0
    if abs(change) < SAME:
        verdict = "about the same as usual"
    else:
        verdict = f"{format_percent(abs(change))} {'below' if low else 'above'} usual"
    shown = f"{m.fmt(value)}{a_day if several else ''}"
    headline = f"{m.what} on {when} was {shown}, {verdict}."
    detail = f"Usual here means {m.fmt(usual)}{a_day}, from {usual_label}."

    points: list[str] = []
    focus = None
    group = q.group if q.group in data.groups else data.best_group
    if group and abs(change) >= SAME:
        keys_now = rows[group].astype("string")
        keys_base = base[group].astype("string")
        days_now = rows[data.time].dt.normalize().nunique() or 1
        days_base = base[data.time].dt.normalize().nunique() or 1
        now = m.aggregate_by(rows, keys_now)
        then = m.aggregate_by(base, keys_base)
        if m.additive:  # each group's share of an average day, so the gaps add up
            now, then = now / days_now, then / days_base
        names = then.index.union(now.index)
        missing = 0.0 if m.additive else float("nan")
        gaps = now.reindex(names).fillna(missing) - then.reindex(names).fillna(missing)
        gaps = gaps.dropna().sort_values(ascending=low)
        for name, gap in gaps.head(DAY_POINTS).items():
            if (gap < 0) != low or not gap:
                continue
            had = now.get(name, 0.0) if m.additive else now.get(name, float("nan"))
            points.append(
                f"{name}: {m.fmt(float(had))} against {m.fmt(float(then.get(name, 0.0)))} "
                f"usually ({_signed(m, float(gap))})"
            )
        if len(gaps):
            focus = str(gaps.index[0])
            if points:
                points.insert(0, f"By {lower_label(group)}, the biggest gaps:")

    if not several:
        weekday = start.day_of_week
        same = base[base[data.time].dt.day_of_week == weekday]
        if not same.empty:
            usual_same = _per_day(data, same)
            points.append(
                f"Other {WEEKDAYS[weekday]}s in {usual_label}: {m.fmt(usual_same)}{a_day}. "
                f"{_day_text(start)} was a {WEEKDAYS[weekday]}."
            )
        from app.services.anomalies import _holiday_calendar  # avoids a circular import

        inputs = build_inputs(data.df, data.profile, data.context, m)
        calendar = _holiday_calendar(inputs, data.context.get("region"))
        if calendar is not None and start.date() in calendar:
            points.append(f"It was a public holiday: {calendar.get(start.date())}.")

    # Every day from the comparison stretch to the day asked about, the day circled.
    span = _rows_between(data, data.df, b_start, end)
    daily = m.aggregate_by(span, span[data.time].dt.normalize()).sort_index()
    labels = [_day_text(d) for d in daily.index]
    marks = [
        ChartMark(category=_day_text(d), label=when, direction="down" if low else "up")
        for d in daily.index
        if start <= d <= end
    ]
    chart = ChartSpec(
        id="answer",
        kind="line",
        title=f"{m.what} by day",
        caption=f"{when} against {usual_label}.",
        reading="Each point is one day. The circled point is the day asked about.",
        value_label=m.what,
        value_format=value_format(Inputs(data.df, m, None, [])),
        categories=labels,
        series=[ChartSeries(name=m.what, values=[clean_number(v) for v in daily.values])],
        marks=marks,
    )
    q = q.model_copy(
        update={
            "period": f"{start.date()}" if not several else f"{start.date()}..{end.date()}",
            "before": f"{b_start.date()}..{b_end.date()}",
            "order": "least" if low else "most",
            "group": group,
        }
    )
    follow: list[Question] = []
    if focus and group:
        follow.append(q.model_copy(update={"filters": [*q.filters, f"{group}={focus}"],
                                           "group": None}))  # fmt: skip
    answer = _answer(data, q, headline, detail, chart, follow, points)
    answer.news = _news(start, end, when, focus)
    return answer


def _news(start, end, label: str, focus: str | None = None) -> NewsWindow | None:
    if not get_settings().news_enabled:
        return None
    return NewsWindow(start=f"{start.date()}", end=f"{end.date()}", label=label, focus=focus)


# --- entry points --------------------------------------------------------------------------

ANSWERS = {
    "top": _top,
    "growth": _growth,
    "compare": _compare,
    "peak": _peak,
    "why": _why,
    "day": _day,
}


def answer(session_id: str, question: Question) -> Answer:
    data = _load(session_id, question)
    if data.df.empty:
        raise AppError("INVALID_QUESTION", "No rows match that choice.")
    if question.grain and question.grain != data.grain:
        # Months or quarters asked for by name ("Why was May 2020 low?").
        if question.grain not in FREQ or data.time is None:
            raise AppError("INVALID_QUESTION", "Pick years, quarters or months.")
        freq = FREQ[question.grain]
        observed = data.df[data.time].dropna().dt.to_period(freq).unique()
        data.grain = question.grain
        data.periods = pd.PeriodIndex(sorted(observed), freq=freq)
    result = ANSWERS[question.kind](data, question)
    asked = result.question
    if result.news is None and asked.kind in ("why", "compare") and asked.after and data.grain:
        # News from the later period, the one that changed.
        period = pd.Period(asked.after, freq=FREQ[data.grain])
        result.news = _news(
            period.start_time, period.end_time.normalize(), period_label(period, data.grain)
        )
    return result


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
        if m.how in EXPLAINABLE and data.groups:
            suggestions.append(Question(kind="why"))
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
