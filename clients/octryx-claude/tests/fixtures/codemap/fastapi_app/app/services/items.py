import requests

from app.legacy_text import *  # noqa: F403
from app.missing import fallback_name
from app.text import *  # noqa: F403

ITEMS: dict[int, dict] = {}


def create_item(name: str) -> dict:
    item = {"id": len(ITEMS) + 1, "name": normalize_name(name), "slug": slugify(name)}  # noqa: F405
    ITEMS[item["id"]] = item
    return item


def get_item(item_id: int) -> dict | None:
    return ITEMS.get(item_id)


def reset() -> int:
    count = len(ITEMS)
    ITEMS.clear()
    return count


def remote_name(url: str) -> str:
    return requests.get(url).text or fallback_name()


class ItemStore:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def save(self, item: dict) -> dict:
        self._validate(item)
        self.saved.append(item)
        return item

    def _validate(self, item: dict) -> None:
        if not item.get("name"):
            raise ValueError("an item needs a name")


class AuditedStore(ItemStore):
    def save(self, item: dict) -> dict:
        self._validate(item)
        return create_item(item["name"])
