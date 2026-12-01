"""Plain-language words and numbers for sentences people read: "₹12.3 crore", "Mar 2024".

Mirrors frontend/src/lib/humanize.ts so the overview and the insight cards read alike.
"""

import math
import re

import pandas as pd

UNITS = {"inr": "INR", "usd": "USD", "gbp": "GBP", "eur": "EUR", "aed": "AED", "sgd": "SGD"}
# Units that appear in column names but are not money: "max_temperature_c" -> "(°C)".
OTHER_UNITS = {"c": "°C", "f": "°F", "kg": "kg", "km": "km", "pct": "%", "percent": "%"}
SYMBOLS = {"INR": "₹", "USD": "$", "GBP": "£", "EUR": "€", "SGD": "S$"}
AVERAGE_WORDS = {
    "price", "rate", "salary", "age", "rating", "score", "percent", "pct", "margin",
    "discount", "tenure", "temperature", "temp", "length", "width", "height", "weight",
    "depth", "humidity", "speed", "per", "capita", "percap", "expectancy", "avg", "average",
    "mean", "ratio", "index", "yield", "density", "efficiency", "lifeexp",
}  # fmt: skip
# Short forms in column names, spelled out: "gdpPercap" -> "GDP per capita".
ABBREVIATIONS = {
    "pop": "population", "percap": "per capita", "gdp": "GDP", "qty": "quantity",
    "amt": "amount", "avg": "average", "lifeexp": "life expectancy", "yoy": "year on year",
    "kpi": "KPI", "sku": "SKU", "mrp": "MRP", "gst": "GST",
}  # fmt: skip


def words(name: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(name))
    return [w.lower() for w in re.split(r"[_\s\-.]+", spaced) if w]


def humanize_column(name: str) -> str:
    """ "revenue_inr" -> "Revenue (INR)", "order_line_id" -> "Order line ID"."""
    parts = words(name)
    unit = None
    if len(parts) > 1 and (parts[-1] in UNITS or parts[-1] in OTHER_UNITS):
        last = parts.pop()
        unit = UNITS.get(last) or OTHER_UNITS[last]
        if len(parts) > 1 and parts[-1] == "in":  # "salary_in_usd" -> "Salary (USD)"
            parts.pop()
    if parts[-2:] == ["life", "exp"]:
        parts[-2:] = ["lifeexp"]
    label = " ".join("ID" if w == "id" else ABBREVIATIONS.get(w, w) for w in parts) or str(name)
    label = label[0].upper() + label[1:]
    return f"{label} ({unit})" if unit else label


def lower_label(name: str) -> str:
    """For use inside a sentence: "revenue (INR)", but keep "ID" upper case."""
    label = humanize_column(name)
    return label[0].lower() + label[1:] if not label[:2].isupper() else label


def prefers_average(name: str) -> bool:
    """Measures where a total means nothing (prices, salaries, ratings): use the average."""
    parts = words(name)
    return any(w in AVERAGE_WORDS for w in parts) or parts[-2:] == ["life", "exp"]


def money_currency(name: str, details: dict, context_currency: str | None) -> str | None:
    """The currency of a money column, or None if the column is not money."""
    parts = words(name)
    if parts and parts[-1] in UNITS:
        return UNITS[parts[-1]]
    if details.get("currency"):
        return context_currency or ""
    return None


def indian_digits(value: float) -> str:
    """1234567 -> "12,34,567" (Indian grouping)."""
    negative = value < 0
    digits = str(int(round(abs(value))))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        head = ",".join(re.findall(r"\d{1,2}", head[::-1]))[::-1]
        digits = f"{head},{tail}"
    return f"-{digits}" if negative else digits


def _trim(value: float) -> str:
    return indian_digits(value) if abs(value) >= 100 else f"{round(value, 1):g}"


def format_amount(value: float, currency: str | None = None, indian: bool = True) -> str:
    """Numbers in the units people say: ₹12.3 crore, 4.5 lakh, $1.2M, 3.4 million, 812."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "no data"
    symbol = SYMBOLS.get(currency or "", f"{currency} " if currency else "")
    sign = "-" if value < 0 else ""
    abs_value = abs(value)
    if currency == "INR" or (currency is None and indian) or (currency == "" and indian):
        if abs_value >= 1e7:
            return f"{sign}{symbol}{_trim(abs_value / 1e7)} crore"
        if abs_value >= 1e5:
            return f"{sign}{symbol}{_trim(abs_value / 1e5)} lakh"
        small = indian_digits(abs_value) if abs_value >= 100 else f"{round(abs_value, 2):g}"
        return f"{sign}{symbol}{small}"
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs_value >= size:
            return f"{sign}{symbol}{round(abs_value / size, 1):g} {word}"
    small = f"{abs_value:,.0f}" if abs_value >= 100 else f"{round(abs_value, 2):g}"
    return f"{sign}{symbol}{small}"


def format_percent(fraction: float) -> str:
    """0.123 -> "12%", 0.045 -> "4.5%"."""
    pct = abs(fraction) * 100
    return f"{pct:.0f}%" if pct >= 10 else f"{pct:.1f}%".replace(".0%", "%")


def period_label(period: pd.Period, grain: str) -> str:
    start = period.start_time
    # Day numbers are built by hand: strftime's "%-d" does not work on Windows.
    day = f"{start.day} {start.strftime('%b %Y')}"
    if grain == "hourly":
        return f"{start.day} {start.strftime('%b')}, {start.strftime('%H')}:00"
    if grain == "daily":
        return day
    if grain == "weekly":
        return f"week of {day}"
    if grain == "monthly":
        return start.strftime("%b %Y")
    if grain == "quarterly":
        return f"Q{period.quarter} {period.year}"
    return str(period.year)


GRAIN_NOUNS = {
    "hourly": "hour",
    "daily": "day",
    "weekly": "week",
    "monthly": "month",
    "quarterly": "quarter",
    "yearly": "year",
}


# Nouns that read well in "3 of 9 products". Anything else is quoted: '3 of 9 "Strstate" values'.
PLURAL_SAFE = {
    "region", "product", "category", "city", "state", "country", "branch", "store", "shop",
    "department", "vendor", "supplier", "customer", "client", "channel", "segment", "brand",
    "team", "continent", "location", "zone", "outlet", "warehouse", "item", "service", "plan",
    "campaign", "source", "platform", "office", "site", "market", "type", "group", "class",
    "line", "method", "mode", "gender", "role", "designation", "employee",
}  # fmt: skip


def plural_label(name: str) -> str:
    """Plural for a sentence: "region" -> "regions", "STRSTATE" -> '"Strstate" values'."""
    parts = [w for w in words(name) if w not in UNITS]
    if parts and len(parts) <= 2 and parts[-1] in PLURAL_SAFE:
        last = parts[-1]
        if re.search(r"[^aeiou]y$", last):
            last = last[:-1] + "ies"
        elif re.search(r"(s|x|ch|sh)$", last):
            last += "es"
        else:
            last += "s"
        return " ".join([*parts[:-1], last])
    return f'"{humanize_column(name)}" values'


def singular_label(name: str) -> str:
    parts = [w for w in words(name) if w not in UNITS]
    if parts and len(parts) <= 2 and parts[-1] in PLURAL_SAFE:
        return " ".join(parts)
    return f'"{humanize_column(name)}" value'
