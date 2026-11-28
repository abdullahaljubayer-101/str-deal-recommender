from datetime import date
from pathlib import Path

import pytest

from app.repository import JsonRepository

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TODAY = date(2026, 11, 28)


@pytest.fixture
def repo():
    return JsonRepository(DATA_DIR)


@pytest.fixture
def snap(repo):
    return repo.snapshot()


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Tests never call a real LLM API, even if a key is in the environment."""
    for k in ("LLM_PROVIDER", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
