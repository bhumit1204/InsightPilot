from pathlib import Path

import numpy as np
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


def shop(days: int = 140, sunday_dip: bool = False) -> pd.DataFrame:
    """Steady daily sales: 3 regions, 8 orders each a day."""
    rng = np.random.default_rng(7)
    rows = []
    for day in pd.date_range("2023-01-02", periods=days, freq="D"):
        for region in ("North", "South", "East"):
            for _ in range(8):
                amount = rng.normal(1000, 80)
                if sunday_dip and day.day_of_week == 6:
                    amount *= 0.4
                rows.append({"date": day.date(), "region": region, "amount": round(amount, 2)})
    frame = pd.DataFrame(rows)
    frame.insert(0, "order_id", [f"O{i:06d}" for i in range(len(frame))])
    return frame


def analyse(frame: pd.DataFrame) -> dict:
    csv = frame.to_csv(index=False).encode()
    session_id = client.post("/api/sessions", files={"file": ("shop.csv", csv)}).json()[
        "session_id"
    ]
    result = client.get(f"/api/sessions/{session_id}/analysis").json()
    result["session_id"] = session_id
    return result


def only(result: dict) -> dict:
    assert len(result["anomalies"]) == 1, [a["headline"] for a in result["anomalies"]]
    return result["anomalies"][0]


def kinds(anomaly: dict) -> set[str]:
    return {c["kind"] for c in anomaly["checks"]}


def test_steady_data_has_nothing_unusual():
    assert analyse(shop())["anomalies"] == []


def test_quiet_sundays_are_normal():
    assert analyse(shop(sunday_dip=True))["anomalies"] == []


def test_missing_data_is_flagged():
    frame = shop()
    day = pd.Timestamp("2023-03-15").date()
    keep = (frame["date"] != day) | (frame.index % 6 == 0)  # most rows of that day lost
    anomaly = only(analyse(frame[keep]))
    assert anomaly["label"] == "Wed 15 Mar 2023"
    assert anomaly["direction"] == "down"
    assert anomaly["verdict"] == "data_problem"
    assert "gap" in kinds(anomaly)


def test_data_added_twice_is_flagged():
    frame = shop()
    day = frame[frame["date"] == pd.Timestamp("2023-03-15").date()].copy()
    day["order_id"] = [f"X{i}" for i in range(len(day))]  # new IDs, same records
    anomaly = only(analyse(pd.concat([frame, day, day.assign(order_id=day["order_id"] + "b")])))
    assert anomaly["direction"] == "up"
    assert anomaly["verdict"] == "data_problem"
    assert "duplicates" in kinds(anomaly)


def test_a_typo_is_flagged():
    frame = shop()
    frame.loc[500, "amount"] = frame.loc[500, "amount"] * 100  # extra zeros
    anomaly = only(analyse(frame))
    assert anomaly["direction"] == "up"
    check = next(c for c in anomaly["checks"] if c["kind"] == "outlier_row")
    assert frame.loc[500, "order_id"] in check["text"]


def test_one_region_causing_it():
    frame = shop()
    north = (frame["date"] == pd.Timestamp("2023-03-15").date()) & (frame["region"] == "North")
    frame.loc[north, "amount"] *= 4
    anomaly = only(analyse(frame))
    assert anomaly["verdict"] == "likely_real"
    assert any(c["kind"] == "concentrated" and "North" in c["text"] for c in anomaly["checks"])


def test_retail_sample_finds_festivals_and_lockdown():
    path = SAMPLES_DIR / "retail_sales.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    session_id = client.post("/api/sessions", files={"file": (path.name, path.read_bytes())})
    result = client.get(f"/api/sessions/{session_id.json()['session_id']}/analysis").json()
    labels = {a["label"]: a for a in result["anomalies"]}
    lockdown = labels["Apr – Jun 2020"]
    assert lockdown["direction"] == "down" and "widespread" in kinds(lockdown)
    festivals = [a for a in result["anomalies"] if "Diwali" in str(a["checks"])]
    assert festivals and all(a["direction"] == "up" for a in festivals)
    trend = next(c for c in result["charts"] if c["id"] == "trend")
    assert {"category": "May 2020", "label": "Unusually low", "direction": "down"} in trend["marks"]
    for anomaly in result["anomalies"]:
        if anomaly["why"]:
            response = client.post(
                f"/api/sessions/{session_id.json()['session_id']}/ask", json=anomaly["why"]
            )
            assert response.status_code == 200
