"""Loads the reviewed item bank from content/items/*.yaml. Later: backed by the `items` table."""
from functools import lru_cache
from pathlib import Path

import yaml

from app.content.schema import Item
from app.core.config import get_settings


class ItemRepository:
    def __init__(self, items: dict[str, Item]):
        self._items = items

    @classmethod
    def from_dir(cls, path: Path) -> "ItemRepository":
        items: dict[str, Item] = {}
        for f in sorted(Path(path).glob("*.yaml")):
            doc = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            for raw in doc.get("items", []):
                raw.setdefault("unit", doc.get("unit", ""))
                item = Item(**raw)
                items[item.id] = item
        return cls(items)

    def get(self, item_id: str) -> Item | None:
        return self._items.get(item_id)

    def add(self, item: Item) -> None:
        self._items[item.id] = item

    def all(self) -> list[Item]:
        return [i for i in self._items.values() if not i.off_bank]

    def by_objective(self, objective_id: str) -> list[Item]:
        return [i for i in self.all() if i.objective_id == objective_id]


@lru_cache
def get_item_repository() -> ItemRepository:
    return ItemRepository.from_dir(get_settings().content_dir)
