"""Plain-sentence insights, written from numbers pandas computed. No AI: every figure is exact.

Each fact has a priority; the five most useful become the cards at the top of the overview.
"""

from dataclasses import dataclass

import pandas as pd

from app.models.analysis import InsightCard, Question
from app.services.analysis_inputs import FREQ, Grouping, Inputs, full_periods, group_totals
from app.services.wording import (
    GRAIN_NOUNS,
    format_percent,
    period_label,
    plural_label,
    singular_label,
)

MAX_CARDS = 5
UNUSUAL_LOW = 0.6  # a period below 60% of a typical one is worth pointing out
UNUSUAL_HIGH = 1.6
MIN_PERIODS_FOR_UNUSUAL = 6
MEANINGFUL_CHANGE = 0.01  # under 1%: "about the same"
MOVER_CHANGE = 0.05  # a group must move at least 5% to be called out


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
    return [
        Fact(
            65,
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


def _local_typical(values: pd.Series) -> pd.Series:
    """For each period, the median of the three periods on either side of it.

    Comparing with the neighbours, not the whole history, means steady growth (population,
    a young business) is not mistaken for an unusual year. The ends lack neighbours: NaN.
    """
    typical = []
    for i in range(len(values)):
        if i < 2 or i > len(values) - 3:
            typical.append(float("nan"))
            continue
        around = pd.concat([values.iloc[max(0, i - 3) : i], values.iloc[i + 1 : i + 4]])
        typical.append(float(around.median()))
    return pd.Series(typical, index=values.index)


def _reference(values: pd.Series, period: pd.Period) -> pd.Period:
    """What to explain an unusual period against: the same time a year earlier, if there is
    data for it (May 2020 against May 2019), else the period before."""
    steps = {"M": 12, "Q": 4, "W": 52, "D": 364}.get(period.freqstr[0], 1)
    year_before = period - steps
    if year_before in values.index:
        return year_before
    earlier = [p for p in values.index if p < period]
    return earlier[-1] if earlier else period


def unusual_periods(inputs: Inputs) -> list[Fact]:
    grain = _comparison_grain(inputs)
    values = _by_period(inputs, grain).dropna()
    if len(values) < MIN_PERIODS_FOR_UNUSUAL or (values <= 0).all():
        return []
    local = _local_typical(values)
    # Ignore stretches far smaller than usual (Walmart's first stores: 1 against 2 is not news).
    local = local.where(local >= 0.2 * float(values.median()))
    ratio = (values / local.where(local > 0)).dropna()
    if ratio.empty:
        return []
    m = inputs.measure
    noun = GRAIN_NOUNS[grain]
    facts: list[Fact] = []

    low_period = ratio.idxmin()
    low, typical = float(values[low_period]), float(local[low_period])
    if ratio[low_period] < UNUSUAL_LOW:
        facts.append(
            Fact(
                90,
                InsightCard(
                    id="unusual-low",
                    headline=f"{period_label(low_period, grain)} was unusually low",
                    detail=(
                        f"{m.fmt(low)}, {format_percent(1 - low / typical)} below "
                        f"a typical {noun} around then ({m.fmt(typical)})."
                    ),
                    direction="down",
                    chart_id="trend",
                    why=_why(inputs, _reference(values, low_period), low_period, grain),
                ),
            )
        )
    high_period = ratio.idxmax()
    high, typical = float(values[high_period]), float(local[high_period])
    if ratio[high_period] > UNUSUAL_HIGH:
        facts.append(
            Fact(
                60,
                InsightCard(
                    id="unusual-high",
                    headline=f"{period_label(high_period, grain)} was unusually high",
                    detail=(
                        f"{m.fmt(high)}, {format_percent(high / typical - 1)} above "
                        f"a typical {noun} around then ({m.fmt(typical)})."
                    ),
                    direction="up",
                    chart_id="trend",
                    why=_why(inputs, _reference(values, high_period), high_period, grain),
                ),
            )
        )
    return facts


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
        facts += unusual_periods(inputs)
    for grouping, chart_id in zip(inputs.groupings[:2], ["breakdown", "breakdown-2"], strict=False):
        facts += leader(inputs, grouping, chart_id)
        facts += movers(inputs, grouping, chart_id)
        if chart_id == "breakdown":
            facts += concentration(inputs, grouping, chart_id)
    # Second-grouping facts are a little less important than the first grouping's.
    for fact in facts:
        if fact.card.chart_id == "breakdown-2":
            fact.priority -= 12
    facts.sort(key=lambda f: f.priority, reverse=True)
    return [f.card for f in facts[:MAX_CARDS]]
