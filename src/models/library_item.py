from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LibraryItem:
    document_id: str
    file_path: str
    title: str
    file_format: str = "PDF"
    folder: str = ""
    starred: bool = False
    added_at: str = ""
    file_size_bytes: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "LibraryItem":
        return cls(
            document_id=str(data.get("document_id", "")),
            file_path=str(data.get("file_path", "")),
            title=str(data.get("title", "")),
            file_format=str(data.get("file_format", "PDF") or "PDF"),
            folder=str(data.get("folder", "") or ""),
            starred=bool(data.get("starred", False)),
            added_at=str(data.get("added_at", "")),
            file_size_bytes=int(data.get("file_size_bytes", 0) or 0),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "document_id": self.document_id,
            "file_path": self.file_path,
            "title": self.title,
            "file_format": self.file_format,
            "folder": self.folder,
            "starred": self.starred,
            "added_at": self.added_at,
            "file_size_bytes": self.file_size_bytes,
        }
