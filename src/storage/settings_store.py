from __future__ import annotations

from typing import Any

from src.config.paths import SETTINGS_FILE_PATH
from src.storage.json_store import JsonStore


class SettingsStore:
    """Persists UI preferences like theme and Drive view mode."""

    def __init__(self, json_store: JsonStore | None = None) -> None:
        self._json_store = json_store or JsonStore(
            SETTINGS_FILE_PATH,
            {"theme": "light", "view_mode": "grid", "sort_by": "recent"},
        )

    def get(self, key: str, default: Any = None) -> Any:
        return self._json_store.read().get(key, default)

    def set(self, key: str, value: Any) -> None:
        data = self._json_store.read()
        data[key] = value
        self._json_store.write(data)
