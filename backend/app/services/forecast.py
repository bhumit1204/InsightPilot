"""What's next: the next few months as a likely range, from the data's own trend and seasons.

The method is deliberately simple, so it can be explained in a sentence and checked:
1. Seasons: how much each month (week) usually sits above or below the year's level,
   measured over whole years (only with two years or more).
2. Trend: a straight line through the last two or three years, seasons taken out.
3. Next periods = trend + season; the range is how far the past wobbled around that line.
4. A test: the same method on the data without its last few periods, scored on how close
   it came. That score decides whether to call the forecast good, rough, or not show it.
"""

import numpy as np
import pandas as pd

from app.models.analysis import ChartSeries, ChartSpec
from app.models.forecast import Forecast
from app.services.analysis_inputs import build_inputs, clean_number, series_by_period
from app.services.analysis_service import ViewRequest, focus_request, load_view
from app.services.charts import value_format
from app.services.wording import format_percent, period_label

SETUPS = [("monthly", 12, 6, 12), ("weekly", 52, 8, 20)]  # grain, season, ahead, minimum
SHOWN_HISTORY = 24
FIT_SEASONS = 3  # the trend line uses the last three years at most
Z80 = 1.2816  # 80% of outcomes fall inside the range
GOOD, ROUGH = 0.10, 0.25  # average miss in the test


def _seasons(y: np.ndarray, season: int) -> np.ndarray | None:
    """Each position's usual distance from the year's level (sums to zero)."""
    if len(y) < 2 * season:
        return None
    level = pd.Series(y).rolling(season, center=True, min_periods=season).mean()
    if season % 2 == 0:  # an even window sits between two points: average two windows
        level = level.rolling(2, min_periods=2).mean().shift(-1)
    gaps = pd.Series(y) - level
    positions = np.arange(len(y)) % season
    index = gaps.groupby(positions).mean().reindex(range(season)).fillna(0).to_numpy()
    return index - index.mean()


def _fit(y: np.ndarray, season: int, ahead: int):
    """Next `ahead` values and the wobble around the fitted line."""
    seasons = _seasons(y, season)
    positions = np.arange(len(y) + ahead) % season
    adjusted = y - (seasons[positions[: len(y)]] if seasons is not None else 0)
    recent = min(len(y), season * FIT_SEASONS)
    t = np.arange(len(y) - recent, len(y))
    slope, intercept = np.polyfit(t, adjusted[-recent:], 1)
    wobble = float(np.std(adjusted[-recent:] - (intercept + slope * t), ddof=2))
    future = np.arange(len(y), len(y) + ahead)
    values = intercept + slope * future
    if seasons is not None:
        values = values + seasons[positions[len(y) :]]
    return values, wobble, recent, seasons is not None


def _miss(y: np.ndarray, season: int, ahead: int) -> float | None:
    """The average miss, as a share, when the last `ahead` periods are hidden and forecast."""
    if len(y) - ahead < max(8, season if len(y) >= 2 * season + ahead else 8):
        return None
    guess, *_ = _fit(y[:-ahead], season, ahead)
    actual = y[-ahead:]
    scale = np.abs(actual).mean()
    if not scale:
        return None
    return float(np.abs(guess - actual).mean() / scale)


def forecast(session_id: str, request: ViewRequest) -> Forecast:
    if request == ViewRequest():
        request = focus_request(session_id)
    v = load_view(session_id, request)
    m = v.measure
    if v.df.empty:
        return Forecast(reliability="none", headline="No rows match these choices.")
    if v.time is None:
        return Forecast(reliability="none", headline="There are no dates to look ahead from.")

    chosen = None
    for setup in SETUPS:
        inputs = build_inputs(v.df, v.profile, v.context, m, setup[0])
        if inputs.time is None or inputs.time.grain != setup[0]:
            continue
        values = series_by_period(inputs)
        if len(values) >= setup[3]:
            chosen = setup
            break
    if chosen is None:
        return Forecast(
            reliability="none",
            headline="Not enough history to look ahead yet.",
            detail="A forecast needs at least a year of months, or about 20 weeks.",
        )
    grain, season, ahead, _ = chosen

    # Months with no rows: nothing happened (totals) or nothing to go on (averages).
    filled = values.fillna(0) if m.additive else values.interpolate().bfill().ffill()
    y = filled.to_numpy(dtype=float)
    guess, wobble, used, seasonal = _fit(y, season, ahead)
    steps = np.arange(1, ahead + 1)
    spread = Z80 * wobble * np.sqrt(1 + steps / used)
    low, high = guess - spread, guess + spread
    if (y >= 0).all():  # sales and counts do not go below zero
        guess, low, high = np.maximum(guess, 0), np.maximum(low, 0), np.maximum(high, 0)

    miss = _miss(y, season, ahead)
    noun = inputs.time.noun
    periods = values.index
    future = pd.period_range(periods[-1] + 1, periods=ahead, freq=periods.freq)
    first, last = period_label(future[0], grain), period_label(future[-1], grain)

    if miss is None or miss > ROUGH:
        reliability = "rough"
        trust = (
            f"Treat it as a rough hint: when tested on the last {ahead} {noun}s it was off by "
            f"about {format_percent(miss)} on average."
            if miss is not None
            else "Treat it as a rough hint: there is not enough history to test it."
        )
    else:
        reliability = "good" if miss <= GOOD else "rough"
        trust = (
            f"Tested on the last {ahead} {noun}s, it was off by about {format_percent(miss)} on "
            "average."
        )
    if miss is not None and miss > 2 * ROUGH:
        return Forecast(
            reliability="none",
            headline="These numbers move too unevenly to forecast.",
            detail=f"Tested on the last {ahead} {noun}s, the forecast was off by about "
            f"{format_percent(miss)} on average, which is too far off to be useful.",
        )

    if m.additive:
        total = float(guess.sum())
        # Against the same months a year earlier when there are seasons, else the last few.
        earlier = y[-season : -season + ahead] if seasonal else y[-ahead:]
        before = float(earlier.sum())
        than = f"the same {noun}s a year earlier" if seasonal else f"the last {ahead} {noun}s"
        headline = (
            f"{first} to {last}: about {m.fmt(total)} in all, likely between "
            f"{m.fmt(float(low.sum()))} and {m.fmt(float(high.sum()))}."
        )
        points = [f"About {m.fmt(total / ahead)} a {noun}, on average."]
        if before:
            change = (total - before) / abs(before)
            points.append(
                f"That is {format_percent(abs(change))} {'more' if change >= 0 else 'less'} "
                f"than {than} ({m.fmt(before)})."
            )
    else:
        headline = (
            f"{first} to {last}: {m.what_lower} likely around {m.fmt(float(guess.mean()))}, "
            f"between {m.fmt(float(low.min()))} and {m.fmt(float(high.max()))}."
        )
        points = []
    if seasonal:
        best = int(np.argmax(guess))
        points.append(f"Highest expected: {period_label(future[best], grain)}.")
    method = (
        "From the trend of the last few years and how each "
        f"{'month' if grain == 'monthly' else 'week'} usually compares with the rest of the year."
        if seasonal
        else "From the recent trend (not enough years yet to learn the seasons)."
    )

    shown = min(len(y), SHOWN_HISTORY)
    history = [period_label(p, grain) for p in periods[-shown:]]
    labels = history + [period_label(p, grain) for p in future]
    blank = [None] * (shown - 1)
    join = [clean_number(y[-1])]  # the likely line starts from the last real point
    chart = ChartSpec(
        id="forecast",
        kind="line",
        title=f"{m.what}: what may come next",
        caption=f"The likely path for {first} to {last}, with a range.",
        note="The range covers about 8 in 10 likely outcomes. A forecast cannot know about "
        "events that have not happened yet.",
        reading=f"Each point is one {noun}. The first line is what happened; the others are the "
        "likely path and the lowest and highest it is likely to be.",
        value_label=m.what,
        value_format=value_format(inputs),
        categories=labels,
        series=[
            ChartSeries(name="What happened",
                        values=[clean_number(x) for x in y[-shown:]] + [None] * ahead),
            ChartSeries(name="Likely", values=blank + join + [clean_number(x) for x in guess]),
            ChartSeries(name="Low end", values=blank + join + [clean_number(x) for x in low]),
            ChartSeries(name="High end", values=blank + join + [clean_number(x) for x in high]),
        ],
    )  # fmt: skip
    return Forecast(
        reliability=reliability,
        headline=headline,
        detail=f"{method} {trust}",
        points=points,
        chart=chart,
    )
