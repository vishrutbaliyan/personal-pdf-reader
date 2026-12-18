from __future__ import annotations

from src.config.paths import LIBRARY_FILE_PATH
from src.storage.json_store import JsonStore


class LibraryStore:
    """Persists library documents and user folders."""

    def __init__(self, json_store: JsonStore | None = None) -> None:
        self._json_store = json_store or JsonStore(
            LIBRARY_FILE_PATH,
            {"items": [], "folders": []},
        )

    def get_items(self) -> list[dict]:
        data = self._json_store.read()
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            return []
        return [item for item in raw_items if isinstance(item, dict)]

    def get_folders(self) -> list[str]:
        data = self._json_store.read()
        raw_folders = data.get("folders", [])
        if not isinstance(raw_folders, list):
            return []
        return [str(folder).strip() for folder in raw_folders if str(folder).strip()]

    def save(self, items: list[dict], folders: list[str]) -> None:
        self._json_store.write(
            {
                "items": items,
                "folders": folders,
            }
        )
