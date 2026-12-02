import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def retail_page():
    return load("retail_page.json")


@pytest.fixture
def venue_static():
    return load("venue_static.json")


@pytest.fixture
def assortment():
    return load("assortment.json")


@pytest.fixture
def assortment_category():
    return load("assortment_category.json")
