from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
from PyQt6.QtWidgets import QApplication

from src.models.bookmark import Bookmark
from src.ui.main_window import MainWindow
from src.ui.panels.bookmarks_panel import BookmarksPanel
from src.ui.panels.search_results_panel import SearchResultsPanel


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_main_window_init_theme_toggle_and_open_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "ui_test.pdf"
            doc = fitz.open()
            p1 = doc.new_page()
            p1.insert_text((72, 72), "Chapter 1: Overview")
            p2 = doc.new_page()
            p2.insert_text((72, 72), "Second page text")
            doc.save(str(pdf_path))
            doc.close()

            window = MainWindow()
            self.assertEqual(window._stack.currentIndex(), 0)

            initial_theme = window._theme
            window._toggle_theme()
            self.assertNotEqual(window._theme, initial_theme)
            # Restore original theme setting
            window._apply_theme(initial_theme)

            opened = window._open_document_from_path(str(pdf_path))
            self.assertTrue(opened)
            self.assertEqual(window._stack.currentIndex(), 1)
            self.assertEqual(window._reader_service.total_pages, 2)

            window._show_next_page()
            self.assertEqual(window._reader_service.current_page_index, 1)

            # Cleanup test entry from stores so user data stays clean
            doc_id = window._reader_service.current_document.document_id
            window._library_service.remove_item(doc_id)
            window._recent_books_service.remove_recent_book(doc_id)
            window._progress_store.delete_progress(doc_id)
            window._delete_cached_thumbnail(doc_id)
            window.close()

    def test_bookmarks_panel_preserves_selection_and_requires_explicit_jump(self) -> None:
        panel = BookmarksPanel()
        jumped: list[int] = []
        panel.bookmark_selected.connect(jumped.append)

        b1 = Bookmark("id-1", "doc-1", 0, "First", "2026-01-01", False)
        b2 = Bookmark("id-2", "doc-1", 4, "Second", "2026-01-01", True)
        panel.set_bookmarks([b2, b1])

        panel._list.setCurrentRow(1)
        self.assertEqual(jumped, [])
        panel.set_bookmarks([b2, b1])
        self.assertEqual(panel._selected_bookmark_id(), "id-1")

        panel._emit_go_requested()
        self.assertEqual(jumped, [0])

    def test_liquid_bookmark_button_turns_dark_when_bookmarked(self) -> None:
        from src.ui.panels.liquid_effects import LiquidBookmarkButton

        btn = LiquidBookmarkButton()
        self.assertFalse(btn.is_bookmarked())
        self.assertEqual(btn.text(), "☆ Bookmark")

        btn.set_bookmarked(True, animate=True)
        self.assertTrue(btn.is_bookmarked())
        self.assertEqual(btn.text(), "★ Bookmarked")
        self.assertTrue(btn._wave_timer.isActive())

        btn.set_bookmarked(False, animate=False)
        self.assertFalse(btn.is_bookmarked())
        self.assertEqual(btn.text(), "☆ Bookmark")
        self.assertEqual(btn._fill_progress, 0.0)
        self.assertFalse(btn._wave_timer.isActive())

    def test_search_panel_history_and_clear(self) -> None:
        panel = SearchResultsPanel()
        deleted: list[str] = []
        panel.history_item_deleted.connect(deleted.append)
        panel.set_history(["chapter 1", "neural"])
        self.assertFalse(panel._history_container.isHidden())
        panel.set_history([])
        self.assertTrue(panel._history_container.isHidden())


if __name__ == "__main__":
    unittest.main()
