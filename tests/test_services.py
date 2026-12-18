from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import fitz

from src.services.bookmark_service import BookmarkService
from src.services.exceptions import PasswordRequiredError, PdfReaderError
from src.services.library_service import LibraryService
from src.services.pdf_service import PdfService
from src.services.reader_service import ReaderService
from src.services.recent_books_service import RecentBooksService
from src.services.search_service import SearchService
from src.storage.bookmark_store import BookmarkStore
from src.storage.json_store import JsonStore
from src.storage.library_store import LibraryStore
from src.storage.progress_store import ProgressStore
from src.storage.recent_books_store import RecentBooksStore
from src.storage.search_history_store import SearchHistoryStore


def _create_sample_pdf(path: Path, pages: list[str], password: str | None = None) -> None:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    if password:
        doc.save(
            str(path),
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw=password,
            owner_pw=f"{password}_owner",
        )
    else:
        doc.save(str(path))
    doc.close()


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pdf_and_reader_service_state_safety_and_zoom(self) -> None:
        valid_pdf = self.root / "valid.pdf"
        _create_sample_pdf(valid_pdf, ["Page one hello", "Page two world", "Page three end"])

        corrupt_pdf = self.root / "corrupt.pdf"
        corrupt_pdf.write_text("not a pdf", encoding="utf-8")

        encrypted_pdf = self.root / "secret.pdf"
        _create_sample_pdf(encrypted_pdf, ["Hidden secret"], password="1234")

        pdf_svc = PdfService()
        progress_store = ProgressStore(JsonStore(self.root / "progress.json"))
        reader = ReaderService(pdf_svc, progress_store)

        img = reader.open_document(valid_pdf)
        self.assertFalse(img.isNull())
        self.assertEqual(reader.total_pages, 3)

        reader.next_page()
        self.assertEqual(reader.current_page_index, 1)

        # Opening a corrupt PDF must NOT lose the currently open valid PDF.
        with self.assertRaises(PdfReaderError):
            reader.open_document(corrupt_pdf)
        self.assertEqual(reader.current_document.file_path, valid_pdf.resolve())
        self.assertEqual(reader.current_page_index, 1)
        self.assertFalse(reader.next_page().isNull())

        # Encrypted PDF raises PasswordRequiredError until authenticated.
        with self.assertRaises(PasswordRequiredError):
            reader.open_document(encrypted_pdf)
        self.assertEqual(reader.current_document.file_path, valid_pdf.resolve())

        img_secret = reader.open_document(encrypted_pdf, password="1234")
        self.assertFalse(img_secret.isNull())
        self.assertEqual(reader.total_pages, 1)

        # Integer zoom steps have no floating-point drift.
        reader.zoom_in()
        reader.zoom_in()
        reader.zoom_out()
        self.assertEqual(reader.zoom_percent, 110)
        reader.reset_zoom()
        self.assertEqual(reader.zoom_percent, 100)
        reader.close()

    def test_bookmarks_create_rename_pin_and_delete(self) -> None:
        pdf_path = self.root / "book.pdf"
        _create_sample_pdf(pdf_path, ["A", "B", "C"])

        pdf_svc = PdfService()
        doc = pdf_svc.open_pdf(pdf_path)
        bm_store = BookmarkStore(JsonStore(self.root / "bookmarks.json"))
        bm_svc = BookmarkService(bm_store)

        b1 = bm_svc.add_bookmark(doc, 0, "Intro")
        b2 = bm_svc.add_bookmark(doc, 2, "Summary")
        bm_svc.set_bookmark_pinned(doc, b2.bookmark_id, True)
        bm_svc.rename_bookmark(doc, b1.bookmark_id, "Preface")

        items = bm_svc.get_bookmarks(doc)
        self.assertEqual([item.label for item in items], ["Summary", "Preface"])
        self.assertTrue(items[0].pinned)

        bm_svc.delete_bookmark(doc, b1.bookmark_id)
        self.assertEqual(len(bm_svc.get_bookmarks(doc)), 1)

        bm_svc.clear_document_bookmarks(doc)
        self.assertEqual(bm_svc.get_bookmarks(doc), [])
        pdf_svc.close()

    def test_recent_books_handles_malformed_and_deletes(self) -> None:
        raw_store = JsonStore(self.root / "recent.json", {"recent_books": ["bad_entry"]})
        # Inject non-dict entry to verify resilience.
        raw_store.write({"recent_books": ["bad_entry", 123, {"document_id": "x", "file_path": "a.pdf", "title": "A", "last_opened_at": "2026-01-01"}]})
        recent_svc = RecentBooksService(RecentBooksStore(raw_store))

        books = recent_svc.get_recent_books()
        self.assertEqual(len(books), 1)
        self.assertEqual(books[0].document_id, "x")

        recent_svc.remove_recent_book("x")
        self.assertEqual(recent_svc.get_recent_books(), [])

        pdf_path = self.root / "doc.pdf"
        _create_sample_pdf(pdf_path, ["Hello"])
        pdf_svc = PdfService()
        doc = pdf_svc.open_pdf(pdf_path)
        recent_svc.record_opened_book(doc)
        self.assertEqual(len(recent_svc.get_recent_books()), 1)

        recent_svc.clear_recent_books()
        self.assertEqual(recent_svc.get_recent_books(), [])
        pdf_svc.close()

    def test_library_service_folders_star_and_delete(self) -> None:
        p1 = self.root / "alpha.pdf"
        p2 = self.root / "beta.pdf"
        _create_sample_pdf(p1, ["Alpha"])
        _create_sample_pdf(p2, ["Beta"])

        lib_store = LibraryStore(JsonStore(self.root / "library.json", {"items": [], "folders": []}))
        lib_svc = LibraryService(lib_store, PdfService())

        added_count = lib_svc.import_directory(self.root, folder="Books")
        self.assertEqual(added_count, 2)
        self.assertEqual(lib_svc.get_folders(), ["Books"])

        items = lib_svc.get_items(folder="Books", search_query="alpha")
        self.assertEqual(len(items), 1)
        doc_id = items[0].document_id

        self.assertTrue(lib_svc.toggle_starred(doc_id))
        self.assertEqual(len(lib_svc.get_items(starred_only=True)), 1)

        lib_svc.delete_folder("Books")
        self.assertEqual(lib_svc.get_folders(), [])
        self.assertEqual(len(lib_svc.get_all_items()), 2)

        lib_svc.remove_item(doc_id)
        self.assertEqual(len(lib_svc.get_all_items()), 1)

        lib_svc.clear_library()
        self.assertEqual(lib_svc.get_all_items(), [])

    def test_search_service_page_chapter_text_and_history_deletion(self) -> None:
        pdf_path = self.root / "chapters.pdf"
        _create_sample_pdf(
            pdf_path,
            [
                "Chapter 1: Getting Started\nWelcome to year 2024.",
                "Details about Chapter 2 and python.",
                "Chapter 2: Deep Dive\nMore python examples.",
            ],
        )
        pdf_svc = PdfService()
        doc = pdf_svc.open_pdf(pdf_path)
        history_store = SearchHistoryStore(JsonStore(self.root / "history.json", {"queries": []}))
        search_svc = SearchService(pdf_svc, history_store)
        search_svc.set_document(doc)

        # Numeric query > page_count searches text instead of raising an error.
        res_2024 = search_svc.search("2024")
        self.assertEqual(len(res_2024), 1)
        self.assertEqual(res_2024[0].page_index, 0)

        # Numeric query within range returns a page jump.
        res_page = search_svc.search("2")
        self.assertEqual(res_page[0].result_type, "page_jump")
        self.assertEqual(res_page[0].page_index, 1)

        # Chapter query avoids false positives on "Part 1 Intro" etc.
        self.assertTrue(search_svc._chapter_number_in_title("1", "Chapter 1: Getting Started"))
        self.assertTrue(search_svc._chapter_number_in_title("1", "1: Intro"))
        self.assertFalse(search_svc._chapter_number_in_title("1", "Part 1 Intro"))

        ch_results = search_svc.search("Chapter 2")
        self.assertTrue(any(getattr(item, "start_page_index", -1) == 2 for item in ch_results))

        # Search history deletion
        self.assertIn("2024", search_svc.get_history())
        search_svc.delete_history_item("2024")
        self.assertNotIn("2024", search_svc.get_history())
        search_svc.clear_history()
        self.assertEqual(search_svc.get_history(), [])
        pdf_svc.close()


if __name__ == "__main__":
    unittest.main()
