"""Why a number changed: how much each group, price, volume or mix added or took away.

Every breakdown here adds up exactly to the change it explains, so the waterfall chart
starts at one total and lands on the other.

- Totals and counts: each group's change (South +₹1.6 crore, West −₹0.4 crore).
- Revenue with units: selling more (volume) against charging more (price per unit).
- Averages and rates: values changing inside each group against the mix of groups changing.
  More junior hires pull the average salary down even if nobody's pay fell.
"""

from dataclasses import dataclass

import pandas as pd

from app.services.analysis_inputs import group_labels
from app.services.measures import Measure

EXPLAINABLE = ("sum", "count", "latest", "mean", "ratio")
MIX = "Change in mix"


@dataclass
class Breakdown:
    column: str  # the grouping column
    effects: pd.Series  # name -> amount added (+) or taken away (-); sums to the change
    before: pd.Series  # each group's value before (for totals) or average before
    after: pd.Series
    weights_before: pd.Series | None = None  # shares of rows (averages only)
    weights_after: pd.Series | None = None

    def score(self, change: float) -> float:
        """How well one item explains the change: its share of all movement, same direction."""
        if change == 0 or self.effects.empty:
            return 0.0
        same = self.effects[self.effects * change > 0]
        # "Not given" leading the change says the data is incomplete, not why it moved.
        if same.empty or same.abs().idxmax() == "Not given":
            return 0.0
        return float(same.abs().max() / self.effects.abs().sum())


def _labels(frame: pd.DataFrame, column: str) -> pd.Series:
    return group_labels(frame[column]).fillna("Not given")


def additive(m: Measure, before: pd.DataFrame, after: pd.DataFrame, column: str) -> Breakdown:
    b = m.aggregate_by(before, _labels(before, column))
    a = m.aggregate_by(after, _labels(after, column))
    both = pd.concat({"before": b, "after": a}, axis=1).fillna(0.0)
    effects = (both["after"] - both["before"]).sort_values(ascending=False)
    return Breakdown(column, effects, both["before"], both["after"])


def _weights(m: Measure, frame: pd.DataFrame, key: pd.Series) -> pd.Series:
    """Each group's share: of rows for an average, of the denominator for a rate."""
    if m.how == "ratio":
        sizes = frame.groupby(key, observed=True)[m.denominator].sum()
    else:
        sizes = frame[m.column].notna().groupby(key, observed=True).sum()
    total = float(sizes.sum())
    return sizes / total if total else sizes * 0.0


def average(m: Measure, before: pd.DataFrame, after: pd.DataFrame, column: str) -> Breakdown:
    """Average change = within-group change (one effect per group) + change in mix."""
    kb, ka = _labels(before, column), _labels(after, column)
    wb, wa = _weights(m, before, kb), _weights(m, after, ka)
    vb, va = m.aggregate_by(before, kb), m.aggregate_by(after, ka)
    table = pd.concat({"wb": wb, "wa": wa, "vb": vb, "va": va}, axis=1)
    table[["wb", "wa"]] = table[["wb", "wa"]].fillna(0.0)
    # A group present in only one period: its value counts as unchanged.
    table["vb"] = table["vb"].fillna(table["va"])
    table["va"] = table["va"].fillna(table["vb"])
    table = table.dropna()
    within = (table["wa"] * (table["va"] - table["vb"])).sort_values(ascending=False)
    mix = float(((table["wa"] - table["wb"]) * table["vb"]).sum())
    effects = pd.concat([within, pd.Series({MIX: mix})])
    return Breakdown(column, effects, table["vb"], table["va"], table["wb"], table["wa"])


def by_group(m: Measure, before: pd.DataFrame, after: pd.DataFrame, column: str) -> Breakdown:
    if m.how in ("mean", "ratio"):
        return average(m, before, after, column)
    return additive(m, before, after, column)


@dataclass
class PriceVolume:
    units_column: str
    units_before: float
    units_after: float
    price_before: float
    price_after: float
    volume: float  # added by selling more (or fewer) units, at the old price
    price: float  # added by the change in price per unit


def price_volume(
    m: Measure, before: pd.DataFrame, after: pd.DataFrame, units: str
) -> PriceVolume | None:
    """Revenue change = (units change × old price) + (price change × new units). Exact."""
    rb, ra = before[m.column].sum(), after[m.column].sum()
    ub, ua = before[units].sum(), after[units].sum()
    if not ub or not ua:
        return None
    pb, pa = rb / ub, ra / ua
    return PriceVolume(
        units_column=units,
        units_before=float(ub),
        units_after=float(ua),
        price_before=float(pb),
        price_after=float(pa),
        volume=float((ua - ub) * pb),
        price=float((pa - pb) * ua),
    )
