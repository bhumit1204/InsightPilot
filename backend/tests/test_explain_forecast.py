import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from tests.test_interpret import FakeAI

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)


def start(name: str) -> str:
    if not (SAMPLES_DIR / f"{name}.sample.csv").exists():
        pytest.skip("samples not generated")
    return client.post(f"/api/samples/{name}/sessions").json()["session_id"]


FACTS = {
    "title": "Revenue (INR) on 13 Jan 2024 was ₹31 lakh, 25% above usual.",
    "lines": [
        "Electronics: ₹24.6 lakh against ₹18.8 lakh usually (+₹5.8 lakh)",
        "Apparel: ₹4.5 lakh against ₹4.4 lakh usually (+₹6,242)",
        "Other Saturdays in 1–12 Jan 2024: ₹29.9 lakh a day.",
    ],
}


def test_explanations_hide_names_and_put_them_back(monkeypatch):
    ai = FakeAI(monkeypatch, {
        "summary": "Sales were 25% above usual. Most of the rise came from [A], up ₹5.8 lakh.",
        "next_step": "Check what [A] sold that day.",
    })  # fmt: skip
    session_id = start("retail_sales")
    result = client.post(f"/api/sessions/{session_id}/explain", json=FACTS).json()
    assert result["checked"] is True
    assert result["text"].endswith("came from Electronics, up ₹5.8 lakh.")
    assert result["next_step"] == "Check what Electronics sold that day."
    assert "Electronics" not in result["sent"] and "[A]" in result["sent"]
    assert result["hidden"] == 2  # Electronics and Apparel
    sent = json.dumps(ai.sent, ensure_ascii=False)
    assert "Electronics" not in sent and "Apparel" not in sent and "₹24.6 lakh" in sent


def test_made_up_numbers_are_refused(monkeypatch):
    FakeAI(monkeypatch, {"summary": "Sales jumped 40% because of [A]."})
    session_id = start("retail_sales")
    result = client.post(f"/api/sessions/{session_id}/explain", json=FACTS).json()
    assert result["checked"] is False and result["text"] == FACTS["title"]
    assert "not in your data" in result["note"]


def test_related_headlines(monkeypatch):
    FakeAI(monkeypatch, {"related": [
        {"index": 1, "reason": "A sale on [A] may have lifted orders."},
        {"index": 9, "reason": "out of range"}, {"index": 1, "reason": "twice"},
    ]})  # fmt: skip
    session_id = start("retail_sales")
    body = {
        "about": "Revenue on 13 Jan 2024 was 25% above usual, mostly Electronics.",
        "headlines": [{"title": "Cricket final today"}, {"title": "Big phone sale this week"}],
    }
    result = client.post(f"/api/sessions/{session_id}/news/related", json=body).json()
    assert result["related"] == [
        {"index": 1, "reason": "A sale on Electronics may have lifted orders."}
    ]
    assert "Electronics" not in result["sent"] and "Big phone sale" in result["sent"]


def test_forecast_for_monthly_sales():
    session_id = start("retail_sales")
    result = client.get(f"/api/sessions/{session_id}/forecast").json()
    assert result["reliability"] in ("good", "rough")
    chart = result["chart"]
    names = [s["name"] for s in chart["series"]]
    assert names == ["What happened", "Likely", "Low end", "High end"]
    happened, likely, low, high = (s["values"] for s in chart["series"])
    assert len(chart["categories"]) == 24 + 6
    assert happened[-6:] == [None] * 6 and likely[-7] == happened[-7]  # joined at the last point
    assert all(
        lo <= mid <= hi for lo, mid, hi in zip(low[-6:], likely[-6:], high[-6:], strict=True)
    )
    assert "Tested on the last 6 months" in result["detail"]


def test_forecast_needs_dates_and_history():
    session_id = start("retail_sales")
    short = client.get(
        f"/api/sessions/{session_id}/forecast?start=2025-06-01&end=2025-09-30"
    ).json()
    assert short["reliability"] == "none" and short["chart"] is None
