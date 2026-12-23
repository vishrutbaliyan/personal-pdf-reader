from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChatMessage:
    message_id: str
    document_id: str
    role: str
    content: str
    created_at: str
    context_label: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "ChatMessage":
        role = str(data.get("role", "user")).strip().lower()
        if role not in ("user", "assistant"):
            role = "user"
        return cls(
            message_id=str(data.get("message_id", "")),
            document_id=str(data.get("document_id", "")),
            role=role,
            content=str(data.get("content", "")),
            created_at=str(data.get("created_at", "")),
            context_label=str(data.get("context_label", "") or ""),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "message_id": self.message_id,
            "document_id": self.document_id,
            "role": self.role,
            "content": self.content,
            "created_at": self.created_at,
            "context_label": self.context_label,
        }
