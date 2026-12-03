"""Plain-sentence insights, written from numbers pandas computed. No AI: every figure is exact.

Each fact has a priority; the five most useful become the cards at the top of the overview.
"""

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd

from app.models.analysis import Anomaly, InsightCard, Question
from app.services.analysis_inputs import FREQ, Grouping, Inputs, full_periods, group_totals
from app.services.wording import (
    format_percent,
    period_label,
    plural_label,
    singular_label,
)

MAX_CARDS = 5
MEANINGFUL_CHANGE = 0.01  # under 1%: "about the same"
MOVER_CHANGE = 0.05  # a group must move at least 5% to be called out
LAGGARD_GAP = 0.05  # five points behind every other group is worth a card
LATEST_NEWSWORTHY = 0.05  # the latest month against the one before: news only from 5%


@dataclass
class Fact:
    priority: int
    card: InsightCard


def _change(before: float, after: float) -> float | None:
    if before is None or after is None or pd.isna(before) or pd.isna(after) or before == 0:
        return None
    return (after - before) / abs(before)


def _direction(change: float) -> str:
    if abs(change) < MEANINGFUL_CHANGE:
        return "neutral"
    return "up" if change > 0 else "down"


def _moved(change: float) -> str:
    if abs(change) < MEANINGFUL_CHANGE:
        return "about the same"
    return f"{'up' if change > 0 else 'down'} {format_percent(change)}"


def _comparison_grain(inputs: Inputs) -> str:
    """Compare months, not days: a single day up or down says little."""
    time = inputs.time
    assert time is not None
    dates = inputs.df[time.column].dropna()
    span = (dates.max() - dates.min()).days
    if time.grain in ("hourly", "daily", "weekly") and span >= 90:
        return "monthly"
    return time.grain


def _by_period(inputs: Inputs, grain: str, frame: pd.DataFrame | None = None) -> pd.Series:
    time = inputs.time
    assert time is not None
    frame = inputs.df if frame is None else frame
    periods, _ = full_periods(
        inputs.df[time.column].dropna(), grain, time.regular, time.whole_years
    )
    key = frame[time.column].dt.to_period(FREQ[grain])
    return inputs.measure.aggregate_by(frame, key).reindex(periods)


EXPLAINABLE = ("sum", "count", "latest", "mean", "ratio")


def _why(
    inputs: Inputs, before: pd.Period, after: pd.Period, grain: str, extra: str | None = None
) -> Question | None:
    """The "Why?" question for a change between two periods."""
    m = inputs.measure
    if m.how not in EXPLAINABLE or not inputs.groupings:
        return None
    # Inside one group, another column is needed to explain the change.
    if extra and len(inputs.groupings) < 2:
        return None
    filters = [*inputs.filters, extra] if extra else inputs.filters
    return Question(
        kind="why",
        measure=m.id,
        how=m.how,
        before=str(before),
        after=str(after),
        grain=grain,
        filters=filters,
    )


def year_over_year(inputs: Inputs) -> list[Fact]:
    years = _by_period(inputs, "yearly").dropna()
    if len(years) < 2:
        return []
    (prev_year, before), (year, after) = list(years.items())[-2:]
    change = _change(before, after)
    if change is None:
        return []
    m = inputs.measure
    return [
        Fact(
            95,
            InsightCard(
                id="year-over-year",
                headline=f"{inputs.measure.what} {_moved(change)} in {year.year}",
                detail=(
                    f"{m.fmt(after)} in {year.year}, against {m.fmt(before)} in {prev_year.year}."
                ),
                direction=_direction(change),
                chart_id="trend",
                why=_why(inputs, prev_year, year, "yearly"),
            ),
        )
    ]


def latest_change(inputs: Inputs) -> list[Fact]:
    grain = _comparison_grain(inputs)
    # Years are covered by year_over_year; one day against the day before says little.
    if grain in ("yearly", "daily", "hourly"):
        return []
    values = _by_period(inputs, grain).dropna()
    if len(values) < 2:
        return []
    (prev, before), (last, after) = list(values.items())[-2:]
    change = _change(before, after)
    if change is None:
        return []
    m = inputs.measure
    # A small step from one month to the next is rarely the story; a big one can be.
    priority = 65 if abs(change) >= LATEST_NEWSWORTHY else 30
    return [
        Fact(
            priority,
            InsightCard(
                id="latest-change",
                headline=(
                    f"{period_label(last, grain)}: {_moved(change)} on {period_label(prev, grain)}"
                ),
                detail=f"{inputs.measure.what}: {m.fmt(after)}, against {m.fmt(before)}.",
                direction=_direction(change),
                chart_id="trend",
                why=_why(inputs, prev, last, grain),
            ),
        )
    ]


def _group_totals(inputs: Inputs, grouping: Grouping, frame: pd.DataFrame | None = None):
    return group_totals(inputs.df if frame is None else frame, grouping.column, inputs.measure)


def leader(inputs: Inputs, grouping: Grouping, chart_id: str) -> list[Fact]:
    totals = _group_totals(inputs, grouping).sort_values(ascending=False)
    if len(totals) < 2:
        return []
    m = inputs.measure
    top, top_value = str(totals.index[0]), float(totals.iloc[0])
    if m.shares_make_sense and (totals >= 0).all() and totals.sum() > 0:
        share = top_value / float(totals.sum())
        card = InsightCard(
            id=f"leader-{grouping.column}",
            headline=f"{top} makes up {format_percent(share)} of {m.what_lower}",
            detail=(
                f"{m.fmt(top_value)} out of {m.fmt(float(totals.sum()))}, "
                f"the most of any {singular_label(grouping.column)}."
            ),
            chart_id=chart_id,
        )
    else:
        bottom, bottom_value = str(totals.index[-1]), float(totals.iloc[-1])
        # Pune 10.6 lakh against Mumbai 10.3 lakh is not worth a card.
        if bottom_value <= 0 or top_value / bottom_value < 1.15:
            return []
        card = InsightCard(
            id=f"leader-{grouping.column}",
            headline=f"{top} has the highest {m.what_lower}",
            detail=f"{m.fmt(top_value)}, against {m.fmt(bottom_value)} for {bottom} at the bottom.",
            chart_id=chart_id,
        )
    return [Fact(85, card)]


def concentration(inputs: Inputs, grouping: Grouping, chart_id: str) -> list[Fact]:
    m = inputs.measure
    totals = _group_totals(inputs, grouping).sort_values(ascending=False)
    n = len(totals)
    if not m.shares_make_sense or n < 5 or (totals < 0).any() or totals.sum() <= 0:
        return []
    shares = (totals / totals.sum()).cumsum()
    k = int((shares < 0.8).sum()) + 1
    if k > n / 2:
        return []
    names = [str(x) for x in totals.index[:k]]
    listed = names[0] if k == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    return [
        Fact(
            70,
            InsightCard(
                id=f"concentration-{grouping.column}",
                headline=(
                    f"{k} of {n} {plural_label(grouping.column)} make up "
                    f"{format_percent(float(shares.iloc[k - 1]))} of {m.what_lower}"
                ),
                detail=f"{listed}.",
                chart_id=chart_id,
            ),
        )
    ]


def movers(inputs: Inputs, grouping: Grouping, chart_id: str) -> list[Fact]:
    """Which group grew or fell the most between the last two complete years."""
    time = inputs.time
    if time is None:
        return []
    years = _by_period(inputs, "yearly").dropna()
    if len(years) < 2:
        return []
    prev_year, year = list(years.index)[-2:]
    df = inputs.df
    year_of = df[time.column].dt.to_period("Y")
    before = _group_totals(inputs, grouping, df[year_of == prev_year])
    after = _group_totals(inputs, grouping, df[year_of == year])
    both = pd.concat({"before": before, "after": after}, axis=1).dropna()
    # Ignore tiny groups: going from 2 to 5 sales is +150% but means nothing.
    if inputs.measure.shares_make_sense and both["before"].sum() > 0:
        both = both[both["before"] >= 0.05 * both["before"].sum()]
    both = both[both["before"] != 0]
    if len(both) < 2:
        return []
    change = (both["after"] - both["before"]) / both["before"].abs()
    m = inputs.measure
    label = singular_label(grouping.column)
    facts: list[Fact] = []

    worst = change.idxmin()
    others = change.drop(worst)
    gap = float(others.median() - change[worst]) if len(others) else 0.0
    if change[worst] > -MOVER_CHANGE and gap >= LAGGARD_GAP and len(others) >= 2:
        # Not a big fall on its own, but far behind every other group: often the real story.
        # Its biggest falling part (a category within the region, say) says where to look.
        detail = (
            f"{'Down' if change[worst] < 0 else 'Up'} {format_percent(change[worst])} on "
            f"{prev_year.year}, while the other {plural_label(grouping.column)} were "
            f"{'up' if others.median() > 0 else 'down'} {format_percent(others.median())} "
            "on average."
        )
        inside = next((g for g in inputs.groupings if g.column != grouping.column), None)
        if inside is not None:
            mine = df[grouping.column].astype("string") == str(worst)
            part_before = _group_totals(inputs, inside, df[mine & (year_of == prev_year)])
            part_after = _group_totals(inputs, inside, df[mine & (year_of == year)])
            parts = (part_after - part_before).dropna()
            if len(parts) and parts.min() < 0:
                part = parts.idxmin()
                base = part_before.get(part)
                if base:
                    detail += (
                        f" The biggest drop inside it: {part}, down "
                        f"{format_percent(-parts[part] / abs(base))}."
                    )
        facts.append(
            Fact(
                92,
                InsightCard(
                    id=f"lagged-{grouping.column}",
                    headline=f"{worst} fell behind in {year.year}",
                    detail=detail,
                    direction="down",
                    chart_id=chart_id,
                ),
            )
        )
    if change[worst] <= -MOVER_CHANGE:
        facts.append(
            Fact(
                80,
                InsightCard(
                    id=f"fell-{grouping.column}",
                    headline=f"{worst} fell {format_percent(change[worst])} in {year.year}",
                    detail=(
                        f"{m.fmt(both.loc[worst, 'after'])} against "
                        f"{m.fmt(both.loc[worst, 'before'])} in {prev_year.year}, "
                        f"the biggest drop of any {label}."
                    ),
                    direction="down",
                    chart_id=chart_id,
                    why=_why(inputs, prev_year, year, "yearly", f"{grouping.column}={worst}"),
                ),
            )
        )
    best = change.idxmax()
    if change[best] >= MOVER_CHANGE:
        facts.append(
            Fact(
                75,
                InsightCard(
                    id=f"grew-{grouping.column}",
                    headline=f"{best} grew {format_percent(change[best])} in {year.year}",
                    detail=(
                        f"{m.fmt(both.loc[best, 'after'])} against "
                        f"{m.fmt(both.loc[best, 'before'])} in {prev_year.year}, "
                        f"the biggest rise of any {label}."
                    ),
                    direction="up",
                    chart_id=chart_id,
                    why=_why(inputs, prev_year, year, "yearly", f"{grouping.column}={best}"),
                ),
            )
        )
    return facts


def build_insights(inputs: Inputs) -> list[InsightCard]:
    facts: list[Fact] = []
    if inputs.time is not None:
        facts += year_over_year(inputs)
        facts += latest_change(inputs)
        # Unusual periods are not repeated here: the anomaly checks cover them, with causes.
    for grouping, chart_id in zip(inputs.groupings[:2], ["breakdown", "breakdown-2"], strict=False):
        facts += leader(inputs, grouping, chart_id)
        facts += movers(inputs, grouping, chart_id)
        if chart_id == "breakdown":
            facts += concentration(inputs, grouping, chart_id)
    # Further groupings have no chart of their own, but a group falling behind the rest is
    # worth knowing wherever it is (a slump in one region, say).
    for grouping in inputs.groupings[2:4]:
        for fact in movers(inputs, grouping, "breakdown-2"):
            if fact.card.id.startswith("lagged-"):
                fact.card.chart_id = None
                fact.priority -= 12
                facts.append(fact)
    # Second-grouping facts are a little less important than the first grouping's.
    for fact in facts:
        if fact.card.chart_id == "breakdown-2":
            fact.priority -= 12
    facts.sort(key=lambda f: f.priority, reverse=True)
    return [f.card for f in facts[:MAX_CARDS]]


# --- the big events: long unusual stretches, and highs that come back every year -------------

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]  # fmt: skip


def _days(a: Anomaly) -> int:
    return (date.fromisoformat(a.end) - date.fromisoformat(a.start)).days + 1


def event_cards(anomalies: list[Anomaly]) -> list[InsightCard]:
    """The unusual stretches worth a headline: the biggest one (how far off, for how long),
    and highs or lows that return in the same months year after year (a festive season)."""
    real = [a for a in anomalies if a.verdict != "data_problem" and a.expected]
    cards: list[InsightCard] = []
    if real:
        # Far off for a long time beats far off for one day: three months 55% down is the
        # story of the year; one day 60% up is a footnote.
        def size(a: Anomaly) -> float:
            return abs(a.value - a.expected) / abs(a.expected) * math.sqrt(_days(a))

        biggest = max(real, key=size)
        if _days(biggest) >= 7:
            cards.append(
                InsightCard(
                    id=f"event-{biggest.id}",
                    headline=biggest.headline,
                    detail=biggest.detail,
                    direction=biggest.direction,
                    chart_id=biggest.chart_id,
                    why=biggest.why,
                )
            )
    # The same months, high (or low) in two or more different years.
    for direction in ("up", "down"):
        by_month: dict[int, set[int]] = {}
        for a in real:
            if a.direction != direction:
                continue
            start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
            for month in {start.month, end.month}:
                by_month.setdefault(month, set()).add(start.year)
        # A season can straddle two months (Diwali falls in October or November).
        windows = []
        for m in range(1, 13):
            for months in ([m], [m, m % 12 + 1]):
                years = set().union(*(by_month.get(x, set()) for x in months))
                windows.append((len(years), -len(months), months, years))
        count, _, months, years = max(windows, key=lambda w: (w[0], w[1]))
        if count < 2:
            continue
        years = sorted(years)
        when = " and ".join(MONTH_NAMES[m - 1] for m in months)
        verb = "runs" if len(months) == 1 else "run"
        listed = ", ".join(str(y) for y in years[:-1]) + f" and {years[-1]}"
        cards.append(
            InsightCard(
                id=f"season-{direction}",
                headline=f"{when} {verb} {'high' if direction == 'up' else 'low'} year after year",
                detail=f"Unusually {'high' if direction == 'up' else 'low'} in {listed}: a "
                "seasonal pattern worth planning for.",
                direction=direction,
                chart_id="trend",
            )
        )
        break
    return cards


def with_events(insights: list[InsightCard], anomalies: list[Anomaly]) -> list[InsightCard]:
    """The top finding first, then the big events, then the rest, five in all."""
    events = [c for c in event_cards(anomalies) if c.id not in {i.id for i in insights}]
    if not events:
        return insights
    return (insights[:1] + events + insights[1:])[:MAX_CARDS]
