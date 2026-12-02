from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)


@pytest.fixture
def retail():
    path = SAMPLES_DIR / "retail_sales.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    response = client.post("/api/sessions", files={"file": (path.name, path.read_bytes())})
    data = pd.read_csv(path, parse_dates=["date"])
    return response.json()["session_id"], data


def ask(session_id: str, **question) -> dict:
    response = client.post(f"/api/sessions/{session_id}/ask", json=question)
    assert response.status_code == 200, response.text
    return response.json()


def test_suggestions_all_answer(retail):
    session_id, _ = retail
    options = client.get(f"/api/sessions/{session_id}/questions").json()
    assert options["period_noun"] == "year"
    assert options["periods"][-1] == {"key": "2025", "label": "2025"}
    kinds = [s["question"]["kind"] for s in options["suggestions"]]
    assert {"top", "growth", "compare", "peak"} <= set(kinds)
    for suggestion in options["suggestions"]:
        answer = ask(session_id, **suggestion["question"])
        assert answer["text"] == suggestion["label"]
        assert answer["headline"].endswith(".")
        for follow in answer["follow_ups"]:
            ask(session_id, **follow["question"])  # every follow-up can be answered too


def test_top_matches_pandas(retail):
    session_id, data = retail
    answer = ask(session_id, kind="top", group="region", period="2025")
    year = data[data["date"].dt.year == 2025]
    totals = year.groupby("region")["revenue_inr"].sum().sort_values()
    assert answer["text"] == "Which region has the most revenue (INR) in 2025?"
    assert answer["headline"].startswith(f"{totals.index[-1]} has the most revenue (INR) in 2025")
    least = ask(session_id, kind="top", group="region", period="2025", order="least")
    assert least["headline"].startswith(f"{totals.index[0]} has the least")


def test_growth_matches_pandas(retail):
    session_id, data = retail
    answer = ask(session_id, kind="growth", group="category", before="2023", after="2025")
    by_year = data.groupby([data["date"].dt.year, "category"])["revenue_inr"].sum().unstack()
    change = (by_year.loc[2025] - by_year.loc[2023]) / by_year.loc[2023]
    assert answer["headline"].startswith(f"{change.idxmax()} grew the most from 2023 to 2025")
    values = answer["chart"]["series"][0]["values"]
    assert values[0] == pytest.approx(change.max(), rel=1e-3)
    assert answer["chart"]["value_format"]["percent"] is True


def test_compare_periods(retail):
    session_id, data = retail
    answer = ask(session_id, kind="compare", before="2024", after="2025")
    totals = data.groupby(data["date"].dt.year)["revenue_inr"].sum()
    change = (totals[2025] - totals[2024]) / totals[2024]
    assert f"up {round(change * 100, 1)}%" in answer["headline"]
    chart = answer["chart"]
    assert chart["categories"][0] == "Jan" and len(chart["categories"]) == 12
    assert [s["name"] for s in chart["series"]] == ["2024", "2025"]


def test_compare_for_one_group(retail):
    session_id, data = retail
    answer = ask(session_id, kind="compare", filters=["region=South"])
    south = data[data["region"] == "South"]
    total = south[south["date"].dt.year == 2025]["revenue_inr"].sum()
    assert answer["text"] == "How did 2025 compare with 2024 for South?"
    assert answer["headline"].startswith("Revenue (INR) for South was ₹")
    assert total > 0


def test_peak(retail):
    session_id, _ = retail
    low = ask(session_id, kind="peak", order="least")
    assert low["headline"].startswith("Revenue (INR) was lowest in May 2020")


def test_bad_questions_are_refused(retail):
    session_id, _ = retail
    for question in (
        {"kind": "top", "group": "nope"},
        {"kind": "growth", "before": "1999", "after": "2025"},
        {"kind": "compare", "before": "2025", "after": "2025"},
        {"kind": "top", "filters": ["region=Nowhere"]},
    ):
        response = client.post(f"/api/sessions/{session_id}/ask", json=question)
        assert response.status_code == 400, question
        assert response.json()["error"]["code"] == "INVALID_QUESTION"


def test_data_without_dates():
    csv = "team,points\n" + "\n".join(f"{'ABC'[i % 3]},{i}" for i in range(30))
    session_id = client.post("/api/sessions", files={"file": ("t.csv", csv.encode())}).json()[
        "session_id"
    ]
    options = client.get(f"/api/sessions/{session_id}/questions").json()
    assert [s["question"]["kind"] for s in options["suggestions"]] == ["top"]
    assert options["periods"] == []
    response = client.post(f"/api/sessions/{session_id}/ask", json={"kind": "peak"})
    assert response.status_code == 400


# --- why did it change ----------------------------------------------------------------


def _waterfall_adds_up(chart: dict) -> None:
    values = chart["series"][0]["values"]
    assert chart["kind"] == "waterfall"
    assert values[0] + sum(values[1:-1]) == pytest.approx(values[-1], rel=1e-6)


def test_why_total_changed(retail):
    session_id, data = retail
    answer = ask(session_id, kind="why", before="2024", after="2025")
    totals = data.groupby(data["date"].dt.year)["revenue_inr"].sum()
    assert answer["text"] == "Why did total revenue (INR) change from 2024 to 2025?"
    assert answer["headline"].startswith("Revenue (INR) rose by ₹4 crore")
    chart = answer["chart"]
    _waterfall_adds_up(chart)
    assert chart["series"][0]["values"][0] == pytest.approx(totals[2024])
    by_category = data.groupby([data["date"].dt.year, "category"])["revenue_inr"].sum().unstack()
    lead = (by_category.loc[2025] - by_category.loc[2024]).idxmax()
    assert answer["detail"].startswith(f"{lead} added the most")
    # Volume and price add up to the whole change.
    assert any(p.startswith("More units sold") for p in answer["points"])
    assert any("per unit" in p for p in answer["points"])


def test_why_a_month(retail):
    session_id, _ = retail
    answer = ask(session_id, kind="why", before="2019-05", after="2020-05", grain="monthly")
    assert answer["text"] == "Why did total revenue (INR) change from May 2019 to May 2020?"
    assert "fell" in answer["headline"]
    _waterfall_adds_up(answer["chart"])
    for follow in answer["follow_ups"]:
        assert follow["question"]["grain"] == "monthly"
        ask(session_id, **follow["question"])


def test_why_average_separates_mix():
    path = SAMPLES_DIR / "hr_employees.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    session_id = client.post("/api/sessions", files={"file": (path.name, path.read_bytes())})
    answer = ask(session_id.json()["session_id"], kind="why", before="2024", after="2025")
    _waterfall_adds_up(answer["chart"])
    assert "Change in mix" in answer["chart"]["categories"]
    assert any(p.startswith("Changes within each department") for p in answer["points"])


def test_insight_why_questions_answer(retail):
    session_id, _ = retail
    insights = client.get(f"/api/sessions/{session_id}/analysis").json()["insights"]
    whys = [card["why"] for card in insights if card.get("why")]
    assert whys, "change insights should offer a Why?"
    for why in whys:
        _waterfall_adds_up(ask(session_id, **why)["chart"])


def test_why_refuses_medians(retail):
    session_id, _ = retail
    response = client.post(
        f"/api/sessions/{session_id}/ask",
        json={"kind": "why", "measure": "revenue_inr", "how": "median"},
    )
    assert response.status_code == 400
    assert "totals, counts and averages" in response.json()["error"]["message"]


# --- taps on a chart: the axis tells what a point or bar stands for -----------------------


def test_chart_axes_describe_each_category(retail):
    session_id, _ = retail
    charts = {
        c["id"]: c for c in client.get(f"/api/sessions/{session_id}/analysis").json()["charts"]
    }
    trend = charts["trend"]
    axis = trend["axis"]
    assert axis["kind"] == "time" and axis["grain"] == "monthly"
    assert len(axis["keys"]) == len(trend["categories"])
    assert (axis["keys"][0], axis["starts"][0], axis["ends"][0]) == (
        "2019-01",
        "2019-01-01",
        "2019-01-31",
    )
    bars = charts["breakdown"]["axis"]
    assert bars["kind"] == "group" and bars["column"] == "category"
    assert charts["group-trend"]["series_column"] == "category"


def test_questions_from_a_tapped_point(retail):
    session_id, _ = retail
    trend = client.get(f"/api/sessions/{session_id}/analysis").json()["charts"][0]
    keys = trend["axis"]["keys"]
    may = keys.index("2020-05")
    why = ask(session_id, kind="why", before=keys[may - 1], after=keys[may], grain="monthly")
    assert why["text"] == "Why did total revenue (INR) change from Apr 2020 to May 2020?"
    last_year = ask(session_id, kind="compare", before="2019-05", after="2020-05", grain="monthly")
    assert last_year["headline"].startswith("Revenue (INR) was")
    assert last_year["chart"]["categories"][0] == "Day 1"


def test_questions_about_a_tapped_bar(retail):
    session_id, _ = retail
    answer = ask(session_id, kind="top", group="region", filters=["category=Electronics"])
    assert answer["text"] == "Which region has the most revenue (INR) for Electronics?"
