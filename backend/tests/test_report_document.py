import base64
import io
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.main import app

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)


@pytest.fixture
def session_id():
    if not (SAMPLES_DIR / "retail_sales.sample.csv").exists():
        pytest.skip("samples not generated")
    return client.post("/api/samples/retail_sales/sessions").json()["session_id"]


def logo() -> str:
    buffer = io.BytesIO()
    Image.new("RGB", (120, 40), "#1f5fa8").save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def pdf_text(content: bytes) -> str:
    try:
        return subprocess.run(
            ["pdftotext", "-", "-"], input=content, capture_output=True, check=True
        ).stdout.decode()
    except FileNotFoundError:
        pytest.skip("pdftotext not installed")


def test_starter_report(session_id):
    document = client.get(f"/api/sessions/{session_id}/report-document").json()
    assert document["cover"]["title"] == "Retail sales, India"
    kinds = [node["type"] for node in document["doc"]["content"]]
    assert kinds[:2] == ["heading", "paragraph"]
    assert kinds.count("chart") == 2
    assert "bulletList" in kinds


def test_edits_are_kept_and_printed(session_id):
    document = client.get(f"/api/sessions/{session_id}/report-document").json()
    document["cover"].update(organisation="Acme Retail", prepared_by="Bhumit", logo=logo())
    document["doc"]["content"] = [
        {"type": "heading", "attrs": {"level": 1}, "content": [{"type": "text", "text": "Plan"}]},
        {
            "type": "paragraph",
            "attrs": {"textAlign": "center"},
            "content": [
                {"type": "text", "text": "Grow "},
                {"type": "text", "text": "South", "marks": [{"type": "bold"}, {"type": "italic"}]},
                {"type": "text", "text": " <script>x</script> & more"},
            ],
        },
        {
            "type": "orderedList",
            "content": [
                {"type": "listItem", "content": [{"type": "paragraph", "content": [
                    {"type": "text", "text": "First step"}]}]},
            ],
        },
        {"type": "pageBreak"},
        document["doc"]["content"][-1],
        {"type": "somethingUnknown", "content": [{"type": "text", "text": "hidden"}]},
        {"type": "chart", "attrs": {"spec": {"not": "a chart"}}},
    ]  # fmt: skip
    saved = client.put(f"/api/sessions/{session_id}/report-document", json=document)
    assert saved.status_code == 200
    again = client.get(f"/api/sessions/{session_id}/report-document").json()
    assert again["cover"]["organisation"] == "Acme Retail"

    response = client.post(f"/api/sessions/{session_id}/report-document/pdf", json=again)
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    assert "Retail sales, India - retail_sales.sample.pdf" in response.headers[
        "content-disposition"
    ].replace("%20", " ").replace("%2C", ",")
    text = pdf_text(response.content)
    for words in ("ACME RETAIL", "Bhumit", "Plan", "Grow South <script>x</script> & more",
                  "First step"):  # fmt: skip
        assert words in text
    assert "hidden" not in text


def test_a_chart_from_an_answer_prints(session_id):
    answer = client.post(
        f"/api/sessions/{session_id}/ask", json={"kind": "why", "before": "2024", "after": "2025"}
    ).json()
    document = {
        "cover": {"title": "Why"},
        "doc": {"type": "doc", "content": [{"type": "chart", "attrs": {"spec": answer["chart"]}}]},
    }
    response = client.post(f"/api/sessions/{session_id}/report-document/pdf", json=document)
    assert response.status_code == 200
    assert "What changed total revenue" in pdf_text(response.content)


def test_reset_and_bad_documents(session_id):
    client.put(
        f"/api/sessions/{session_id}/report-document",
        json={"cover": {"title": "Mine"}, "doc": {"type": "doc", "content": []}},
    )
    fresh = client.delete(f"/api/sessions/{session_id}/report-document").json()
    assert fresh["cover"]["title"] == "Retail sales, India"
    for bad in (
        {"doc": {"type": "notadoc"}},
        {"cover": {"logo": "data:text/html;base64,PGI+"}, "doc": {"type": "doc"}},
    ):
        response = client.put(f"/api/sessions/{session_id}/report-document", json=bad)
        assert response.status_code == 422
