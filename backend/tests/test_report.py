from pathlib import Path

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
def session_id():
    path = SAMPLES_DIR / "retail_sales.sample.csv"
    if not path.exists():
        pytest.skip("samples not generated")
    return client.post("/api/sessions", files={"file": (path.name, path.read_bytes())}).json()[
        "session_id"
    ]


def test_report_is_a_pdf(session_id):
    response = client.get(f"/api/sessions/{session_id}/report.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert (
        "InsightPilot%20report%20-%20retail_sales.sample.pdf"
        in (response.headers["content-disposition"])
    )
    assert response.content.startswith(b"%PDF")
    assert len(response.content) > 50_000  # text and four chart images


def test_report_follows_the_view(session_id):
    whole = client.get(f"/api/sessions/{session_id}/report.pdf").content
    narrow = client.get(
        f"/api/sessions/{session_id}/report.pdf",
        params={"filter": "region=South", "grain": "yearly"},
    )
    assert narrow.status_code == 200 and narrow.content != whole


def test_report_with_nothing_to_chart():
    csv = b"name,city\nA,Pune\nB,Delhi\nC,Pune\n"
    session_id = client.post("/api/sessions", files={"file": ("t.csv", csv)}).json()["session_id"]
    response = client.get(f"/api/sessions/{session_id}/report.pdf")
    assert response.status_code == 200 and response.content.startswith(b"%PDF")


def test_report_for_a_missing_session():
    response = client.get(f"/api/sessions/{'0' * 32}/report.pdf")
    assert response.status_code == 404
