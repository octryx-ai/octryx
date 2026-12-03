import pytest
from app.services.items import ItemStore


@pytest.fixture
def store() -> ItemStore:
    return ItemStore()
