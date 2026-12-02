"""Pick and compute the overview charts. Rules decide which charts; pandas computes them.

At most four charts, so the page stays calm:
1. the main number over time,
2. the main number by its most telling grouping (products, regions...),
3. the same over time for the top groups,
4. a second grouping, or how the values are spread when there is nothing to group by.
"""

import numpy as np
import pandas as pd

from app.models.analysis import ChartAxis, ChartSeries, ChartSpec, ValueFormat
from app.services.analysis_inputs import (
    FREQ,
    GRAIN_ORDER,
    Grouping,
    Inputs,
    clean_number,
    full_periods,
    group_labels,
    group_totals,
    series_by_period,
)
from app.services.wording import (
    GRAIN_NOUNS,
    format_percent,
    period_label,
    plural_label,
    singular_label,
)

MAX_CHARTS = 4
TOP_BARS = 8
TOP_LINES = 3
MAX_LINE_POINTS = 60


def value_format(inputs: Inputs) -> ValueFormat:
    m = inputs.measure
    return ValueFormat(currency=m.currency, indian=m.indian, average=m.average, percent=m.percent)


def trend_chart(inputs: Inputs) -> ChartSpec | None:
    time = inputs.time
    if time is None:
        return None
    values = series_by_period(inputs)
    if values.notna().sum() < 2:
        return None

    m = inputs.measure
    peak = values.idxmax()
    caption = f"Highest in {time.label(peak)}, at {m.fmt(values[peak])}."
    return ChartSpec(
        id="trend",
        kind="line",
        title=f"{inputs.measure.what} by {time.noun}",
        caption=caption,
        note=time.note,
        reading=(
            f"Each point is one {time.noun}. The higher the line, the higher the {m.what_lower}."
        ),
        value_label=inputs.measure.what,
        value_format=value_format(inputs),
        categories=[time.label(p) for p in time.periods],
        series=[ChartSeries(name=inputs.measure.what, values=[clean_number(v) for v in values])],
        axis=time_axis(time.periods, time.grain),
    )


def time_axis(periods: pd.PeriodIndex, grain: str) -> ChartAxis:
    return ChartAxis(
        kind="time",
        keys=[str(p) for p in periods],
        grain=grain,
        starts=[p.start_time.date().isoformat() for p in periods],
        ends=[p.end_time.date().isoformat() for p in periods],
    )


def _ranked_groups(inputs: Inputs, grouping: Grouping) -> pd.Series:
    return group_totals(inputs.df, grouping.column, inputs.measure).sort_values(ascending=False)


def breakdown_chart(inputs: Inputs, grouping: Grouping, chart_id: str) -> ChartSpec:
    m = inputs.measure
    ranked = _ranked_groups(inputs, grouping)
    shown = ranked.head(TOP_BARS)
    rest_names = ranked.index[TOP_BARS:]
    names = [str(n) for n in shown.index]
    values = [clean_number(v) for v in shown]

    if len(rest_names):
        rest = inputs.df[group_labels(inputs.df[grouping.column]).isin(rest_names)]
        names.append(f"{len(rest_names)} others")
        values.append(clean_number(m.total(rest)))

    leader, leader_value = str(shown.index[0]), float(shown.iloc[0])
    if m.shares_make_sense and (ranked >= 0).all() and ranked.sum() > 0:
        share = leader_value / float(ranked.sum())
        caption = f"{leader} leads with {format_percent(share)} of {m.what_lower}."
    else:
        caption = f"{leader} is highest, at {m.fmt(leader_value)}."

    series = ChartSeries(name=inputs.measure.what, values=values)
    return ChartSpec(
        id=chart_id,
        kind="bar",
        horizontal=True,
        title=f"{inputs.measure.what} by {grouping.label.lower()}",
        caption=caption,
        reading=f"One bar per {singular_label(grouping.column)}. A longer bar means more.",
        value_label=inputs.measure.what,
        value_format=value_format(inputs),
        categories=names,
        series=[series],
        axis=ChartAxis(
            kind="group",
            keys=[*(str(n) for n in shown.index), *([None] if len(rest_names) else [])],
            column=grouping.column,
        ),
    )


def group_trend_chart(inputs: Inputs, grouping: Grouping) -> ChartSpec | None:
    """The top groups over time, one line each, on a coarser grain so lines stay readable."""
    time = inputs.time
    if time is None or grouping.groups < 2:
        return None

    grain = time.grain
    periods = time.periods
    dates = inputs.df[time.column].dropna()
    while len(periods) > MAX_LINE_POINTS and grain != "yearly":
        grain = GRAIN_ORDER[GRAIN_ORDER.index(grain) + 1]
        periods, _ = full_periods(dates, grain, time.regular, time.whole_years)
    if len(periods) < 2:
        return None

    df = inputs.df
    m = inputs.measure
    top = list(_ranked_groups(inputs, grouping).index[:TOP_LINES])
    label = group_labels(df[grouping.column])
    key = df[time.column].dt.to_period(_freq(grain))

    series = []
    for name in top:
        part = df[label == name]
        values = m.aggregate_by(part, key[label == name]).reindex(periods)
        series.append(ChartSeries(name=str(name), values=[clean_number(v) for v in values]))
    if grouping.groups > len(top) and m.additive:
        rest = df[~label.isin(top)]
        values = m.aggregate_by(rest, key[~label.isin(top)]).reindex(periods)
        series.append(
            ChartSeries(
                name=f"{grouping.groups - len(top)} others",
                values=[clean_number(v) for v in values],
                other=True,
            )
        )

    return ChartSpec(
        id="group-trend",
        kind="line",
        title=f"{inputs.measure.what} by {grouping.label.lower()}, over time",
        caption=(
            f"Each {singular_label(grouping.column)} over time."
            if grouping.groups <= TOP_LINES
            else f"The top {len(top)} {plural_label(grouping.column)}, with the rest combined."
            if len(series) > len(top)
            else f"The top {len(top)} {plural_label(grouping.column)}."
        ),
        reading=(
            f"One line per {singular_label(grouping.column)}, one point per {GRAIN_NOUNS[grain]}. "
            "Lines that climb are growing."
        ),
        value_label=inputs.measure.what,
        value_format=value_format(inputs),
        categories=[period_label(p, grain) for p in periods],
        series=series,
        axis=time_axis(periods, grain),
        series_column=grouping.column,
    )


def _freq(grain: str) -> str:
    return FREQ[grain]


def spread_chart(inputs: Inputs) -> ChartSpec | None:
    """How the values are spread: how many rows fall in each range."""
    m = inputs.measure
    # Only for measures read straight from a column of numbers.
    if m.how not in ("sum", "mean", "median", "max", "min", "latest"):
        return None
    values = inputs.df[m.column].dropna().astype(float)
    if values.nunique() < 5:
        return None
    edges = np.histogram_bin_edges(values, bins=min(10, max(4, int(np.sqrt(len(values))))))
    counts, edges = np.histogram(values, bins=edges)
    labels = [f"{m.fmt(lo)} to {m.fmt(hi)}" for lo, hi in zip(edges[:-1], edges[1:], strict=True)]
    busiest = int(np.argmax(counts))
    # When almost everything sits in one bar (a few huge values), the chart shows nothing.
    if counts[busiest] > 0.6 * counts.sum():
        return None
    return ChartSpec(
        id="spread",
        kind="bar",
        title=f"How {m.noun} values are spread",
        caption=f"Most rows are between {labels[busiest]}.",
        reading="Each bar counts the rows whose value falls in that range.",
        value_label="Number of rows",
        value_format=ValueFormat(currency=None, indian=m.indian),
        categories=labels,
        series=[ChartSeries(name="Number of rows", values=[float(c) for c in counts])],
    )


def build_charts(inputs: Inputs) -> list[ChartSpec]:
    charts: list[ChartSpec] = []
    trend = trend_chart(inputs)
    if trend:
        charts.append(trend)
    groupings = inputs.groupings
    if groupings:
        charts.append(breakdown_chart(inputs, groupings[0], "breakdown"))
        group_trend = group_trend_chart(inputs, groupings[0])
        if group_trend:
            charts.append(group_trend)
    if len(groupings) > 1:
        charts.append(breakdown_chart(inputs, groupings[1], "breakdown-2"))
    if len(charts) < 2:
        spread = spread_chart(inputs)
        if spread:
            charts.append(spread)
    return charts[:MAX_CHARTS]
