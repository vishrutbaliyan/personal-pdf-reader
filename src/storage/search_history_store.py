from __future__ import annotations

from src.config.paths import SEARCH_HISTORY_FILE_PATH
from src.storage.json_store import JsonStore


class SearchHistoryStore:
    """Persists recent search queries so users can reuse or delete them."""

    def __init__(self, json_store: JsonStore | None = None) -> None:
        self._json_store = json_store or JsonStore(
            SEARCH_HISTORY_FILE_PATH,
            {"queries": []},
        )

    def get_queries(self) -> list[str]:
        data = self._json_store.read()
        raw_queries = data.get("queries", [])
        if not isinstance(raw_queries, list):
            return []
        return [str(q).strip() for q in raw_queries if isinstance(q, str) and q.strip()]

    def save_queries(self, queries: list[str]) -> None:
        self._json_store.write({"queries": queries})
