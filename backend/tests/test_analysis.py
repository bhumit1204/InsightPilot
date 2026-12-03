from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services.wording import format_amount, format_percent, humanize_column, indian_digits

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)


def upload(content: bytes, filename: str = "data.csv") -> str:
    response = client.post("/api/sessions", files={"file": (filename, content, "text/csv")})
    assert response.status_code == 201, response.text
    return response.json()["session_id"]


def analysis_of(session_id: str) -> dict:
    response = client.get(f"/api/sessions/{session_id}/analysis")
    assert response.status_code == 200, response.text
    return response.json()


def sample(name: str) -> dict:
    path = SAMPLES_DIR / f"{name}.sample.csv"
    if not path.exists():
        pytest.skip(f"{name} not generated")
    return analysis_of(upload(path.read_bytes(), path.name))


# --- wording ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "currency", "indian", "expected"),
    [
        (5_723_456_789, "INR", True, "₹572 crore"),
        (1_050_000, "INR", True, "₹10.5 lakh"),
        (2_400, "INR", True, "₹2,400"),
        (2.68e12, None, False, "2.7 trillion"),
        (124_034, "USD", False, "$124,034"),
        (17.43, None, False, "17.43"),
    ],
)
def test_format_amount(value, currency, indian, expected):
    assert format_amount(value, currency, indian) == expected


def test_small_helpers():
    assert indian_digits(5_485_500) == "54,85,500"
    assert format_percent(0.123) == "12%"
    assert format_percent(0.045) == "4.5%"
    assert humanize_column("salary_in_usd") == "Salary (USD)"
    assert humanize_column("Max_Temperature_C") == "Max temperature (°C)"


# --- charts and insights on the samples ------------------------------------------------


def test_retail_charts_and_insights():
    result = sample("retail_sales")
    charts = {c["id"]: c for c in result["charts"]}
    assert list(charts) == ["trend", "breakdown", "group-trend", "breakdown-2"]

    trend = charts["trend"]
    assert trend["kind"] == "line"
    assert trend["title"] == "Revenue (INR) by month"
    assert trend["categories"][0] == "Jan 2019" and trend["categories"][-1] == "Dec 2025"
    assert trend["value_format"] == {
        "currency": "INR",
        "indian": True,
        "average": False,
        "percent": False,
    }

    # Every bar adds up to the whole: nothing is lost in "others".
    bars = charts["breakdown"]["series"][0]["values"]
    data = pd.read_csv(SAMPLES_DIR / "retail_sales.sample.csv")
    assert sum(bars) == pytest.approx(data["revenue_inr"].sum(), rel=1e-6)

    headlines = [card["headline"] for card in result["insights"]]
    # Only the biggest event (the 2020 lockdown) is repeated as a finding; the rest stay in
    # "Unusual days and months". The festive season and West's slump surface too.
    assert [h for h in headlines if "unusually" in h] == ["Apr – Jun 2020: unusually low"]
    assert "October and November run high year after year" in headlines
    assert "West fell behind in 2025" in headlines
    assert any(a["label"] == "Apr – Jun 2020" for a in result["anomalies"])
    assert len(result["insights"]) <= 5


def test_trend_matches_pandas():
    result = sample("retail_sales")
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    data = pd.read_csv(SAMPLES_DIR / "retail_sales.sample.csv", parse_dates=["date"])
    monthly = data.groupby(data["date"].dt.to_period("M"))["revenue_inr"].sum()
    assert trend["series"][0]["values"][0] == pytest.approx(monthly.iloc[0])
    assert trend["series"][0]["values"][-1] == pytest.approx(monthly.iloc[-1])


def test_hr_uses_averages():
    result = sample("hr_employees")
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    assert trend["title"].startswith("Average annual salary (INR)")
    assert trend["value_format"]["average"] is True
    assert not any("makes up" in card["headline"] for card in result["insights"])


def test_expenses_concentration():
    result = sample("business_expenses")
    headlines = [card["headline"] for card in result["insights"]]
    assert any(h.startswith("Salaries makes up") for h in headlines)


# --- edge cases ------------------------------------------------------------------------


def test_partial_last_month_is_left_out():
    # Twice a month for two years, then only the first days of the last month.
    days = [
        d for d in pd.date_range("2022-01-01", "2024-04-03", freq="D") if d.day in (1, 2, 3, 16)
    ]
    csv = "date,sales\n" + "\n".join(f"{d.date()},100" for d in days)
    trend = analysis_of(upload(csv.encode()))["charts"][0]
    assert trend["categories"][-1] == "Mar 2024"
    assert "Apr 2024 left out" in trend["note"]


def test_counts_rows_when_there_is_no_number():
    csv = "date,region\n" + "\n".join(
        f"2024-0{m}-1{d},{r}" for m in range(1, 7) for d in range(5) for r in ("North", "South")
    )
    result = analysis_of(upload(csv.encode()))
    assert result["charts"][0]["title"].startswith("Number of records by ")


def test_no_time_no_groups_still_answers():
    result = analysis_of(upload(b"a,b\n1,2\n3,4\n5,6\n7,8\n9,10\n11,12\n"))
    assert isinstance(result["charts"], list)
    assert isinstance(result["insights"], list)


def test_analysis_is_rebuilt_after_context_change():
    path = SAMPLES_DIR / "retail_sales.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    session_id = upload(path.read_bytes(), path.name)
    first = analysis_of(session_id)["charts"][0]["title"]
    client.put(f"/api/sessions/{session_id}/context", json={"primary_metric": "units_sold"})
    assert analysis_of(session_id)["charts"][0]["title"] == "Units sold by month"
    assert first == "Revenue (INR) by month"


def test_analysis_is_rebuilt_after_cleaning():
    path = SAMPLES_DIR / "business_expenses.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    session_id = upload(path.read_bytes(), path.name)
    before = analysis_of(session_id)["generated_at"]
    client.post(f"/api/sessions/{session_id}/clean/reset")
    assert analysis_of(session_id)["generated_at"] != before


# --- views: the user's choices ----------------------------------------------------------


def view(session_id: str, **params) -> dict:
    response = client.get(f"/api/sessions/{session_id}/analysis", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def retail_session() -> str:
    path = SAMPLES_DIR / "retail_sales.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    return upload(path.read_bytes(), path.name)


def test_controls_offer_sensible_methods():
    result = view(retail_session())
    measures = {m["id"]: m for m in result["controls"]["measures"]}
    recommended = {
        i: next(x["how"] for x in m["methods"] if x["recommended"]) for i, m in measures.items()
    }
    assert recommended["revenue_inr"] == "sum"
    assert recommended["unit_price_inr"] == "ratio"  # revenue ÷ units, not an average of prices
    assert recommended["__rows__"] == "count"
    # Adding up prices is never offered.
    assert "sum" not in [x["how"] for x in measures["unit_price_inr"]["methods"]]
    grains = {g["grain"]: g["available"] for g in result["controls"]["grains"]}
    assert grains["monthly"] and grains["yearly"]
    assert not grains["daily"]  # seven years of days is too many points
    assert result["view"] == {
        **result["controls"]["recommended"],
        "group": "category",
        "start": None,
        "end": None,
        "filters": [],
    }


def test_price_worked_out_from_totals():
    session_id = retail_session()
    result = view(session_id, measure="unit_price_inr", grain="yearly")
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    data = pd.read_csv(SAMPLES_DIR / "retail_sales.sample.csv", parse_dates=["date"])
    year = data[data["date"].dt.year == 2019]
    expected = year["revenue_inr"].sum() / year["units_sold"].sum()
    assert trend["categories"][0] == "2019"
    assert trend["series"][0]["values"][0] == pytest.approx(expected, rel=1e-4)


def test_filters_and_date_range():
    session_id = retail_session()
    result = view(
        session_id,
        start="2024-01-01",
        end="2024-12-31",
        filter="region=South",
        grain="quarterly",
    )
    data = pd.read_csv(SAMPLES_DIR / "retail_sales.sample.csv", parse_dates=["date"])
    part = data[(data["region"] == "South") & (data["date"].dt.year == 2024)]
    assert result["rows"] == len(part)
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    assert trend["categories"] == ["Q1 2024", "Q2 2024", "Q3 2024", "Q4 2024"]
    assert sum(trend["series"][0]["values"]) == pytest.approx(part["revenue_inr"].sum())
    assert result["view"]["filters"] == [{"column": "region", "value": "South"}]


def test_chosen_grouping_comes_first():
    result = view(retail_session(), group="region")
    breakdown = next(c for c in result["charts"] if c["id"] == "breakdown")
    assert breakdown["title"].endswith("by region")


def test_unavailable_choices_fall_back_with_a_note():
    result = view(retail_session(), grain="daily", how="latest")
    assert result["view"]["grain"] == "monthly"
    assert result["view"]["how"] == "sum"
    assert len(result["notes"]) == 2


def test_bad_choices_are_refused():
    session_id = retail_session()
    for params in ({"group": "nope"}, {"filter": "nope=1"}, {"start": "yesterday-ish"}):
        response = client.get(f"/api/sessions/{session_id}/analysis", params=params)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_VIEW"


def test_no_rows_left():
    result = view(retail_session(), start="2030-01-01")
    assert result["rows"] == 0 and result["charts"] == []
    assert "No rows match" in result["notes"][-1]


def test_balances_are_not_added_over_time():
    days = pd.date_range("2024-01-01", "2024-03-31", freq="D")
    lines = ["date,account,balance"]
    for i, day in enumerate(days):
        lines.append(f"{day.date()},Savings,{1000 + i}")
        lines.append(f"{day.date()},Current,{500 + i}")
    result = view(upload("\n".join(lines).encode()), grain="monthly")
    assert result["view"]["how"] == "latest"
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    # End of January: day 30 for both accounts, added together.
    assert trend["series"][0]["values"][0] == 1000 + 30 + 500 + 30


def test_rates_from_two_columns():
    days = pd.date_range("2024-01-01", "2024-06-30", freq="D")
    lines = ["date,campaign,impressions,clicks"]
    for i, day in enumerate(days):
        lines.append(f"{day.date()},{'AB'[i % 2]},{1000 + i},{50 + i % 7}")
    result = view(upload("\n".join(lines).encode()))
    ids = [m["id"] for m in result["controls"]["measures"]]
    assert "ratio:clicks/impressions" in ids
    rate = view(
        upload("\n".join(lines).encode()), measure="ratio:clicks/impressions", grain="monthly"
    )
    trend = next(c for c in rate["charts"] if c["id"] == "trend")
    assert trend["title"] == "Click-through rate by month"
    assert trend["value_format"]["percent"] is True
    assert 0 < trend["series"][0]["values"][0] < 0.1


def test_count_different_customers():
    lines = ["date,customer_id,amount"]
    for i in range(120):
        lines.append(f"2024-0{1 + i % 6}-1{i % 9},C{i % 15},{100 + i}")
    result = view(upload("\n".join(lines).encode()), measure="customer_id")
    assert result["view"]["how"] == "nunique"
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    assert trend["title"].startswith("Number of different customers")


def test_each_view_is_cached_separately():
    session_id = retail_session()
    first = view(session_id)["generated_at"]
    yearly = view(session_id, grain="yearly")["generated_at"]
    assert view(session_id)["generated_at"] == first
    assert view(session_id, grain="yearly")["generated_at"] == yearly
