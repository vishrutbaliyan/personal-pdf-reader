from __future__ import annotations

from pathlib import Path

import fitz
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage

from src.config.app_config import PDF_RENDER_ZOOM, THUMBNAIL_MAX_HEIGHT, THUMBNAIL_MAX_WIDTH
from src.models.pdf_document import PdfDocument
from src.services.exceptions import PasswordRequiredError, PdfReaderError
from src.utils.document_id import build_document_id
from src.utils.file_utils import display_file_name, file_format_label, is_supported_document


class PdfService:
    """Low-level document loading, rendering, and text extraction backed by PyMuPDF."""

    def __init__(self) -> None:
        self._document: fitz.Document | None = None

    def open_pdf(self, file_path: Path, password: str | None = None) -> PdfDocument:
        resolved_path = file_path.expanduser().resolve()

        if not is_supported_document(resolved_path):
            raise PdfReaderError("Please choose a valid supported document (PDF, EPUB, XPS, CBZ, FB2).")

        candidate: fitz.Document | None = None
        try:
            candidate = fitz.open(resolved_path)
            if candidate.needs_pass:
                if not password:
                    raise PasswordRequiredError("This document is password-protected.")
                if not candidate.authenticate(password):
                    raise PasswordRequiredError("Incorrect password. Please try again.")

            page_count = candidate.page_count
            if page_count <= 0:
                raise PdfReaderError("This document does not contain any pages.")

            metadata_title = (candidate.metadata or {}).get("title") or ""
            title = metadata_title.strip() or display_file_name(resolved_path)
            file_size_bytes = resolved_path.stat().st_size if resolved_path.exists() else 0
        except PdfReaderError:
            if candidate is not None:
                candidate.close()
            raise
        except Exception as exc:
            if candidate is not None:
                candidate.close()
            raise PdfReaderError(f"Could not open document: {exc}") from exc

        self.close()
        self._document = candidate

        return PdfDocument(
            document_id=build_document_id(resolved_path),
            file_path=resolved_path,
            title=title,
            page_count=page_count,
            file_format=file_format_label(resolved_path),
            file_size_bytes=file_size_bytes,
        )

    def probe_document_info(self, file_path: Path) -> tuple[str, int, str, int]:
        """Inspect metadata without modifying the currently open reader document."""
        resolved_path = file_path.expanduser().resolve()
        if not is_supported_document(resolved_path):
            raise PdfReaderError("Unsupported or missing document file.")

        file_size_bytes = resolved_path.stat().st_size if resolved_path.exists() else 0
        file_format = file_format_label(resolved_path)
        fallback_title = display_file_name(resolved_path)

        doc: fitz.Document | None = None
        try:
            doc = fitz.open(resolved_path)
            if doc.needs_pass:
                return fallback_title, 0, file_format, file_size_bytes
            metadata_title = (doc.metadata or {}).get("title") or ""
            title = metadata_title.strip() or fallback_title
            return title, doc.page_count, file_format, file_size_bytes
        except Exception:
            return fallback_title, 0, file_format, file_size_bytes
        finally:
            if doc is not None:
                doc.close()

    def render_cover_thumbnail(self, file_path: Path, output_path: Path) -> bool:
        """Render page 1 thumbnail to disk safely without affecting active document."""
        resolved_path = file_path.expanduser().resolve()
        if not is_supported_document(resolved_path):
            return False

        doc: fitz.Document | None = None
        try:
            doc = fitz.open(resolved_path)
            if doc.needs_pass or doc.page_count <= 0:
                return False
            page = doc.load_page(0)
            rect = page.rect
            if rect.width <= 0 or rect.height <= 0:
                return False
            scale = min(THUMBNAIL_MAX_WIDTH / rect.width, THUMBNAIL_MAX_HEIGHT / rect.height)
            scale = max(0.15, min(scale, 2.0))
            pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            image = QImage(
                pixmap.samples,
                pixmap.width,
                pixmap.height,
                pixmap.stride,
                QImage.Format.Format_RGB888,
            ).copy()
            if image.isNull():
                return False
            output_path.parent.mkdir(parents=True, exist_ok=True)
            scaled = image.scaled(
                THUMBNAIL_MAX_WIDTH,
                THUMBNAIL_MAX_HEIGHT,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            return scaled.save(str(output_path), "PNG")
        except Exception:
            return False
        finally:
            if doc is not None:
                doc.close()

    def render_page(self, page_index: int, zoom_percent: int = 100) -> QImage:
        document = self._require_document()
        self._validate_page_index(page_index)

        try:
            page = document.load_page(page_index)
            render_zoom = PDF_RENDER_ZOOM * (zoom_percent / 100.0)
            matrix = fitz.Matrix(render_zoom, render_zoom)
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)
        except Exception as exc:
            raise PdfReaderError(f"Could not render page: {exc}") from exc

        image = QImage(
            pixmap.samples,
            pixmap.width,
            pixmap.height,
            pixmap.stride,
            QImage.Format.Format_RGB888,
        ).copy()

        if image.isNull():
            raise PdfReaderError("The selected page could not be displayed.")

        return image

    def page_fit_width_zoom_percent(self, page_index: int, target_width_px: int) -> int:
        document = self._require_document()
        self._validate_page_index(page_index)
        page = document.load_page(page_index)
        page_width_pts = page.rect.width
        if page_width_pts <= 0 or target_width_px <= 0:
            return 100
        # Base scale at 100% is PDF_RENDER_ZOOM pixels per point.
        desired_zoom_percent = round((target_width_px / (page_width_pts * PDF_RENDER_ZOOM)) * 100)
        return desired_zoom_percent

    def get_toc(self) -> list[tuple[int, str, int]]:
        """Return TOC entries as level, title, and zero-based page index."""
        document = self._require_document()

        try:
            toc_entries = document.get_toc(simple=True)
        except Exception as exc:
            raise PdfReaderError(f"Could not read document table of contents: {exc}") from exc

        normalized_entries: list[tuple[int, str, int]] = []
        for level, title, page_number in toc_entries:
            page_index = int(page_number) - 1
            cleaned_title = str(title).strip()
            if cleaned_title and 0 <= page_index < document.page_count:
                normalized_entries.append((int(level), cleaned_title, page_index))

        return normalized_entries

    def extract_page_text(self, page_index: int) -> str:
        document = self._require_document()
        self._validate_page_index(page_index)

        try:
            page = document.load_page(page_index)
            return page.get_text("text")
        except Exception as exc:
            raise PdfReaderError(f"Could not extract page text: {exc}") from exc

    def extract_all_page_text(self) -> dict[int, str]:
        document = self._require_document()
        return {page_index: self.extract_page_text(page_index) for page_index in range(document.page_count)}

    def close(self) -> None:
        if self._document is not None:
            self._document.close()
            self._document = None

    def _require_document(self) -> fitz.Document:
        if self._document is None:
            raise PdfReaderError("No document is currently open.")
        return self._document

    def _validate_page_index(self, page_index: int) -> None:
        document = self._require_document()
        if page_index < 0 or page_index >= document.page_count:
            raise PdfReaderError("Page number is outside the document range.")
