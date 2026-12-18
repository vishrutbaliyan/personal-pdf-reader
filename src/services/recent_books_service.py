from __future__ import annotations

from src.models.pdf_document import PdfDocument
from src.models.recent_book import RecentBook
from src.storage.recent_books_store import RecentBooksStore
from src.utils.time_utils import current_timestamp


class RecentBooksService:
    """Business logic for recently opened documents, including on-demand deletion."""

    MAX_RECENT_BOOKS = 20

    def __init__(self, recent_books_store: RecentBooksStore | None = None) -> None:
        self._recent_books_store = recent_books_store or RecentBooksStore()

    def get_recent_books(self) -> list[RecentBook]:
        books: list[RecentBook] = []
        for raw_book in self._recent_books_store.get_recent_books():
            if not isinstance(raw_book, dict):
                continue
            try:
                book = RecentBook.from_dict(raw_book)
            except (TypeError, ValueError):
                continue
            if book.document_id and book.file_path:
                books.append(book)
        return books

    def record_opened_book(self, document: PdfDocument) -> None:
        books = [
            book
            for book in self.get_recent_books()
            if book.document_id != document.document_id
        ]
        books.insert(
            0,
            RecentBook(
                document_id=document.document_id,
                file_path=str(document.file_path),
                title=document.title,
                file_format=document.file_format,
                last_opened_at=current_timestamp(),
            ),
        )
        books = books[: self.MAX_RECENT_BOOKS]
        self._recent_books_store.save_recent_books([book.to_dict() for book in books])

    def remove_recent_book(self, document_id: str) -> None:
        books = [
            book
            for book in self.get_recent_books()
            if book.document_id != document_id
        ]
        self._recent_books_store.save_recent_books([book.to_dict() for book in books])

    def clear_recent_books(self) -> None:
        self._recent_books_store.save_recent_books([])
