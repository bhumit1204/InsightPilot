import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.services import storage

client = TestClient(app)


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "storage_dir", tmp_path)
    monkeypatch.setattr(s, "session_ttl_hours", 24)
    return s


def upload() -> str:
    csv = b"date,amount\n2024-01-01,10\n2024-01-02,20\n2024-01-03,30\n"
    return client.post("/api/sessions", files={"file": ("a.csv", csv)}).json()["session_id"]


def age(session_id: str, hours: float) -> None:
    """Pretend the upload was made this many hours ago."""
    path = storage.session_dir(session_id) / "metadata.json"
    metadata = json.loads(path.read_text())
    metadata["created_at"] = (datetime.now(UTC) - timedelta(hours=hours)).isoformat()
    path.write_text(json.dumps(metadata))


def test_old_uploads_are_deleted():
    old, new = upload(), upload()
    age(old, 25)
    age(new, 23)
    assert storage.delete_expired() == 1
    assert not storage.session_dir(old).exists()
    assert storage.session_dir(new).exists()


def test_an_expired_upload_is_gone_even_before_the_cleanup_runs():
    session_id = upload()
    age(session_id, 30)
    response = client.get(f"/api/sessions/{session_id}")
    assert response.status_code == 404
    assert not storage.session_dir(session_id).exists()


def test_zero_keeps_uploads(settings, monkeypatch):
    monkeypatch.setattr(settings, "session_ttl_hours", 0)
    session_id = upload()
    age(session_id, 1000)
    assert storage.delete_expired() == 0
    assert client.get(f"/api/sessions/{session_id}").status_code == 200


def test_health_reports_the_version():
    health = client.get("/api/health").json()
    # "ai" depends on the .env of whoever runs the tests.
    assert health["status"] == "ok" and health["version"] == "2.2.0"
    assert isinstance(health["ai"], bool)
