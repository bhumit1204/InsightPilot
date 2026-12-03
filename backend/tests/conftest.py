import pytest

from app.core import ai_quota
from app.core.config import get_settings


@pytest.fixture(autouse=True)
def small_test_files(monkeypatch):
    """Most tests use tiny files on purpose; the row minimum has its own tests."""
    monkeypatch.setattr(get_settings(), "min_rows", 1)
    ai_quota.reset()
