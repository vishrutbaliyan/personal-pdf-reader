from __future__ import annotations

from src.config.paths import PROGRESS_FILE_PATH
from src.models.pdf_document import PdfDocument
from src.models.reading_progress import ReadingProgress
from src.storage.json_store import JsonStore
from src.utils.time_utils import current_timestamp


class ProgressStore:
    """Persists last-read page data keyed by document_id."""

    def __init__(self, json_store: JsonStore | None = None) -> None:
        self._json_store = json_store or JsonStore(PROGRESS_FILE_PATH)

    def get_progress(self, document_id: str) -> ReadingProgress | None:
        data = self._json_store.read()
        raw_progress = data.get(document_id)
        return self._parse_progress(raw_progress, expected_id=document_id)

    def get_all_progress(self) -> dict[str, ReadingProgress]:
        data = self._json_store.read()
        result: dict[str, ReadingProgress] = {}
        for document_id, raw_progress in data.items():
            parsed = self._parse_progress(raw_progress, expected_id=str(document_id))
            if parsed is not None:
                result[parsed.document_id] = parsed
        return result

    def save_progress(self, document: PdfDocument, page_index: int) -> None:
        data = self._json_store.read()
        data[document.document_id] = ReadingProgress(
            document_id=document.document_id,
            file_path=str(document.file_path),
            page_index=page_index,
            total_pages=document.page_count,
            updated_at=current_timestamp(),
        ).to_dict()
        self._json_store.write(data)

    def delete_progress(self, document_id: str) -> None:
        data = self._json_store.read()
        if document_id in data:
            del data[document_id]
            self._json_store.write(data)

    def clear_all_progress(self) -> None:
        self._json_store.write({})

    def _parse_progress(self, raw_progress: object, expected_id: str) -> ReadingProgress | None:
        if not isinstance(raw_progress, dict):
            return None
        try:
            progress = ReadingProgress.from_dict(raw_progress)
        except (TypeError, ValueError):
            return None
        if progress.document_id != expected_id:
            return None
        return progress
