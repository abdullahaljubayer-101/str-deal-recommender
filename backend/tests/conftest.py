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
