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
    assert trend["value_format"] == {"currency": "INR", "indian": True, "average": False}

    # Every bar adds up to the whole: nothing is lost in "others".
    bars = charts["breakdown"]["series"][0]["values"]
    data = pd.read_csv(SAMPLES_DIR / "retail_sales.sample.csv")
    assert sum(bars) == pytest.approx(data["revenue_inr"].sum(), rel=1e-6)

    headlines = [card["headline"] for card in result["insights"]]
    # The planted lockdown dip is found, as an unusually low month in spring 2020.
    assert any("2020 was unusually low" in h for h in headlines)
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
