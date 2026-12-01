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
