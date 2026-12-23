from __future__ import annotations

from src.config.paths import CHAT_HISTORY_FILE_PATH
from src.models.chat_message import ChatMessage
from src.storage.json_store import JsonStore


class ChatHistoryStore:
    """Persists AI Help chat messages keyed by document_id."""

    def __init__(self, json_store: JsonStore | None = None) -> None:
        self._json_store = json_store or JsonStore(CHAT_HISTORY_FILE_PATH)

    def get_messages(self, document_id: str) -> list[ChatMessage]:
        data = self._json_store.read()
        return self._parse_messages(data, document_id)

    def add_message(self, message: ChatMessage) -> None:
        data = self._json_store.read()
        messages = self._parse_messages(data, message.document_id)
        messages.append(message)
        self._save_messages(data, message.document_id, messages)

    def delete_message(self, document_id: str, message_id: str) -> None:
        data = self._json_store.read()
        messages = [
            msg
            for msg in self._parse_messages(data, document_id)
            if msg.message_id != message_id
        ]
        self._save_messages(data, document_id, messages)

    def delete_document_history(self, document_id: str) -> None:
        data = self._json_store.read()
        if document_id in data:
            del data[document_id]
            self._json_store.write(data)

    def clear_all_history(self) -> None:
        self._json_store.write({})

    def _parse_messages(self, data: dict[str, object], document_id: str) -> list[ChatMessage]:
        raw_messages = data.get(document_id, [])
        if not isinstance(raw_messages, list):
            return []

        messages: list[ChatMessage] = []
        for raw_msg in raw_messages:
            if not isinstance(raw_msg, dict):
                continue
            try:
                msg = ChatMessage.from_dict(raw_msg)
            except (TypeError, ValueError):
                continue
            if msg.document_id == document_id and msg.message_id:
                messages.append(msg)
        return messages

    def _save_messages(
        self,
        data: dict[str, object],
        document_id: str,
        messages: list[ChatMessage],
    ) -> None:
        if messages:
            data[document_id] = [msg.to_dict() for msg in messages]
        else:
            data.pop(document_id, None)
        self._json_store.write(data)
