"""What is measured, and how values are combined: a total, an average, the latest value...

Adding is not always right. Prices and ratings are averaged; a bank balance or a population
is a level at a moment, so each period shows its latest value; a rate like "revenue per unit"
is worked out from two totals. Each measure gets a recommended method with a reason in plain
words, and the other sensible methods the user can switch to.
"""

from dataclasses import dataclass

import pandas as pd

from app.services.context_service import NOT_A_MEASURE
from app.services.wording import (
    format_amount,
    format_percent,
    humanize_column,
    lower_label,
    money_currency,
    prefers_average,
    words,
)

ROWS = "__rows__"  # the measure "number of records"
RATIO_PREFIX = "ratio:"  # "ratio:revenue_inr/units_sold"

HOW_LABELS = {
    "sum": "Total",
    "mean": "Average",
    "median": "Typical (middle value)",
    "latest": "Latest value",
    "ratio": "Worked out from totals",
    "count": "Count",
    "nunique": "Count of different values",
    "max": "Highest",
    "min": "Lowest",
}

# Levels at a moment, not amounts that pile up: adding January's balance to February's
# means nothing. Each period shows its latest value; groups are still added together.
SNAPSHOT_WORDS = {
    "balance", "stock", "inventory", "onhand", "headcount", "population", "pop", "aum",
    "holdings", "outstanding", "backlog",
}  # fmt: skip
# Rates that are better worked out from their two parts than averaged row by row.
RATIOS = [
    # (numerator words, denominator words, words of a rate column it replaces, label, kind)
    ({"revenue", "sales", "amount", "turnover"}, {"units", "quantity", "qty"}, {"price"},
     "{num} per unit", "money"),
    ({"conversions", "orders", "purchases", "signups", "leads"},
     {"clicks", "visits", "sessions", "visitors"}, {"conversion", "cvr"}, "Conversion rate",
     "percent"),
    ({"clicks"}, {"impressions", "views"}, {"ctr"}, "Click-through rate", "percent"),
    ({"cost", "spend"}, {"clicks"}, {"cpc"}, "Cost per click", "money"),
    ({"profit"}, {"revenue", "sales"}, {"margin"}, "Profit margin", "percent"),
]  # fmt: skip
# Share prices: "AAPL.Close" is a price on a day, never added up.
PRICE_LEVELS = {"open", "high", "low", "close", "adj", "adjusted"}
# A few huge values pull an average far from what is typical (salaries, house prices).
SKEWED = 1.25  # mean more than 25% above the median


@dataclass
class Measure:
    """The number being tracked, and the method that combines its values."""

    id: str  # a column name, ROWS, or "ratio:<numerator>/<denominator>"
    how: str  # a key of HOW_LABELS
    label: str  # "Revenue (INR)"
    noun: str  # inside a sentence: "revenue (INR)"
    currency: str | None
    indian: bool
    column: str | None = None  # None for ROWS; the numerator for ratios
    denominator: str | None = None
    percent: bool = False  # values are fractions shown as percentages
    time_column: str | None = None  # needed for "latest"
    entity: str | None = None  # for "latest": one value per store, country... added up

    # --- computing -----------------------------------------------------------------------

    def aggregate_by(self, frame: pd.DataFrame, key) -> pd.Series:
        """The measure for each value of key (periods, groups): one number per key."""
        if self.how == "count":
            return frame.groupby(key, observed=True).size().astype(float)
        if self.how == "ratio":
            grouped = frame.groupby(key, observed=True)
            top = grouped[self.column].sum(min_count=1)
            bottom = grouped[self.denominator].sum(min_count=1)
            return (top / bottom.where(bottom != 0)).astype(float)
        if self.how == "latest":
            return self._latest(frame, key)
        values = frame.groupby(key, observed=True)[self.column]
        if self.how == "sum":
            return values.sum(min_count=1).astype(float)
        if self.how == "nunique":
            return values.nunique().astype(float)
        return values.agg(self.how).astype(float)

    def _latest(self, frame: pd.DataFrame, key) -> pd.Series:
        if not self.time_column or self.time_column not in frame:
            return frame.groupby(key, observed=True)[self.column].last().astype(float)
        parts = {"k": key, "t": frame[self.time_column], "v": frame[self.column]}
        if self.entity:
            parts["e"] = frame[self.entity]
        rows = pd.DataFrame(parts).dropna(subset=["k", "t", "v"])
        if self.entity:
            # Each store's (country's...) latest value in the period, then added up.
            last = rows.sort_values("t").groupby(["k", "e"], observed=True).tail(1)
        else:
            last = rows[rows["t"] == rows.groupby("k", observed=True)["t"].transform("max")]
        result = last.groupby("k", observed=True)["v"].sum().astype(float)
        result.index.name = None
        return result

    def total(self, frame: pd.DataFrame) -> float:
        """The measure over all of frame: one number."""
        if frame.empty:
            return float("nan")
        values = self.aggregate_by(frame, pd.Series(0, index=frame.index))
        return float(values.iloc[0]) if len(values) else float("nan")

    def fmt(self, value: float) -> str:
        if self.percent:
            return format_percent(value)
        return format_amount(value, self.currency, self.indian)

    # --- words ---------------------------------------------------------------------------

    @property
    def additive(self) -> bool:
        """Totals and counts add up across groups: "38% of revenue" makes sense."""
        return self.how in ("sum", "count", "latest")

    @property
    def average(self) -> bool:
        """Describes a typical row: tiny groups are left out, axes need not start at 0."""
        return self.how in ("mean", "median", "ratio", "max", "min")

    @property
    def shares_make_sense(self) -> bool:
        return self.additive and not self.percent

    @property
    def what(self) -> str:
        """For titles: "Revenue (INR)", "Average annual salary (INR)", "Number of records"."""
        if self.how == "count":
            return "Number of records"
        if self.how == "nunique":
            return f"Number of d{different_label(self.column)[1:]}"
        prefix = {"mean": "Average", "median": "Typical", "max": "Highest", "min": "Lowest"}
        if self.how in prefix:
            return f"{prefix[self.how]} {self.noun}"
        return self.label

    @property
    def what_lower(self) -> str:
        """Inside a sentence: "total revenue (INR)", "average price", "all records"."""
        if self.how == "count":
            return "all records"
        if self.how == "sum":
            return self.noun if self.noun.startswith("total") else f"total {self.noun}"
        if self.how in ("latest", "ratio"):
            return self.noun
        what = self.what
        return what[0].lower() + what[1:]


# --- choosing methods ----------------------------------------------------------------------


@dataclass
class Method:
    how: str
    recommended: bool = False
    reason: str | None = None


@dataclass
class MeasureChoice:
    id: str
    label: str
    methods: list[Method]

    @property
    def recommended(self) -> Method:
        return next((m for m in self.methods if m.recommended), self.methods[0])


def different_label(name: str) -> str:
    """ "customer_id" -> "Different customers"; "sku" -> "Different SKU values"."""
    parts = [w for w in words(name) if w not in {"id", "code", "no", "num", "number", "key"}]
    if not parts:
        return f"Different {humanize_column(name)} values"
    noun = " ".join(parts)
    if noun.endswith("y") and not noun.endswith(("ay", "ey", "oy", "uy")):
        return f"Different {noun[:-1]}ies"
    return f"Different {noun}es" if noun.endswith(("s", "x", "ch", "sh")) else f"Different {noun}s"


def _has_word(name: str, choices: set[str]) -> bool:
    return any(w in choices for w in words(name))


def _numeric_metrics(df: pd.DataFrame, profile: dict) -> list[str]:
    """Columns of numbers worth measuring: not map coordinates, codes or class numbers."""
    return [
        c["name"]
        for c in profile["column_details"]
        if c["role"] == "metric"
        and c["name"] in df
        and pd.api.types.is_numeric_dtype(df[c["name"]])
        and not pd.api.types.is_bool_dtype(df[c["name"]])
        and not NOT_A_MEASURE.search("_".join(words(c["name"])))
    ]


def _find_ratio(df: pd.DataFrame, metrics: list[str], rate_column: str | None = None):
    """(numerator, denominator, label, kind) for a rate column, or every pair when None."""
    found = []
    for top_words, bottom_words, rate_words, label, kind in RATIOS:
        if rate_column is not None and not _has_word(rate_column, rate_words):
            continue
        tops = [m for m in metrics if _has_word(m, top_words) and m != rate_column]
        bottoms = [m for m in metrics if _has_word(m, bottom_words) and m != rate_column]
        if not tops or not bottoms:
            continue
        top = max(tops, key=lambda c: abs(float(df[c].sum())))
        bottom = max(bottoms, key=lambda c: abs(float(df[c].sum())))
        if top == bottom:
            continue
        found.append((top, bottom, label.format(num=humanize_column(top).split(" (")[0]), kind))
    return found


def _skewed(values: pd.Series) -> bool:
    values = values.dropna()
    if len(values) < 30 or (values <= 0).any():
        return False
    median = float(values.median())
    return median > 0 and float(values.mean()) > SKEWED * median


def _choices_for_column(df: pd.DataFrame, name: str, metrics: list[str]) -> list[Method]:
    label = lower_label(name)
    if _has_word(name, SNAPSHOT_WORDS):
        return [
            Method(
                "latest",
                True,
                f"{humanize_column(name)} is a level at a moment, like a balance, so each period "
                "shows its latest value instead of adding them up.",
            ),
            Method("mean"),
            Method("max"),
            Method("min"),
        ]
    if prefers_average(name) or (words(name) or [""])[-1] in PRICE_LEVELS:
        methods: list[Method] = []
        ratios = _find_ratio(df, metrics, rate_column=name)
        if ratios:
            top, bottom, _, _ = ratios[0]
            methods.append(
                Method(
                    "ratio",
                    True,
                    f"Worked out as {lower_label(top)} ÷ {lower_label(bottom)}, so big orders "
                    "count for more than small ones.",
                )
            )
        skewed = _skewed(df[name])
        average_reason = f"Adding up {label} values means nothing, so they are averaged."
        skew_reason = (
            "A few very large values pull the average up, so the middle value is used: "
            "half are above it, half below."
        )
        methods += [
            Method("mean", not methods and not skewed, None if skewed else average_reason),
            Method("median", not methods and skewed, skew_reason if skewed else None),
            Method("max"),
            Method("min"),
        ]
        return methods
    return [
        Method("sum", True, f"Amounts like {label} add up, so they are totalled."),
        Method("mean"),
        Method("median"),
        Method("max"),
        Method("min"),
    ]


def measure_choices(df: pd.DataFrame, profile: dict) -> list[MeasureChoice]:
    """Every measure the user can pick, with its methods, best first."""
    metrics = _numeric_metrics(df, profile)
    choices = [
        MeasureChoice(name, humanize_column(name), _choices_for_column(df, name, metrics))
        for name in metrics
    ]
    # Rates that can be worked out but have no column of their own: "Click-through rate".
    covered = {
        _find_ratio(df, metrics, rate_column=c.id)[0][:2]
        for c in choices
        if any(m.how == "ratio" for m in c.methods)
    }
    for top, bottom, label, _kind in _find_ratio(df, metrics):
        if (top, bottom) not in covered:
            reason = f"Worked out as {lower_label(top)} ÷ {lower_label(bottom)}."
            choices.append(
                MeasureChoice(
                    f"{RATIO_PREFIX}{top}/{bottom}", label, [Method("ratio", True, reason)]
                )
            )
    choices.append(
        MeasureChoice(ROWS, "Number of records", [Method("count", True, "Each row is counted.")])
    )
    # Repeated IDs (customer_id): "number of different customers".
    rows = len(df)
    for col in profile["column_details"]:
        name = col["name"]
        id_like = col["role"] == "identifier" or (
            col["role"] == "category" and (words(name) or [""])[-1] in {"id", "code", "email"}
        )
        if id_like and name in df and 2 <= col["stats"]["unique"] < 0.9 * rows:
            label = different_label(name)
            reason = "Each value is counted once, however many rows it appears in."
            choices.append(MeasureChoice(name, label, [Method("nunique", True, reason)]))
    return choices


def find_entity(df: pd.DataFrame, profile: dict, time_column: str | None) -> str | None:
    """The column that names each thing measured over time: one row per store per month."""
    if not time_column or time_column not in df:
        return None
    best: tuple[int, str] | None = None
    for col in profile["column_details"]:
        name = col["name"]
        if col["role"] not in ("category", "identifier") or name not in df:
            continue
        unique = df[name].nunique()
        if not 2 <= unique <= 5000:
            continue
        repeated = df.duplicated(subset=[name, time_column]).mean()
        if repeated < 0.05 and (best is None or unique > best[0]):
            best = (unique, name)
    return best[1] if best else None


def build_measure(
    df: pd.DataFrame,
    profile: dict,
    context: dict,
    measure_id: str | None,
    how: str | None,
    time_column: str | None,
) -> tuple[Measure, MeasureChoice]:
    """The measure to show. Unknown choices fall back to the recommended ones."""
    choices = measure_choices(df, profile)
    by_id = {c.id: c for c in choices}
    choice = by_id.get(measure_id or "") or by_id.get(context.get("primary_metric") or "")
    if choice is None:
        choice = by_id[ROWS]
    method = next((m for m in choice.methods if m.how == how), choice.recommended)

    indian = context.get("region") == "India" or context.get("currency") == "INR"
    details = {c["name"]: c["details"] for c in profile["column_details"]}
    metrics = _numeric_metrics(df, profile)

    if choice.id == ROWS:
        return Measure(ROWS, "count", "Records", "records", None, indian), choice
    if method.how == "nunique":
        label = choice.label
        return (
            Measure(choice.id, "nunique", label, label.lower(), None, indian, column=choice.id),
            choice,
        )

    column = choice.id
    denominator = None
    kind = None
    label = humanize_column(column)
    if method.how == "ratio":
        if column.startswith(RATIO_PREFIX):
            column, denominator = column.removeprefix(RATIO_PREFIX).split("/", 1)
            label = choice.label
        else:
            column, denominator, _, _ = _find_ratio(df, metrics, rate_column=choice.id)[0]
        kind = next(k for t, b, _, k in _find_ratio(df, metrics) if (t, b) == (column, denominator))
        if not choice.id.startswith(RATIO_PREFIX):
            label = humanize_column(choice.id)

    currency = (
        None
        if kind == "percent"
        else money_currency(column, details.get(column, {}), context.get("currency"))
    )
    measure = Measure(
        id=choice.id,
        how=method.how,
        label=label,
        noun=label[0].lower() + label[1:] if not label[:2].isupper() else label,
        currency=currency,
        indian=indian if not currency else currency == "INR",
        column=column,
        denominator=denominator,
        percent=kind == "percent",
        time_column=time_column,
        entity=find_entity(df, profile, time_column) if method.how == "latest" else None,
    )
    return measure, choice
