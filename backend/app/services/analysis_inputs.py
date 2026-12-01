"""What the charts and insights are about: the main number, the time axis and the groupings.

Charts and insights both start here, so they always agree on what is measured and how.
"""

import math
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.services.wording import (
    GRAIN_NOUNS,
    format_amount,
    humanize_column,
    lower_label,
    money_currency,
    period_label,
    prefers_average,
)

GRAIN_ORDER = ["hourly", "daily", "weekly", "monthly", "quarterly", "yearly"]
FREQ = {"hourly": "h", "daily": "D", "weekly": "W", "monthly": "M", "quarterly": "Q", "yearly": "Y"}
MAX_TREND_POINTS = 120
MAX_GROUPS = 30
# Month 1-12 or day 1-31 groups data but says nothing about it: never a breakdown.
CALENDAR_PART = re.compile(r"^(month|day|weekday|week|quarter|hour|qtr)(_?(no|num|number))?$", re.I)
# Averages of tiny groups are noise: 24 people can have any average. Leave them out.
MIN_ROWS_FOR_AVERAGE = 30


@dataclass
class Measure:
    """The number being tracked, and how to add it up: a total, an average or a count."""

    column: str | None  # None means "count the rows"
    label: str  # "Revenue (INR)", "Records"
    noun: str  # for sentences: "revenue (INR)", "records"
    average: bool
    currency: str | None
    indian: bool

    def aggregate(self, grouped) -> pd.Series:
        if self.column is None:
            return grouped.size().astype(float)
        values = grouped[self.column]
        return (values.mean() if self.average else values.sum(min_count=1)).astype(float)

    def total(self, df: pd.DataFrame) -> float:
        if self.column is None:
            return float(len(df))
        values = df[self.column].dropna()
        return float(values.mean() if self.average else values.sum())

    def fmt(self, value: float) -> str:
        return format_amount(value, self.currency, self.indian)

    @property
    def what(self) -> str:
        """Title case: "Revenue (INR)", "Average annual salary (INR)", "Number of records"."""
        if self.column is None:
            return "Number of records"
        return f"Average {self.noun}" if self.average else self.label

    @property
    def what_lower(self) -> str:
        """Inside a sentence: "total revenue (INR)", "average annual salary (INR)", "records"."""
        if self.column is None:
            return "all records"
        if self.average:
            return f"average {self.noun}"
        return self.noun if self.noun.startswith("total") else f"total {self.noun}"

    @property
    def shares_make_sense(self) -> bool:
        """ "38% of revenue" only works for totals of things that cannot be negative."""
        return not self.average


@dataclass
class TimeAxis:
    column: str
    regular: bool
    whole_years: bool
    grain: str  # the grain shown, after stepping up from very fine data
    periods: pd.PeriodIndex  # every period from first to last full one, gaps included
    note: str | None = None  # incomplete periods left out, in words

    @property
    def noun(self) -> str:
        return GRAIN_NOUNS[self.grain]

    def label(self, period: pd.Period) -> str:
        return period_label(period, self.grain)

    def key(self, df: pd.DataFrame, grain: str | None = None) -> pd.Series:
        return df[self.column].dt.to_period(FREQ[grain or self.grain])


@dataclass
class Grouping:
    column: str
    label: str  # "Product"
    groups: int
    score: float


@dataclass
class Inputs:
    df: pd.DataFrame
    measure: Measure
    time: TimeAxis | None
    groupings: list[Grouping] = field(default_factory=list)


def _measure(df: pd.DataFrame, profile: dict, context: dict) -> Measure:
    indian = context.get("region") == "India" or context.get("currency") == "INR"
    name = context.get("primary_metric")
    column = next((c for c in profile["column_details"] if c["name"] == name), None)
    if column is None or name not in df or not pd.api.types.is_numeric_dtype(df[name]):
        return Measure(None, "Records", "records", False, None, indian)
    currency = money_currency(name, column["details"], context.get("currency"))
    return Measure(
        column=name,
        label=humanize_column(name),
        noun=lower_label(name),
        average=prefers_average(name),
        currency=currency,
        indian=indian if not currency else currency == "INR",
    )


def full_periods(
    dates: pd.Series, grain: str, regular: bool = True, whole_years: bool = False
) -> tuple[pd.PeriodIndex, list[str]]:
    """Every period from the first to the last, minus a first or last one only partly covered.

    A month with data for only ten days looks like a crash on a chart, so it is left out.
    """
    freq = FREQ[grain]
    first, last = dates.min(), dates.max()
    periods = pd.period_range(first.to_period(freq), last.to_period(freq), freq=freq)
    dropped: list[str] = []
    # A "year" column (2019, 2020...) names whole years: none of them is partial.
    if grain in ("hourly", "daily") or len(periods) < 3 or whole_years:
        return periods, dropped
    # A period counts as complete when the data covers most of it. Transactions on random days
    # (expenses, say) get more slack: a month whose last entry is on the 18th is still complete.
    length = periods[0].end_time - periods[0].start_time
    tolerance = max(pd.Timedelta(days=1), length * (0.25 if regular else 0.5))
    if first.normalize() - periods[0].start_time > tolerance:
        dropped.append(period_label(periods[0], grain))
        periods = periods[1:]
    if periods[-1].end_time.normalize() - last.normalize() > tolerance:
        dropped.append(period_label(periods[-1], grain))
        periods = periods[:-1]
    return periods, dropped


def _time_axis(df: pd.DataFrame, profile: dict, context: dict) -> TimeAxis | None:
    time = profile.get("time") or {}
    column = context.get("time_column") or time.get("column")
    if not column or column not in df or not pd.api.types.is_datetime64_any_dtype(df[column]):
        return None
    dates = df[column].dropna()
    if dates.nunique() < 3:
        return None

    grain = context.get("time_grain") or time.get("grain")
    if grain not in GRAIN_ORDER:
        grain = time.get("suggested_grain") or "monthly"
    regular = bool(time.get("regular")) and column == time.get("column")
    details = next((c["details"] for c in profile["column_details"] if c["name"] == column), {})
    whole_years = bool(details.get("from_year"))
    # Step up from very fine data (seven years of days) to something a person can read.
    while True:
        periods, dropped = full_periods(dates, grain, regular, whole_years)
        if len(periods) <= MAX_TREND_POINTS or grain == "yearly":
            break
        grain = GRAIN_ORDER[GRAIN_ORDER.index(grain) + 1]
    if len(periods) < 2:
        return None

    note = None
    if dropped:
        noun = GRAIN_NOUNS[grain]
        which = " and ".join(dropped)
        plural = "s" if len(dropped) > 1 else ""
        note = f"{which} left out: only part of the {noun}{plural} is in the data."
    return TimeAxis(
        column=column,
        regular=regular,
        whole_years=whole_years,
        grain=grain,
        periods=periods,
        note=note,
    )


def _groupings(df: pd.DataFrame, profile: dict, measure: Measure) -> list[Grouping]:
    """Category columns ranked by how much they tell: uneven totals, a readable number of groups."""
    ranked: list[Grouping] = []
    for col in profile["column_details"]:
        name = col["name"]
        if col["role"] != "category" or name not in df or CALENDAR_PART.match(name.strip()):
            continue
        stats = col["stats"]
        if not 2 <= stats["unique"] <= MAX_GROUPS or stats["missing_pct"] > 50:
            continue
        totals = group_totals(df, name, measure)
        if len(totals) < 2 or totals.mean() == 0:
            continue
        spread = float(totals.std(ddof=0) / abs(totals.mean()))
        readable = 1.0 if 3 <= len(totals) <= 12 else 0.6
        ranked.append(Grouping(name, humanize_column(name), len(totals), spread * readable))
    return sorted(ranked, key=lambda g: g.score, reverse=True)


def group_labels(values: pd.Series) -> pd.Series:
    """Group names as text: 1.0 and 0.0 become "1" and "0"."""
    numbers = values.dropna()
    if pd.api.types.is_numeric_dtype(values) and (numbers % 1 == 0).all():
        return values.astype("Int64").astype("string")
    return values.astype("string")


def group_totals(df: pd.DataFrame, column: str, measure: Measure) -> pd.Series:
    """The measure for each group, leaving out groups too small to average."""
    key = group_labels(df[column])
    grouped = df.groupby(key, observed=True)
    totals = measure.aggregate(grouped).dropna()
    if measure.average:
        sizes = grouped.size()
        totals = totals[sizes.reindex(totals.index) >= MIN_ROWS_FOR_AVERAGE]
    return totals


def build_inputs(df: pd.DataFrame, profile: dict, context: dict) -> Inputs:
    measure = _measure(df, profile, context)
    return Inputs(
        df=df,
        measure=measure,
        time=_time_axis(df, profile, context),
        groupings=_groupings(df, profile, measure),
    )


def series_by_period(inputs: Inputs, frame: pd.DataFrame | None = None) -> pd.Series:
    """The measure for every period on the time axis; NaN where there is no data."""
    time = inputs.time
    assert time is not None
    frame = inputs.df if frame is None else frame
    values = inputs.measure.aggregate(frame.groupby(time.key(frame)))
    return values.reindex(time.periods)


def clean_number(value) -> float | None:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, np.generic):
        value = value.item()
    return round(float(value), 4)
