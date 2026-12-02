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
    session_id = client.post("/api/samples/retail_sales/sessions").json()["session_id"]
    return session_id, pd.read_csv(path, parse_dates=["date"])


def tile(session_id: str, t: dict, **dashboard) -> dict:
    response = client.post(f"/api/sessions/{session_id}/tiles", json={"tile": t, **dashboard})
    assert response.status_code == 200, response.text
    return response.json()


def test_starter_dashboard(retail):
    session_id, _ = retail
    saved = client.get(f"/api/sessions/{session_id}/dashboard").json()
    shows = [(t["show"], t["by"] or t["split"]) for t in saved["dashboard"]["tiles"]]
    assert shows == [
        ("number", None),
        ("number", None),
        ("line", None),
        ("bars", "category"),
        ("bars", "region"),
        ("lines", "category"),
    ]
    for t in saved["dashboard"]["tiles"]:
        result = tile(session_id, t)
        assert result["chart"] or result["number"]


def test_number_tile_compares_whole_years(retail):
    session_id, data = retail
    result = tile(session_id, {"id": "n", "show": "number", "measure": "revenue_inr"})
    totals = data.groupby(data["date"].dt.year)["revenue_inr"].sum()
    change = (totals[2025] - totals[2024]) / totals[2024]
    assert result["number"]["label"] == "Revenue (INR) in 2025"
    assert result["number"]["change"] == f"up {round(change * 100, 1)}% on 2024"


def test_dashboard_filters_apply_to_tiles(retail):
    session_id, data = retail
    t = {"id": "b", "show": "bars", "measure": "revenue_inr", "by": "category"}
    south = tile(session_id, t, filters=["region=South"], start="2025-01-01", end="2025-12-31")
    part = data[(data["region"] == "South") & (data["date"].dt.year == 2025)]
    assert sum(south["chart"]["series"][0]["values"]) == pytest.approx(part["revenue_inr"].sum())


def test_save_load_and_reset(retail):
    session_id, _ = retail
    layout = {
        "version": 1,
        "tiles": [
            {"id": "a", "show": "bars", "measure": "revenue_inr", "by": "region", "w": 12},
            {"id": "b", "show": "bars", "measure": "profit", "by": "region"},  # not in this file
        ],
        "filters": ["region=South", "store=Pune"],
    }
    saved = client.put(f"/api/sessions/{session_id}/dashboard", json=layout).json()
    assert [t["id"] for t in saved["dashboard"]["tiles"]] == ["a"]
    assert saved["dashboard"]["filters"] == ["region=South"]
    assert len(saved["notes"]) == 2
    kept = client.get(f"/api/sessions/{session_id}/dashboard").json()["dashboard"]
    assert kept["tiles"][0]["w"] == 12
    fresh = client.delete(f"/api/sessions/{session_id}/dashboard").json()["dashboard"]
    assert len(fresh["tiles"]) == 6


def test_bad_tiles_are_refused(retail):
    session_id, _ = retail
    for bad in (
        {"id": "x", "show": "bars"},
        {"id": "x", "show": "bars", "by": "nope"},
        {"id": "x", "show": "lines"},
    ):
        response = client.post(f"/api/sessions/{session_id}/tiles", json={"tile": bad})
        assert response.status_code == 400
    response = client.post(
        f"/api/sessions/{session_id}/tiles", json={"tile": {"id": "bad id!", "show": "line"}}
    )
    assert response.status_code == 422


def test_lines_tile_explains_a_filter_on_its_own_column(retail):
    session_id, _ = retail
    result = tile(
        session_id,
        {"id": "l", "show": "lines", "measure": "revenue_inr", "split": "category"},
        filters=["category=Electronics"],
    )
    assert result["chart"] is None
    assert "filter leaves one category" in result["message"]
