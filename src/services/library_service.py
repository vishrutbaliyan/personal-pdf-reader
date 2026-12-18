from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from src.config.app_config import SUPPORTED_EXTENSIONS
from src.models.library_item import LibraryItem
from src.models.pdf_document import PdfDocument
from src.services.pdf_service import PdfService
from src.storage.library_store import LibraryStore
from src.utils.document_id import build_document_id
from src.utils.file_utils import is_supported_document
from src.utils.time_utils import current_timestamp


class LibraryService:
    """Manages the Drive-style document library, folders, stars, and filtering."""

    def __init__(
        self,
        library_store: LibraryStore | None = None,
        pdf_service: PdfService | None = None,
    ) -> None:
        self._library_store = library_store or LibraryStore()
        self._pdf_service = pdf_service or PdfService()

    def get_all_items(self) -> list[LibraryItem]:
        items: list[LibraryItem] = []
        for raw_item in self._library_store.get_items():
            try:
                item = LibraryItem.from_dict(raw_item)
            except (TypeError, ValueError):
                continue
            if item.document_id and item.file_path:
                items.append(item)
        return items

    def get_folders(self) -> list[str]:
        folders = set(self._library_store.get_folders())
        for item in self.get_all_items():
            if item.folder:
                folders.add(item.folder)
        return sorted(folders, key=str.lower)

    def get_items(
        self,
        *,
        folder: str | None = None,
        starred_only: bool = False,
        search_query: str = "",
    ) -> list[LibraryItem]:
        items = self.get_all_items()
        if folder is not None:
            items = [item for item in items if item.folder == folder]
        if starred_only:
            items = [item for item in items if item.starred]

        cleaned_query = search_query.strip().lower()
        if cleaned_query:
            items = [
                item
                for item in items
                if cleaned_query in item.title.lower()
                or cleaned_query in item.file_format.lower()
                or cleaned_query in item.folder.lower()
                or cleaned_query in Path(item.file_path).name.lower()
            ]
        return items

    def ensure_document_in_library(self, document: PdfDocument, folder: str = "") -> LibraryItem:
        items = self.get_all_items()
        for index, existing in enumerate(items):
            if existing.document_id == document.document_id:
                updated = replace(
                    existing,
                    title=document.title,
                    file_format=document.file_format,
                    file_size_bytes=document.file_size_bytes or existing.file_size_bytes,
                )
                items[index] = updated
                self._save(items)
                return updated

        new_item = LibraryItem(
            document_id=document.document_id,
            file_path=str(document.file_path),
            title=document.title,
            file_format=document.file_format,
            folder=folder.strip(),
            starred=False,
            added_at=current_timestamp(),
            file_size_bytes=document.file_size_bytes,
        )
        items.insert(0, new_item)
        self._save(items, extra_folder=new_item.folder)
        return new_item

    def add_file(self, file_path: Path, folder: str = "") -> LibraryItem | None:
        resolved = file_path.expanduser().resolve()
        if not is_supported_document(resolved):
            return None

        doc_id = build_document_id(resolved)
        items = self.get_all_items()
        for existing in items:
            if existing.document_id == doc_id:
                return existing

        title, _, file_format, size_bytes = self._pdf_service.probe_document_info(resolved)
        new_item = LibraryItem(
            document_id=doc_id,
            file_path=str(resolved),
            title=title,
            file_format=file_format,
            folder=folder.strip(),
            starred=False,
            added_at=current_timestamp(),
            file_size_bytes=size_bytes,
        )
        items.insert(0, new_item)
        self._save(items, extra_folder=new_item.folder)
        return new_item

    def import_directory(self, directory_path: Path, folder: str = "") -> int:
        resolved_dir = directory_path.expanduser().resolve()
        if not resolved_dir.is_dir():
            return 0

        target_folder = folder.strip() or resolved_dir.name
        added_count = 0
        for candidate in sorted(resolved_dir.rglob("*")):
            if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_EXTENSIONS:
                if self.add_file(candidate, folder=target_folder) is not None:
                    added_count += 1
        return added_count

    def create_folder(self, folder_name: str) -> str:
        cleaned = folder_name.strip()
        if not cleaned:
            return ""
        folders = self.get_folders()
        if cleaned not in folders:
            folders.append(cleaned)
        items = self.get_all_items()
        self._library_store.save([item.to_dict() for item in items], sorted(folders, key=str.lower))
        return cleaned

    def delete_folder(self, folder_name: str) -> None:
        cleaned = folder_name.strip()
        items = [
            replace(item, folder="") if item.folder == cleaned else item
            for item in self.get_all_items()
        ]
        folders = [folder for folder in self._library_store.get_folders() if folder != cleaned]
        self._library_store.save([item.to_dict() for item in items], folders)

    def move_to_folder(self, document_id: str, folder: str) -> None:
        cleaned_folder = folder.strip()
        items = [
            replace(item, folder=cleaned_folder) if item.document_id == document_id else item
            for item in self.get_all_items()
        ]
        self._save(items, extra_folder=cleaned_folder)

    def toggle_starred(self, document_id: str) -> bool:
        new_starred = False
        items: list[LibraryItem] = []
        for item in self.get_all_items():
            if item.document_id == document_id:
                new_starred = not item.starred
                items.append(replace(item, starred=new_starred))
            else:
                items.append(item)
        self._save(items)
        return new_starred

    def remove_item(self, document_id: str) -> None:
        items = [item for item in self.get_all_items() if item.document_id != document_id]
        self._save(items)

    def clear_library(self) -> None:
        self._library_store.save([], [])

    def _save(self, items: list[LibraryItem], extra_folder: str = "") -> None:
        folders = set(self._library_store.get_folders())
        if extra_folder:
            folders.add(extra_folder)
        for item in items:
            if item.folder:
                folders.add(item.folder)
        self._library_store.save(
            [item.to_dict() for item in items],
            sorted(folders, key=str.lower),
        )
