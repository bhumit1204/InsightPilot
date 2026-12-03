"""The evaluation set stays valid, and every ideal AI reply for it is accepted by the app.

The live score against a real model comes from `python -m scripts.eval_ai`.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from scripts.eval_ai import CASES, matches
from tests.test_interpret import FakeAI

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
ALL = json.loads(CASES.read_text(encoding="utf-8"))
KEYS = {"kind", "measure", "how", "show", "by", "filters", "start", "end", "question", "order"}


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)


@pytest.fixture(scope="module")
def controls():
    out = {}
    for name in {c["sample"] for c in ALL}:
        if not (SAMPLES_DIR / f"{name}.sample.csv").exists():
            pytest.skip("samples not generated")
    return out


def test_the_set_is_big_and_varied():
    assert len(ALL) >= 40
    kinds = {c["expect"]["kind"] for c in ALL}
    assert kinds == {"card", "question", "clarify", "unsupported"}
    for case in ALL:
        assert set(case["expect"]) <= KEYS, case


@pytest.mark.parametrize("case", [c for c in ALL if c["expect"]["kind"] == "card"],
                         ids=lambda c: c["text"])  # fmt: skip
def test_ideal_replies_give_the_expected_card(case, monkeypatch, controls):
    expect = case["expect"]
    reply = {"action": "card"}
    for key in ("measure", "how", "show", "by", "start", "end"):
        if key in expect:
            reply[key] = expect[key]
    if "filters" in expect:
        reply["filters"] = [{"value": f.partition("=")[2]} for f in expect["filters"]]
    if "by" in expect and "show" not in expect:
        reply["show"] = "bars"
    FakeAI(monkeypatch, reply)
    session_id = client.post(f"/api/samples/{case['sample']}/sessions").json()["session_id"]
    response = client.post(f"/api/sessions/{session_id}/interpret", json={"text": case["text"]})
    assert response.status_code == 200, response.text
    result = response.json()
    got = {"kind": result["kind"]}
    if result["tile"]:
        t = result["tile"]
        got |= {"measure": t["measure"], "how": t["how"], "show": t["show"],
                "by": t["by"] or t["split"], "filters": sorted(result["filters"]),
                "start": result["start"], "end": result["end"]}  # fmt: skip
    assert matches(expect, got) == [], result
