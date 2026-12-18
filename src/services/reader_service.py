from __future__ import annotations

from pathlib import Path

from PyQt6.QtGui import QImage

from src.config.app_config import (
    DEFAULT_ZOOM_PERCENT,
    MAX_ZOOM_PERCENT,
    MIN_ZOOM_PERCENT,
    ZOOM_STEP_PERCENT,
)
from src.models.pdf_document import PdfDocument
from src.services.exceptions import PdfReaderError
from src.services.pdf_service import PdfService
from src.storage.progress_store import ProgressStore


class ReaderService:
    """Coordinates the active document, page state, zoom, and reading navigation."""

    def __init__(
        self,
        pdf_service: PdfService | None = None,
        progress_store: ProgressStore | None = None,
    ) -> None:
        self._pdf_service = pdf_service or PdfService()
        self._progress_store = progress_store or ProgressStore()
        self._current_document: PdfDocument | None = None
        self._current_page_index = 0
        self._zoom_percent = DEFAULT_ZOOM_PERCENT

    @property
    def current_document(self) -> PdfDocument | None:
        return self._current_document

    @property
    def current_page_index(self) -> int:
        return self._current_page_index

    @property
    def total_pages(self) -> int:
        return self._current_document.page_count if self._current_document else 0

    @property
    def zoom_percent(self) -> int:
        return self._zoom_percent

    def open_document(self, file_path: Path, password: str | None = None) -> QImage:
        previous_document = self._current_document
        previous_page = self._current_page_index
        previous_zoom = self._zoom_percent

        new_document = self._pdf_service.open_pdf(file_path, password=password)
        restored_page = self._restored_page_index(new_document)

        self._current_document = new_document
        self._current_page_index = restored_page
        self._zoom_percent = DEFAULT_ZOOM_PERCENT

        try:
            image = self._render_current_page()
        except PdfReaderError:
            self._current_document = previous_document
            self._current_page_index = previous_page
            self._zoom_percent = previous_zoom
            raise

        self._save_current_progress()
        return image

    def next_page(self) -> QImage:
        self._require_document()
        if not self.can_go_next():
            raise PdfReaderError("You are already on the last page.")
        return self._go_to_page(self._current_page_index + 1)

    def previous_page(self) -> QImage:
        self._require_document()
        if not self.can_go_previous():
            raise PdfReaderError("You are already on the first page.")
        return self._go_to_page(self._current_page_index - 1)

    def go_to_page(self, page_index: int) -> QImage:
        document = self._require_document()
        if page_index < 0 or page_index >= document.page_count:
            raise PdfReaderError("Page number is outside the document range.")
        return self._go_to_page(page_index)

    def zoom_in(self) -> QImage:
        return self.set_zoom_percent(self._zoom_percent + ZOOM_STEP_PERCENT)

    def zoom_out(self) -> QImage:
        return self.set_zoom_percent(self._zoom_percent - ZOOM_STEP_PERCENT)

    def reset_zoom(self) -> QImage:
        return self.set_zoom_percent(DEFAULT_ZOOM_PERCENT)

    def fit_to_width(self, viewport_width_px: int) -> QImage:
        self._require_document()
        zoom_pct = self._pdf_service.page_fit_width_zoom_percent(
            self._current_page_index,
            max(100, viewport_width_px - 48),
        )
        return self.set_zoom_percent(zoom_pct)

    def set_zoom_percent(self, zoom_percent: int) -> QImage:
        self._require_document()
        self._zoom_percent = max(MIN_ZOOM_PERCENT, min(int(zoom_percent), MAX_ZOOM_PERCENT))
        return self._render_current_page()

    def can_go_next(self) -> bool:
        return self._current_document is not None and self._current_page_index < self.total_pages - 1

    def can_go_previous(self) -> bool:
        return self._current_document is not None and self._current_page_index > 0

    def page_label(self) -> str:
        if self._current_document is None:
            return "Page - / -"
        return f"Page {self._current_page_index + 1} / {self.total_pages}"

    def zoom_label(self) -> str:
        return f"{self._zoom_percent}%"

    def close(self) -> None:
        self._pdf_service.close()
        self._current_document = None
        self._current_page_index = 0
        self._zoom_percent = DEFAULT_ZOOM_PERCENT

    def _render_current_page(self) -> QImage:
        self._require_document()
        return self._pdf_service.render_page(self._current_page_index, self._zoom_percent)

    def _go_to_page(self, page_index: int) -> QImage:
        previous_page_index = self._current_page_index
        self._current_page_index = page_index

        try:
            image = self._render_current_page()
        except PdfReaderError:
            self._current_page_index = previous_page_index
            raise

        self._save_current_progress()
        return image

    def _restored_page_index(self, document: PdfDocument) -> int:
        progress = self._progress_store.get_progress(document.document_id)
        if progress is None:
            return 0
        return max(0, min(progress.page_index, document.page_count - 1))

    def _save_current_progress(self) -> None:
        document = self._require_document()
        self._progress_store.save_progress(document, self._current_page_index)

    def _require_document(self) -> PdfDocument:
        if self._current_document is None:
            raise PdfReaderError("Open a document before navigating pages.")
        return self._current_document
