from app.services import items
from app.services.items import create_item, get_item


def _make(name: str) -> dict:
    return create_item(name)


def test_create_and_read() -> None:
    item = _make("A  b")
    assert get_item(item["id"]) == item


def test_store_saves(store) -> None:
    assert store.save({"name": "x"})["name"] == "x"


class TestReset:
    def test_reset(self) -> None:
        items.reset()
        assert items.get_item(1) is None
