"""Unusual days and months, and whether each one looks like a real change or a data problem.

Detection compares every period with what was usual around it:
- days with the same weekday in the eight weeks before and after (so quiet Sundays are normal),
- months (or weeks, quarters) with the three periods on either side.
A period is unusual when it is far from that, both in size (30% or more) and against how much
this data normally wobbles (a robust z-score on log ratios).

Each unusual period is then checked:
- data problems: far fewer records than usual (missing data), copies of the same records
  (uploaded twice), or one record that is most of the total (a typo, like extra zeros);
- real causes: a public holiday or festival nearby, every group moving together (something
  outside the data, like a closure), or one group causing it.
"""

import math
import warnings
from dataclasses import dataclass

import holidays
import numpy as np
import pandas as pd

from app.models.analysis import Anomaly, AnomalyCheck, ChartMark, ChartSpec, Question
from app.services.analysis_inputs import FREQ, Inputs, group_labels
from app.services.wording import GRAIN_NOUNS, format_percent, period_label, plural_label

MAX_ANOMALIES = 6
MIN_CHANGE = 0.3  # at least 30% away from usual
Z_DAILY = 4.0
Z_PERIOD = 3.0
MIN_ROWS_FOR_AVERAGE = 30
COUNTRIES = {
    "India": "IN", "United States": "US", "United Kingdom": "GB", "Canada": "CA",
    "Australia": "AU", "Singapore": "SG", "United Arab Emirates": "AE", "Germany": "DE",
    "France": "FR",
}  # fmt: skip
# For whole months only the big ones are worth naming; any holiday counts for a single day.
MAJOR = {
    "IN": ("diwali", "deepavali", "holi", "dussehra", "id-ul-fitr", "christmas"),
}  # fmt: skip
MAJOR_ELSEWHERE = ("christmas", "new year", "thanksgiving", "black friday", "easter", "eid")


@dataclass
class Found:
    start: pd.Timestamp
    end: pd.Timestamp
    grain: str
    value: float
    expected: float
    strength: float  # how far from usual, in robust z-scores

    @property
    def direction(self) -> str:
        return "up" if self.value > self.expected else "down"

    @property
    def change(self) -> float:
        return self.value / self.expected - 1


# --- detection -----------------------------------------------------------------------------


def _median_of_shifts(values: pd.Series, shifts: list[int], minimum: int) -> pd.Series:
    stack = np.vstack([values.shift(s).to_numpy(dtype=float) for s in shifts])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-empty columns are expected
        middle = np.nanmedian(stack, axis=0)
    middle[(~np.isnan(stack)).sum(axis=0) < minimum] = np.nan
    return pd.Series(middle, index=values.index)


def expected_daily(values: pd.Series) -> pd.Series:
    """Usual value for each day: the median of the same weekday, eight weeks either side."""
    return _median_of_shifts(values, [7 * k for k in range(-8, 9) if k], minimum=6)


def expected_periods(values: pd.Series) -> pd.Series:
    """Usual value for each month (week, quarter): the median of three either side."""
    return _median_of_shifts(values, [-3, -2, -1, 1, 2, 3], minimum=4)


def _flag(values: pd.Series, expected: pd.Series, z_limit: float) -> pd.Series:
    """Robust z-score of log(value / expected) for each period; NaN where not comparable."""
    ok = (values > 0) & (expected > 0)
    ratio = np.log(values[ok] / expected[ok])
    if len(ratio) < 8:
        return pd.Series(dtype=float)
    centre = float(ratio.median())
    spread = float((ratio - centre).abs().median()) * 1.4826
    spread = max(spread, 0.02)  # very steady data: still need a real jump
    z = (ratio - centre) / spread
    big = (values[ok] / expected[ok] - 1).abs() >= MIN_CHANGE
    return z[(z.abs() >= z_limit) & big]


def _series(inputs: Inputs, freq: str) -> tuple[pd.Series, pd.Series]:
    """The measure and the row count per period, every period present (gaps as NaN)."""
    df, time = inputs.df, inputs.time
    assert time is not None
    key = df[time.column].dt.to_period(freq)
    values = inputs.measure.aggregate_by(df, key)
    counts = df.groupby(key, observed=True).size().astype(float)
    full = pd.period_range(key.min(), key.max(), freq=freq)
    return values.reindex(full), counts.reindex(full)


def _daily(inputs: Inputs) -> list[Found]:
    values, counts = _series(inputs, "D")
    if values.notna().sum() < 56:  # eight weeks at least
        return []
    if inputs.measure.average:
        values = values.where(counts >= MIN_ROWS_FOR_AVERAGE)
    expected = expected_daily(values)
    z = _flag(values, expected, Z_DAILY)
    found: list[Found] = []
    # Neighbouring unusual days in the same direction become one stretch (a lockdown).
    for period in sorted(z.index):
        day = period.start_time
        direction = z[period] > 0
        last = found[-1] if found else None
        if last and (last.value > last.expected) == direction and (day - last.end).days <= 3:
            last.end = day
            last.value += float(values[period]) if not inputs.measure.average else 0
            last.expected += float(expected[period]) if not inputs.measure.average else 0
            last.strength = max(last.strength, abs(float(z[period])))
            continue
        found.append(
            Found(day, day, "daily", float(values[period]), float(expected[period]),
                  abs(float(z[period])))
        )  # fmt: skip
    if inputs.measure.average:
        # A stretch of averages: the average over the stretch against the usual average.
        for f in found:
            span = (values.index.start_time >= f.start) & (values.index.start_time <= f.end)
            f.value = float(values[span].mean())
            f.expected = float(expected[span].mean())
    return found


def _periods(inputs: Inputs) -> list[Found]:
    time = inputs.time
    assert time is not None
    if time.grain in ("hourly", "daily"):
        return []
    values, counts = _series(inputs, FREQ[time.grain])
    values = values.reindex(time.periods)  # complete periods only
    counts = counts.reindex(time.periods)
    if values.notna().sum() < 8:
        return []
    if inputs.measure.average:
        values = values.where(counts >= MIN_ROWS_FOR_AVERAGE)
    expected = expected_periods(values)
    z = _flag(values, expected, Z_PERIOD)
    found: list[Found] = []
    for p in sorted(z.index):
        up = z[p] > 0
        last = found[-1] if found else None
        # Next to the last one and the same way: one stretch ("Apr – Jun 2020").
        if (
            last
            and (last.value > last.expected) == up
            and last.end + pd.Timedelta(days=1) >= (p.start_time)
        ):
            last.end = p.end_time.normalize()
            if inputs.measure.average:
                last.value = (last.value + float(values[p])) / 2
                last.expected = (last.expected + float(expected[p])) / 2
            else:
                last.value += float(values[p])
                last.expected += float(expected[p])
            last.strength = max(last.strength, abs(float(z[p])))
            continue
        found.append(
            Found(p.start_time, p.end_time.normalize(), time.grain, float(values[p]),
                  float(expected[p]), abs(float(z[p])))
        )  # fmt: skip
    return found


def find(inputs: Inputs) -> list[Found]:
    if inputs.time is None or inputs.measure.how not in (
        "sum", "count", "latest", "mean", "ratio",
    ):  # fmt: skip
        return []
    native_daily = inputs.time.grain in ("hourly", "daily") or _is_daily(inputs)
    days = _daily(inputs) if native_daily else []
    periods = _periods(inputs)

    # When unusual days inside a month account for most of the month being unusual, the
    # days say it better: keep them, drop the month.
    def explained(p: Found) -> bool:
        inside = [
            d for d in days
            if d.direction == p.direction and d.start <= p.end and d.end >= p.start
        ]  # fmt: skip
        if any((d.end - d.start).days >= 6 for d in inside):
            return True
        if inputs.measure.average:
            return bool(inside)
        gap = sum(d.value - d.expected for d in inside)
        return abs(gap) >= 0.5 * abs(p.value - p.expected)

    kept = [p for p in periods if not explained(p)]
    found = sorted(days + kept, key=lambda f: f.strength, reverse=True)[:MAX_ANOMALIES]
    return sorted(found, key=lambda f: f.start)


def _is_daily(inputs: Inputs) -> bool:
    assert inputs.time is not None
    dates = inputs.df[inputs.time.column].dropna().dt.normalize()
    days = dates.nunique()
    span = (dates.max() - dates.min()).days + 1
    return days >= 56 and days >= 0.5 * span


# --- checks --------------------------------------------------------------------------------


def _rows_in(inputs: Inputs, found: Found) -> pd.DataFrame:
    assert inputs.time is not None
    dates = inputs.df[inputs.time.column]
    return inputs.df[(dates >= found.start) & (dates < found.end + pd.Timedelta(days=1))]


def _usual_rows(inputs: Inputs, found: Found) -> float:
    """How many records such a period usually has."""
    if found.grain == "daily":
        _, counts = _series(inputs, "D")
        expected = expected_daily(counts.fillna(0.0))
        span = (counts.index.start_time >= found.start) & (counts.index.start_time <= found.end)
        return float(expected[span].sum())
    _, counts = _series(inputs, FREQ[found.grain])
    period = pd.Period(found.start, freq=FREQ[found.grain])
    return float(expected_periods(counts).get(period, float("nan")))


def _check_gap(inputs: Inputs, found: Found, rows: pd.DataFrame) -> AnomalyCheck | None:
    if inputs.measure.how == "count":
        return None  # fewer records is the finding itself, not a sign of missing data
    usual = _usual_rows(inputs, found)
    if math.isnan(usual) or usual < 5:
        return None
    if found.direction == "down" and len(rows) < 0.5 * usual:
        return AnomalyCheck(
            kind="gap",
            verdict="data",
            text=(
                f"Only {len(rows):,} records, against about {round(usual):,} usually. "
                "Some data may be missing for this time."
            ),
        )
    return None


def _check_duplicates(inputs: Inputs, rows: pd.DataFrame, id_columns: list[str]):
    if len(rows) < 5:
        return None
    compare = [c for c in rows.columns if c not in id_columns]
    copies = int(rows.duplicated(subset=compare).sum())
    if copies >= 3 and copies >= 0.2 * len(rows):
        return AnomalyCheck(
            kind="duplicates",
            verdict="data",
            text=(
                f"{copies:,} of {len(rows):,} records repeat another one exactly"
                f"{' (apart from the ID)' if id_columns else ''}. "
                "The same data may have been added twice."
            ),
        )
    return None


def _check_outlier_row(inputs: Inputs, found: Found, rows: pd.DataFrame, id_columns):
    m = inputs.measure
    # With one or two records per period, one record is always "most of the total".
    if found.direction != "up" or m.how != "sum" or not m.column or len(rows) < 3:
        return None
    values = rows[m.column].dropna()
    total = float(values.sum())
    if values.empty or total <= 0:
        return None
    top_index = values.idxmax()
    top = float(values[top_index])
    # Compare with the biggest record other periods usually have: a monthly payroll of
    # ₹5 lakh is normal if every month has one.
    assert inputs.time is not None
    freq = "D" if found.grain == "daily" else FREQ[found.grain]
    key = inputs.df[inputs.time.column].dt.to_period(freq)
    biggest = inputs.df.groupby(key, observed=True)[m.column].max()
    usual_biggest = float(biggest[biggest.index != pd.Period(found.start, freq=freq)].median())
    if top / total < 0.4 or not usual_biggest or top < 3 * usual_biggest:
        return None
    typical = usual_biggest
    which = ""
    if id_columns:
        which = f" ({id_columns[0].replace('_', ' ')} {rows.loc[top_index, id_columns[0]]})"
    return AnomalyCheck(
        kind="outlier_row",
        verdict="check",
        text=(
            f"One record{which} is {format_percent(top / total)} of the total: {m.fmt(top)}, "
            f"about {round(top / typical):,} times the biggest record in a usual "
            f"{GRAIN_NOUNS[found.grain]}. It may be a one-off, or a typo like extra zeros."
        ),
    )


def _holiday_calendar(inputs: Inputs, region: str | None):
    if inputs.time is None:
        return None
    dates = inputs.df[inputs.time.column].dropna()
    years = range(dates.min().year - 1, dates.max().year + 2)
    code = COUNTRIES.get(region or "")
    if code is None:
        # No country: only the dates nearly everyone shares.
        calendar = holidays.HolidayBase()
        for year in years:
            calendar[f"{year}-01-01"] = "New Year's Day"
            calendar[f"{year}-12-24"] = "Christmas Eve"
            calendar[f"{year}-12-25"] = "Christmas"
            calendar[f"{year}-12-31"] = "New Year's Eve"
        return calendar
    try:
        calendar = holidays.country_holidays(code, years=years)
    except (KeyError, NotImplementedError):
        return None
    if code == "US":  # the shopping day after Thanksgiving is not a public holiday
        for day, name in list(calendar.items()):
            if "Thanksgiving" in name:
                calendar[day + pd.Timedelta(days=1)] = "Black Friday"
    return calendar


def calendar_majors(calendar) -> tuple[str, ...]:
    return MAJOR.get(getattr(calendar, "country", ""), MAJOR_ELSEWHERE)


def _check_holiday(found: Found, calendar) -> AnomalyCheck | None:
    # Every year and quarter has holidays; naming one would explain nothing.
    if not calendar or found.grain in ("quarterly", "yearly"):
        return None
    if found.grain == "daily":
        first, last = found.start - pd.Timedelta(days=3), found.end + pd.Timedelta(days=1)
        names = [
            (pd.Timestamp(day), name)
            for day, name in sorted(calendar.items())
            if first <= pd.Timestamp(day) <= last
        ]
    else:
        names = [
            (pd.Timestamp(day), name)
            for day, name in sorted(calendar.items())
            if found.start <= pd.Timestamp(day) <= found.end
            and any(word in name.lower() for word in calendar_majors(calendar))
        ]
    if not names:
        return None
    day, name = names[0]
    when = f"{day.day} {day.strftime('%b %Y')}"
    if found.grain == "daily" and found.start == found.end:
        gap = (day - found.start).days
        if gap == 0:
            text = f"This was {name}."
        elif gap > 0:
            text = f"{name} was {gap} day{'s' if gap > 1 else ''} later ({when})."
        else:
            text = f"{name} was the day before ({when})."
    else:
        others = (
            f" and {len(names) - 1} other holiday{'s' if len(names) > 2 else ''}"
            if len(names) > 1
            else ""
        )
        text = f"{name} ({when}){others} {'fall' if others else 'falls'} in this period."
    return AnomalyCheck(
        kind="holiday",
        verdict="real",
        text=f"{text} Holidays and festivals often change how much is sold or spent.",
    )


def _check_spread(inputs: Inputs, found: Found) -> AnomalyCheck | None:
    """Did every group move together (something outside the data), or did one group do it?"""
    m = inputs.measure
    if not inputs.groupings or m.how not in ("sum", "count"):
        return None
    grouping = inputs.groupings[0]
    df = inputs.df
    rows = _rows_in(inputs, found)
    if rows[grouping.column].nunique() < 2:
        return None  # one group that day (one row a day, say): nothing to compare
    assert inputs.time is not None
    freq = "D" if found.grain == "daily" else FREQ[found.grain]
    key = df[inputs.time.column].dt.to_period(freq)
    labels = group_labels(df[grouping.column]).fillna("Not given")
    table = m.aggregate_by(df, [key, labels]).unstack()
    full = pd.period_range(key.min(), key.max(), freq=freq)
    table = table.reindex(full).fillna(0.0)  # no rows means nothing sold or spent
    usual = table.apply(expected_daily if freq == "D" else expected_periods)
    span = (table.index.start_time >= found.start) & (table.index.start_time <= found.end)
    actual = table[span].sum()
    expected = usual[span].sum(min_count=1)
    both = pd.concat({"actual": actual, "expected": expected}, axis=1).dropna()
    if len(both) < 2:
        return None
    big = both[(both["expected"] > 0) & (both["expected"] >= 0.05 * both["expected"].sum())]
    change = big["actual"] / big["expected"] - 1
    many = plural_label(grouping.column)
    if len(change) >= 2 and (change * (1 if found.direction == "up" else -1) > 0).all():
        low, high = sorted([float(change.min()), float(change.max())], key=abs)
        if abs(float(change.max()) - float(change.min())) <= 0.35:
            word = "rose" if found.direction == "up" else "fell"
            return AnomalyCheck(
                kind="widespread",
                verdict="real",
                text=(
                    f"Every one of the {len(change)} {many} {word} by a similar amount "
                    f"({format_percent(low)} to {format_percent(high)}). That points to "
                    "something outside the data, like a holiday, a closure or an event."
                ),
            )
    gap = both["actual"] - both["expected"]
    total_gap = float(gap.sum())
    if total_gap == 0:
        return None
    lead = (gap if total_gap > 0 else -gap).idxmax()
    share = float(gap[lead] / total_gap)
    if share < 0.6:
        return None
    part = "more than the whole difference" if share > 1 else f"{format_percent(share)} of it"
    actual_lead, expected_lead = both.loc[lead, "actual"], both.loc[lead, "expected"]
    if expected_lead > 0:
        pct = actual_lead / expected_lead - 1
        level = f"It was {format_percent(pct)} {'above' if pct > 0 else 'below'} its usual level."
    else:
        level = f"{m.fmt(actual_lead)}, where there is usually almost nothing."
    return AnomalyCheck(
        kind="concentrated", verdict="real", text=f"Mostly {lead}: {part}. {level}", focus=str(lead)
    )


# --- the cards -----------------------------------------------------------------------------


def _label(found: Found) -> str:
    def day(d: pd.Timestamp) -> str:
        return f"{d.day} {d.strftime('%b %Y')}"

    if found.grain == "daily":
        if found.start == found.end:
            return f"{found.start.strftime('%a')} {day(found.start)}"
        if found.start.year == found.end.year:
            return f"{found.start.day} {found.start.strftime('%b')} – {day(found.end)}"
        return f"{day(found.start)} – {day(found.end)}"
    first = period_label(pd.Period(found.start, freq=FREQ[found.grain]), found.grain)
    last = period_label(pd.Period(found.end, freq=FREQ[found.grain]), found.grain)
    if first == last:
        return first
    if found.grain == "monthly" and found.start.year == found.end.year:
        return f"{found.start.strftime('%b')} – {last}"
    return f"{first} – {last}"


def _why(inputs: Inputs, found: Found, rows: pd.DataFrame) -> Question | None:
    m = inputs.measure
    # "Why?" splits the change by a grouping: the period needs two groups or more.
    if not any(rows[g.column].nunique() >= 2 for g in inputs.groupings):
        return None
    single = found.start == found.end or (
        found.grain != "daily"
        and pd.Period(found.start, freq=FREQ[found.grain])
        == pd.Period(found.end, freq=FREQ[found.grain])
    )
    if not inputs.groupings or not single:
        return None
    freq = "D" if found.grain == "daily" else FREQ[found.grain]
    period = pd.Period(found.start, freq=freq)
    # The same weekday a week earlier (or the same month a year earlier); if that has no
    # data, the closest period before it that does.
    assert inputs.time is not None
    observed = sorted(set(inputs.df[inputs.time.column].dt.to_period(freq).unique()))
    step = 7 if found.grain == "daily" else {"M": 12, "Q": 4, "W": 52}.get(freq[0], 1)
    before = period - step
    if before not in observed:
        earlier = [p for p in observed if p < before] or [p for p in observed if p < period]
        if not earlier:
            return None
        before = earlier[-1]
    return Question(
        kind="why",
        measure=m.id,
        how=m.how,
        before=str(before),
        after=str(period),
        grain=found.grain,
        filters=inputs.filters,
    )


def build_anomalies(inputs: Inputs, profile: dict, region: str | None) -> list[Anomaly]:
    found = find(inputs)
    if not found:
        return []
    id_columns = [c["name"] for c in profile["column_details"] if c["role"] == "identifier"]
    calendar = _holiday_calendar(inputs, region)
    m = inputs.measure
    cards: list[Anomaly] = []
    for index, f in enumerate(found):
        rows = _rows_in(inputs, f)
        checks = [
            c
            for c in (
                _check_gap(inputs, f, rows),
                _check_duplicates(inputs, rows, id_columns),
                _check_outlier_row(inputs, f, rows, id_columns),
                _check_holiday(f, calendar),
                _check_spread(inputs, f),
            )
            if c is not None
        ]
        if any(c.verdict == "data" for c in checks):
            verdict = "data_problem"
        elif any(c.verdict == "real" for c in checks):
            verdict = "likely_real"
        else:
            verdict = "unclear"
        label = _label(f)
        freq = "D" if f.grain == "daily" else FREQ[f.grain]
        count = len(pd.period_range(f.start, f.end, freq=freq))
        noun = GRAIN_NOUNS[f.grain]
        side = "above" if f.change > 0 else "below"
        if count == 1:
            detail = (
                f"{m.what}: {m.fmt(f.value)}, {format_percent(f.change)} {side} the usual "
                f"for such a {noun} ({m.fmt(f.expected)})."
            )
        else:
            amount = f"{m.fmt(f.value)} on average" if m.average else m.fmt(f.value)
            detail = (
                f"{m.what}: {amount} over {count} {noun}s, {format_percent(f.change)} {side} "
                f"the usual {m.fmt(f.expected)}."
            )
        cards.append(
            Anomaly(
                id=f"anomaly-{index}",
                label=label,
                grain=f.grain,
                start=f.start.date().isoformat(),
                end=f.end.date().isoformat(),
                direction=f.direction,
                value=f.value,
                expected=f.expected,
                headline=f"{label}: unusually {'high' if f.direction == 'up' else 'low'}",
                detail=detail,
                verdict=verdict,
                checks=checks,
                why=_why(inputs, f, rows),
                focus=next((c.focus for c in checks if c.focus and c.focus != "Not given"), None),
            )
        )
    return cards


def mark_trend(charts: list[ChartSpec], anomalies: list[Anomaly], grain: str | None) -> None:
    """Circle the unusual periods that are points on the trend chart."""
    trend = next((c for c in charts if c.id == "trend"), None)
    if trend is None or grain is None:
        return
    for a in anomalies:
        if a.grain != grain:
            continue
        periods = pd.period_range(a.start, a.end, freq=FREQ[grain])
        for period in periods:
            category = period_label(period, grain)
            if category in trend.categories:
                trend.marks.append(
                    ChartMark(
                        category=category,
                        label="Unusually high" if a.direction == "up" else "Unusually low",
                        direction=a.direction,
                    )
                )
                a.chart_id = "trend"
