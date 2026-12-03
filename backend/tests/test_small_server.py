import io

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.memory import give_back
from app.main import app

client = TestClient(app)


def test_too_many_rows_for_a_small_server(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "max_rows", 5)
    rows = "\n".join(f"2024-01-{d:02d},{d}" for d in range(1, 11))
    upload = {"file": ("ten.csv", io.BytesIO(f"date,sales\n{rows}\n".encode()), "text/csv")}
    response = client.post("/api/sessions", files=upload)
    assert response.status_code == 413
    error = response.json()["error"]
    assert error["code"] == "TOO_MANY_ROWS" and "up to 5" in error["message"]


def test_memory_is_handed_back_without_errors():
    give_back("/api/sessions/x/analysis")  # works on Linux, does nothing elsewhere
    give_back("/api/health")
