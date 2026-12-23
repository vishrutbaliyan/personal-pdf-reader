from __future__ import annotations

from pathlib import Path

import fitz
from PyQt6.QtCore import QObject, QRunnable, Qt, QThread, QThreadPool, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QIcon, QImage, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.config.app_config import (
    APP_NAME,
    APP_SUBTITLE,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    SUPPORTED_FILE_FILTER,
)
from src.config.paths import (
    APP_ICON_ICO_PATH,
    APP_ICON_PNG_PATH,
    DARK_STYLE_PATH,
    LIGHT_STYLE_PATH,
    THUMBNAILS_DIR,
)
from src.models.chapter_result import ChapterResult
from src.models.chat_message import ChatMessage
from src.models.pdf_document import PdfDocument
from src.services.ai_chat_service import AiChatService, AiSettings
from src.services.bookmark_service import BookmarkService
from src.services.exceptions import PasswordRequiredError, PdfReaderError
from src.services.library_service import LibraryService
from src.services.pdf_service import PdfService
from src.services.reader_service import ReaderService
from src.services.recent_books_service import RecentBooksService
from src.services.search_service import SearchService, _SearchIndexCache
from src.storage.progress_store import ProgressStore
from src.storage.settings_store import SettingsStore
from src.ui.dialogs.ai_settings_dialog import AiSettingsDialog
from src.ui.drive_view import DriveDocumentEntry, DriveView, GlobalBookmarkEntry
from src.ui.navigation_controls import NavigationControls
from src.ui.panels.inspector_drawer import InspectorDrawer
from src.ui.pdf_viewer import PdfViewer
from src.ui.toolbar import ReaderToolbar


class _ThumbnailSignals(QObject):
    ready = pyqtSignal(str)


class _ThumbnailTask(QRunnable):
    def __init__(self, document_id: str, file_path: Path, output_path: Path) -> None:
        super().__init__()
        self._document_id = document_id
        self._file_path = file_path
        self._output_path = output_path
        self.signals = _ThumbnailSignals()

    def run(self) -> None:
        service = PdfService()
        if service.render_cover_thumbnail(self._file_path, self._output_path):
            self.signals.ready.emit(self._document_id)


class _SearchIndexWorker(QThread):
    finished_index = pyqtSignal(str, dict, list, str)  # doc_id, page_text, chapters, query
    failed_index = pyqtSignal(str, str)

    def __init__(
        self,
        document: PdfDocument,
        password: str | None,
        query: str,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._document = document
        self._password = password
        self._query = query

    def run(self) -> None:
        doc: fitz.Document | None = None
        try:
            doc = fitz.open(self._document.file_path)
            if doc.needs_pass and self._password:
                doc.authenticate(self._password)

            page_text = {
                page_index: doc.load_page(page_index).get_text("text")
                for page_index in range(doc.page_count)
            }

            toc_entries: list[tuple[int, str, int]] = []
            for level, title, page_number in doc.get_toc(simple=True):
                page_index = int(page_number) - 1
                cleaned_title = str(title).strip()
                if cleaned_title and 0 <= page_index < doc.page_count:
                    toc_entries.append((int(level), cleaned_title, page_index))

            helper = SearchService(PdfService())
            chapters = self._build_chapters(helper, doc.page_count, toc_entries, page_text)
            self.finished_index.emit(self._document.document_id, page_text, chapters, self._query)
        except Exception as exc:
            self.failed_index.emit(self._document.document_id, str(exc))
        finally:
            if doc is not None:
                doc.close()

    def _build_chapters(
        self,
        helper: SearchService,
        page_count: int,
        toc_entries: list[tuple[int, str, int]],
        page_text: dict[int, str],
    ) -> list[ChapterResult]:
        if toc_entries:
            chapters: list[ChapterResult] = []
            for index, (level, title, start_page_index) in enumerate(toc_entries):
                end_page_index = page_count - 1
                for next_level, _, next_page_index in toc_entries[index + 1 :]:
                    if next_level <= level:
                        end_page_index = max(start_page_index, next_page_index - 1)
                        break
                chapters.append(
                    ChapterResult(
                        title=title,
                        start_page_index=start_page_index,
                        end_page_index=end_page_index,
                        level=level,
                    )
                )
            return chapters
        return helper._fallback_chapters_from_text(page_count, page_text)


class _AiChatWorker(QThread):
    reply_ready = pyqtSignal(str, str, str)  # doc_id, reply_text, context_label
    reply_failed = pyqtSignal(str, str)  # doc_id, error_message

    def __init__(
        self,
        *,
        ai_service: AiChatService,
        settings: AiSettings,
        document: PdfDocument,
        password: str | None,
        current_page_index: int,
        cached_page_text: dict[int, str] | None,
        cached_chapters: list[ChapterResult] | None,
        mode: str,  # "question" | "page" | "chapter" | "document"
        user_prompt: str,
        history: list[ChatMessage],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._ai_service = ai_service
        self._settings = settings
        self._document = document
        self._password = password
        self._current_page_index = current_page_index
        self._cached_page_text = cached_page_text
        self._cached_chapters = cached_chapters
        self._mode = mode
        self._user_prompt = user_prompt
        self._history = history

    def run(self) -> None:
        try:
            page_text, chapters = self._ensure_text_and_chapters()
            if self._mode == "page":
                context = self._ai_service.build_page_context(
                    self._current_page_index,
                    page_text.get(self._current_page_index, ""),
                )
                context_label = f"Page {self._current_page_index + 1}"
            elif self._mode == "chapter":
                chapter = self._ai_service.find_chapter_for_page(self._current_page_index, chapters)
                if chapter is None:
                    raise PdfReaderError(
                        "No chapter or table of contents entry was detected for this page. "
                        "Try 'Summarize Page' or 'Summarize Doc' instead."
                    )
                context = self._ai_service.build_chapter_context(chapter, page_text)
                context_label = chapter.title
            elif self._mode == "document":
                context = self._ai_service.build_document_context(
                    self._document.title,
                    self._document.page_count,
                    page_text,
                )
                context_label = f"Document ({self._document.page_count}p)"
            else:
                context, context_label = self._ai_service.build_relevant_context(
                    self._user_prompt,
                    self._document.title,
                    self._current_page_index,
                    page_text,
                )

            reply = self._ai_service.generate_reply(
                settings=self._settings,
                user_prompt=self._user_prompt,
                context_text=context,
                history=self._history,
            )
            self.reply_ready.emit(self._document.document_id, reply, context_label)
        except Exception as exc:
            self.reply_failed.emit(self._document.document_id, str(exc))

    def _ensure_text_and_chapters(self) -> tuple[dict[int, str], list[ChapterResult]]:
        if self._cached_page_text is not None and self._cached_chapters is not None:
            return self._cached_page_text, self._cached_chapters

        doc: fitz.Document | None = None
        try:
            doc = fitz.open(self._document.file_path)
            if doc.needs_pass and self._password:
                doc.authenticate(self._password)

            if self._mode == "page":
                single = {
                    self._current_page_index: doc.load_page(self._current_page_index).get_text("text")
                }
                return single, []

            page_text = {
                idx: doc.load_page(idx).get_text("text")
                for idx in range(doc.page_count)
            }
            toc_entries: list[tuple[int, str, int]] = []
            for level, title, page_number in doc.get_toc(simple=True):
                page_index = int(page_number) - 1
                cleaned_title = str(title).strip()
                if cleaned_title and 0 <= page_index < doc.page_count:
                    toc_entries.append((int(level), cleaned_title, page_index))

            helper = SearchService(PdfService())
            if toc_entries:
                chapters: list[ChapterResult] = []
                for index, (level, title, start_page_index) in enumerate(toc_entries):
                    end_page_index = doc.page_count - 1
                    for next_level, _, next_page_index in toc_entries[index + 1 :]:
                        if next_level <= level:
                            end_page_index = max(start_page_index, next_page_index - 1)
                            break
                    chapters.append(
                        ChapterResult(
                            title=title,
                            start_page_index=start_page_index,
                            end_page_index=end_page_index,
                            level=level,
                        )
                    )
            else:
                chapters = helper._fallback_chapters_from_text(doc.page_count, page_text)
            return page_text, chapters
        finally:
            if doc is not None:
                doc.close()


class MainWindow(QMainWindow):
    """Main window coordinating the Drive-style library workspace and document reader."""

    def __init__(self) -> None:
        super().__init__()
        self._pdf_service = PdfService()
        self._progress_store = ProgressStore()
        self._reader_service = ReaderService(self._pdf_service, self._progress_store)
        self._bookmark_service = BookmarkService()
        self._search_service = SearchService(self._pdf_service)
        self._recent_books_service = RecentBooksService()
        self._library_service = LibraryService(pdf_service=self._pdf_service)
        self._settings_store = SettingsStore()
        self._ai_chat_service = AiChatService(settings_store=self._settings_store)

        self._active_section = "home"
        self._active_folder = ""
        self._drive_search_query = ""
        self._sort_by = str(self._settings_store.get("sort_by", "recent") or "recent")
        self._view_mode = str(self._settings_store.get("view_mode", "grid") or "grid")
        self._theme = str(self._settings_store.get("theme", "light") or "light")
        self._active_password: str | None = None
        self._index_worker: _SearchIndexWorker | None = None
        self._ai_worker: _AiChatWorker | None = None
        self._thumbnail_in_flight: set[str] = set()

        self._stack = QStackedWidget()
        self._drive_view = DriveView()
        self._toolbar = ReaderToolbar()
        self._viewer = PdfViewer()
        self._navigation_controls = NavigationControls()
        self._inspector = InspectorDrawer()

        self._setup_window()
        self._connect_signals()
        self._setup_shortcuts()
        self._sync_initial_library()
        self._apply_theme(self._theme)

        self._drive_view.set_view_mode(self._view_mode)
        self._drive_view.set_sort_mode(self._sort_by)
        self._refresh_drive_view()
        self._refresh_reader_chrome()

    def _setup_window(self) -> None:
        self.setWindowTitle(f"{APP_NAME} — {APP_SUBTITLE}")
        self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)
        for icon_path in (APP_ICON_ICO_PATH, APP_ICON_PNG_PATH):
            if icon_path.exists():
                icon = QIcon(str(icon_path))
                if not icon.isNull():
                    self.setWindowIcon(icon)
                    break

        reader_page = QWidget()
        reader_layout = QVBoxLayout(reader_page)
        reader_layout.setContentsMargins(0, 0, 0, 0)
        reader_layout.setSpacing(0)
        reader_layout.addWidget(self._toolbar)

        reader_body = QWidget()
        body_layout = QHBoxLayout(reader_body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        canvas_col = QWidget()
        canvas_layout = QVBoxLayout(canvas_col)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(0)
        canvas_layout.addWidget(self._viewer, 1)
        canvas_layout.addWidget(self._navigation_controls)

        body_layout.addWidget(canvas_col, 1)
        body_layout.addWidget(self._inspector)
        reader_layout.addWidget(reader_body, 1)

        self._stack.addWidget(self._drive_view)
        self._stack.addWidget(reader_page)
        self.setCentralWidget(self._stack)

    def _connect_signals(self) -> None:
        # Drive signals
        self._drive_view.open_file_dialog_requested.connect(self._open_file_dialog)
        self._drive_view.add_folder_dialog_requested.connect(self._import_folder_dialog)
        self._drive_view.new_folder_requested.connect(self._create_new_folder)
        self._drive_view.delete_folder_requested.connect(self._delete_folder)
        self._drive_view.document_open_requested.connect(self._open_document_from_path)
        self._drive_view.document_star_toggled.connect(self._toggle_library_star)
        self._drive_view.document_delete_requested.connect(self._delete_drive_document)
        self._drive_view.document_move_folder_requested.connect(self._move_document_to_folder)
        self._drive_view.clear_section_requested.connect(self._clear_drive_section)
        self._drive_view.section_changed.connect(self._on_drive_section_changed)
        self._drive_view.folder_filter_changed.connect(self._on_drive_folder_changed)
        self._drive_view.search_changed.connect(self._on_drive_search_changed)
        self._drive_view.sort_changed.connect(self._on_drive_sort_changed)
        self._drive_view.view_mode_changed.connect(self._on_drive_view_mode_changed)
        self._drive_view.theme_toggle_requested.connect(self._toggle_theme)
        self._drive_view.bookmark_open_requested.connect(self._open_bookmark_from_drive)
        self._drive_view.bookmark_delete_requested.connect(self._delete_bookmark_from_drive)

        # Reader toolbar & canvas signals
        self._toolbar.back_to_drive_requested.connect(self._show_drive_view)
        self._toolbar.open_requested.connect(self._open_file_dialog)
        self._toolbar.bookmark_requested.connect(self._add_bookmark)
        self._toolbar.zoom_in_requested.connect(self._zoom_in)
        self._toolbar.zoom_out_requested.connect(self._zoom_out)
        self._toolbar.reset_zoom_requested.connect(self._reset_zoom)
        self._toolbar.fit_width_requested.connect(self._fit_width)
        self._toolbar.smart_search_requested.connect(self._run_smart_search)
        self._toolbar.search_text_changed.connect(self._handle_search_text_changed)
        self._toolbar.toggle_inspector_requested.connect(self._toggle_inspector)
        self._toolbar.theme_toggle_requested.connect(self._toggle_theme)

        self._viewer.zoom_wheel_requested.connect(self._handle_wheel_zoom)
        self._navigation_controls.previous_requested.connect(self._show_previous_page)
        self._navigation_controls.next_requested.connect(self._show_next_page)
        self._navigation_controls.page_jump_requested.connect(self._jump_to_page)

        # Inspector drawer signals
        self._inspector.search_panel.page_selected.connect(self._jump_to_page)
        self._inspector.search_panel.clear_results_requested.connect(self._toolbar.clear_search)
        self._inspector.search_panel.history_query_selected.connect(self._run_history_search)
        self._inspector.search_panel.history_item_deleted.connect(self._delete_search_history_item)
        self._inspector.search_panel.history_cleared.connect(self._clear_search_history)
        self._inspector.chapters_panel.chapter_selected.connect(self._jump_to_page)

        self._inspector.bookmarks_panel.bookmark_selected.connect(self._jump_to_page)
        self._inspector.bookmarks_panel.rename_requested.connect(self._rename_bookmark)
        self._inspector.bookmarks_panel.delete_requested.connect(self._delete_bookmark)
        self._inspector.bookmarks_panel.pin_toggled_requested.connect(self._toggle_bookmark_pin)
        self._inspector.bookmarks_panel.clear_all_requested.connect(self._clear_document_bookmarks)

        self._inspector.help_panel.question_submitted.connect(self._ask_ai_question)
        self._inspector.help_panel.quick_action_requested.connect(self._run_ai_quick_action)
        self._inspector.help_panel.settings_requested.connect(self._open_ai_settings_dialog)
        self._inspector.help_panel.clear_chat_requested.connect(self._clear_ai_chat_history)
        self._inspector.help_panel.delete_message_requested.connect(self._delete_ai_chat_message)
        self._inspector.help_panel.page_reference_clicked.connect(self._jump_to_page)

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self._open_file_dialog)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_active_search)
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self._add_bookmark_if_reading)
        QShortcut(QKeySequence("Ctrl++"), self, activated=self._zoom_in_if_reading)
        QShortcut(QKeySequence("Ctrl+="), self, activated=self._zoom_in_if_reading)
        QShortcut(QKeySequence("Ctrl+-"), self, activated=self._zoom_out_if_reading)
        QShortcut(QKeySequence("Ctrl+0"), self, activated=self._reset_zoom_if_reading)
        QShortcut(QKeySequence("Left"), self, activated=self._prev_page_shortcut)
        QShortcut(QKeySequence("Right"), self, activated=self._next_page_shortcut)
        QShortcut(QKeySequence("PgUp"), self, activated=self._prev_page_shortcut)
        QShortcut(QKeySequence("PgDown"), self, activated=self._next_page_shortcut)

    def _sync_initial_library(self) -> None:
        if not self._library_service.get_all_items():
            for recent in reversed(self._recent_books_service.get_recent_books()):
                path = Path(recent.file_path)
                if path.is_file():
                    self._library_service.add_file(path)

    def _apply_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        style_path = DARK_STYLE_PATH if self._theme == "dark" else LIGHT_STYLE_PATH
        if style_path.exists():
            self.setStyleSheet(style_path.read_text(encoding="utf-8"))
        self._drive_view.set_theme_icon(self._theme)
        self._toolbar.set_theme_icon(self._theme)
        self._inspector.help_panel.set_theme(self._theme)
        self._inspector.help_panel.set_settings(self._ai_chat_service.get_settings())
        self._settings_store.set("theme", self._theme)

    def _toggle_theme(self) -> None:
        self._apply_theme("dark" if self._theme == "light" else "light")

    # ------------------------------------------------------------------
    # Drive Library actions
    # ------------------------------------------------------------------

    def _show_drive_view(self) -> None:
        self._stack.setCurrentIndex(0)
        self._refresh_drive_view()

    def _open_file_dialog(self) -> None:
        selected_file, _ = QFileDialog.getOpenFileName(
            self,
            "Open Document",
            str(Path.home()),
            SUPPORTED_FILE_FILTER,
        )
        if selected_file:
            self._open_document_from_path(selected_file)

    def _import_folder_dialog(self) -> None:
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "Import Documents Folder",
            str(Path.home()),
        )
        if not selected_dir:
            return
        added = self._library_service.import_directory(Path(selected_dir))
        self._refresh_drive_view()
        if added == 0:
            QMessageBox.information(
                self,
                APP_NAME,
                "No new supported documents (PDF, EPUB, XPS, CBZ, FB2) were found in that folder.",
            )

    def _create_new_folder(self) -> None:
        folder_name, accepted = QInputDialog.getText(self, "New Folder", "Folder name:")
        if accepted and folder_name.strip():
            created = self._library_service.create_folder(folder_name)
            self._active_folder = created
            self._active_section = "library"
            self._refresh_drive_view()

    def _delete_folder(self, folder_name: str) -> None:
        reply = QMessageBox.question(
            self,
            "Delete Folder",
            f'Delete folder "{folder_name}"? Documents inside will stay in My Library.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._library_service.delete_folder(folder_name)
        if self._active_folder == folder_name:
            self._active_folder = ""
        self._refresh_drive_view()

    def _move_document_to_folder(self, document_id: str) -> None:
        folders = ["(No Folder)", *self._library_service.get_folders()]
        choice, accepted = QInputDialog.getItem(
            self,
            "Move to Folder",
            "Select destination folder:",
            folders,
            0,
            True,
        )
        if not accepted:
            return
        target = "" if choice == "(No Folder)" else choice.strip()
        self._library_service.move_to_folder(document_id, target)
        self._refresh_drive_view()

    def _toggle_library_star(self, document_id: str) -> None:
        self._library_service.toggle_starred(document_id)
        self._refresh_drive_view()

    def _delete_drive_document(self, document_id: str, section: str) -> None:
        if section == "recent":
            self._recent_books_service.remove_recent_book(document_id)
        else:
            reply = QMessageBox.question(
                self,
                "Remove Document",
                "Remove this document from your Drive Library? (Your file on disk will NOT be deleted.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            self._library_service.remove_item(document_id)
            self._recent_books_service.remove_recent_book(document_id)
            self._progress_store.delete_progress(document_id)
            self._bookmark_service.delete_bookmarks_for_document(document_id)
            self._ai_chat_service.delete_history_for_document(document_id)
            self._delete_cached_thumbnail(document_id)
        self._refresh_drive_view()

    def _clear_drive_section(self, section: str) -> None:
        if section == "recent":
            reply = QMessageBox.question(
                self,
                "Clear Recent History",
                "Clear all recent reading history?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._recent_books_service.clear_recent_books()
        elif section == "bookmarks":
            reply = QMessageBox.question(
                self,
                "Clear All Bookmarks",
                "Delete all saved bookmarks across all documents?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._bookmark_service.clear_all_bookmarks()
                if self._reader_service.current_document is not None:
                    self._refresh_bookmarks()
        elif section == "library":
            reply = QMessageBox.question(
                self,
                "Clear Drive Library",
                "Remove all documents and folders from Drive Library? (Files on disk will NOT be deleted.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._library_service.clear_library()
        self._refresh_drive_view()

    def _on_drive_section_changed(self, section: str) -> None:
        self._active_section = section
        if section != "library":
            self._active_folder = ""
        self._refresh_drive_view()

    def _on_drive_folder_changed(self, folder: str) -> None:
        self._active_section = "library"
        self._active_folder = folder
        self._refresh_drive_view()

    def _on_drive_search_changed(self, query: str) -> None:
        self._drive_search_query = query
        self._refresh_drive_view()

    def _on_drive_sort_changed(self, sort_by: str) -> None:
        self._sort_by = sort_by
        self._settings_store.set("sort_by", sort_by)
        self._refresh_drive_view()

    def _on_drive_view_mode_changed(self, mode: str) -> None:
        self._view_mode = mode
        self._settings_store.set("view_mode", mode)

    def _open_bookmark_from_drive(self, file_path: str, page_index: int) -> None:
        if self._open_document_from_path(file_path):
            self._jump_to_page(page_index)

    def _delete_bookmark_from_drive(self, document_id: str, bookmark_id: str) -> None:
        self._bookmark_service.delete_bookmark_by_id(document_id, bookmark_id)
        if (
            self._reader_service.current_document is not None
            and self._reader_service.current_document.document_id == document_id
        ):
            self._refresh_bookmarks()
        self._refresh_drive_view()

    def _refresh_drive_view(self) -> None:
        all_library = self._library_service.get_all_items()
        self._drive_view.set_summary_count(len(all_library))
        self._drive_view.set_folders(self._library_service.get_folders(), self._active_folder)

        all_progress = self._progress_store.get_all_progress()
        recent_list = self._recent_books_service.get_recent_books()
        recent_map = {item.document_id: item for item in recent_list}
        library_map = {item.document_id: item for item in all_library}

        if self._active_section == "bookmarks":
            bm_entries: list[GlobalBookmarkEntry] = []
            query = self._drive_search_query.strip().lower()
            for doc_id, bookmarks in self._bookmark_service.get_all_bookmarks().items():
                lib_item = library_map.get(doc_id)
                rec_item = recent_map.get(doc_id)
                doc_title = (
                    lib_item.title
                    if lib_item
                    else (rec_item.title if rec_item else "Unknown Document")
                )
                file_path = (
                    lib_item.file_path
                    if lib_item
                    else (rec_item.file_path if rec_item else "")
                )
                if not file_path:
                    prog = all_progress.get(doc_id)
                    if prog:
                        file_path = prog.file_path
                for bm in bookmarks:
                    if query and query not in bm.label.lower() and query not in doc_title.lower():
                        continue
                    bm_entries.append(
                        GlobalBookmarkEntry(
                            bookmark=bm,
                            document_title=doc_title,
                            file_path=file_path,
                        )
                    )
            self._drive_view.set_global_bookmarks(bm_entries)
            return

        entries: list[DriveDocumentEntry] = []
        if self._active_section == "recent":
            query = self._drive_search_query.strip().lower()
            for rec in recent_list:
                if query and query not in rec.title.lower() and query not in rec.file_format.lower():
                    continue
                lib = library_map.get(rec.document_id)
                entries.append(
                    DriveDocumentEntry(
                        document_id=rec.document_id,
                        file_path=rec.file_path,
                        title=rec.title,
                        file_format=rec.file_format,
                        folder=lib.folder if lib else "",
                        starred=lib.starred if lib else False,
                        timestamp=rec.last_opened_at,
                        file_size_bytes=lib.file_size_bytes if lib else 0,
                        progress=all_progress.get(rec.document_id),
                    )
                )
            title = "Recent Reading History"
        else:
            folder_filter = self._active_folder if (self._active_section == "library" and self._active_folder) else None
            items = self._library_service.get_items(
                folder=folder_filter,
                starred_only=(self._active_section == "starred"),
                search_query=self._drive_search_query,
            )
            for item in items:
                rec = recent_map.get(item.document_id)
                prog = all_progress.get(item.document_id)
                timestamp = (
                    (rec.last_opened_at if rec else "")
                    or (prog.updated_at if prog else "")
                    or item.added_at
                )
                entries.append(
                    DriveDocumentEntry(
                        document_id=item.document_id,
                        file_path=item.file_path,
                        title=item.title,
                        file_format=item.file_format,
                        folder=item.folder,
                        starred=item.starred,
                        timestamp=timestamp,
                        file_size_bytes=item.file_size_bytes,
                        progress=prog,
                    )
                )

            if self._active_section == "starred":
                title = "Starred Documents"
            elif self._active_section == "library":
                title = f"My Library — {self._active_folder}" if self._active_folder else "My Library"
            else:
                title = "Home — LOOkiN Drive"

        entries = self._sort_entries(entries)
        self._drive_view.set_documents(
            section=self._active_section,
            title=title,
            entries=entries,
        )
        self._schedule_missing_thumbnails(entries)

    def _sort_entries(self, entries: list[DriveDocumentEntry]) -> list[DriveDocumentEntry]:
        if self._sort_by == "title":
            return sorted(entries, key=lambda e: e.title.lower())
        if self._sort_by == "size":
            return sorted(entries, key=lambda e: -e.file_size_bytes)
        return sorted(entries, key=lambda e: e.timestamp or "", reverse=True)

    def _schedule_missing_thumbnails(self, entries: list[DriveDocumentEntry]) -> None:
        pool = QThreadPool.globalInstance()
        for entry in entries[:24]:
            thumb_path = THUMBNAILS_DIR / f"{entry.document_id}.png"
            if thumb_path.exists() or entry.document_id in self._thumbnail_in_flight:
                continue
            path = Path(entry.file_path)
            if not path.is_file():
                continue
            self._thumbnail_in_flight.add(entry.document_id)
            task = _ThumbnailTask(entry.document_id, path, thumb_path)
            task.signals.ready.connect(self._on_thumbnail_ready)
            pool.start(task)

    def _on_thumbnail_ready(self, document_id: str) -> None:
        self._thumbnail_in_flight.discard(document_id)
        self._drive_view.refresh_card_thumbnail(document_id)

    def _delete_cached_thumbnail(self, document_id: str) -> None:
        thumb_path = THUMBNAILS_DIR / f"{document_id}.png"
        if thumb_path.exists():
            try:
                thumb_path.unlink()
            except OSError:
                pass

    # ------------------------------------------------------------------
    # Document Reader actions
    # ------------------------------------------------------------------

    def _open_document_from_path(self, file_path: str) -> bool:
        path = Path(file_path)
        password: str | None = None

        while True:
            try:
                image = self._reader_service.open_document(path, password=password)
                self._active_password = password
                break
            except PasswordRequiredError as exc:
                entered, accepted = QInputDialog.getText(
                    self,
                    "Password Required",
                    f"{exc}\nEnter password for {path.name}:",
                    QLineEdit.EchoMode.Password,
                )
                if not accepted:
                    return False
                password = entered
            except PdfReaderError as exc:
                self._show_error(str(exc))
                return False

        document = self._reader_service.current_document
        if document is not None:
            self._recent_books_service.record_opened_book(document)
            self._library_service.ensure_document_in_library(document)
            self._search_service.set_document(document)
            self._display_page(image, reset_scroll=True)
            self._refresh_bookmarks()
            self._toolbar.clear_search()
            self._inspector.search_panel.set_history(self._search_service.get_history())
            self._inspector.search_panel.clear_results()
            self._inspector.chapters_panel.set_chapters([])
            self._refresh_ai_chat()
            self._start_background_index(document, query="")
            self._stack.setCurrentIndex(1)
        return True

    def _start_background_index(self, document: PdfDocument, query: str) -> None:
        if self._index_worker is not None and self._index_worker.isRunning():
            self._index_worker.wait(200)

        worker = _SearchIndexWorker(document, self._active_password, query, self)
        worker.finished_index.connect(self._on_index_ready)
        worker.failed_index.connect(self._on_index_failed)
        self._index_worker = worker
        worker.start()

    def _on_index_ready(
        self,
        document_id: str,
        page_text: dict,
        chapters: list,
        pending_query: str,
    ) -> None:
        active = self._reader_service.current_document
        if active is None or active.document_id != document_id:
            return
        self._search_service._cache = _SearchIndexCache(
            document_id=document_id,
            page_text=page_text,
            chapters=chapters,
        )
        self._inspector.chapters_panel.set_chapters(chapters)
        if pending_query.strip():
            self._execute_cached_search(pending_query)

    def _on_index_failed(self, document_id: str, message: str) -> None:
        active = self._reader_service.current_document
        if active is None or active.document_id != document_id:
            return
        self._inspector.search_panel.clear_results()
        if message:
            self._show_error(f"Search indexing failed: {message}")

    def _show_previous_page(self) -> None:
        try:
            image = self._reader_service.previous_page()
            self._display_page(image, reset_scroll=True)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _show_next_page(self) -> None:
        try:
            image = self._reader_service.next_page()
            self._display_page(image, reset_scroll=True)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _jump_to_page(self, page_index: int) -> None:
        try:
            image = self._reader_service.go_to_page(page_index)
            self._display_page(image, reset_scroll=True)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _zoom_in(self) -> None:
        try:
            image = self._reader_service.zoom_in()
            self._display_page(image, reset_scroll=False)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _zoom_out(self) -> None:
        try:
            image = self._reader_service.zoom_out()
            self._display_page(image, reset_scroll=False)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _reset_zoom(self) -> None:
        try:
            image = self._reader_service.reset_zoom()
            self._display_page(image, reset_scroll=False)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _fit_width(self) -> None:
        try:
            image = self._reader_service.fit_to_width(self._viewer.viewport_width())
            self._display_page(image, reset_scroll=False)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _handle_wheel_zoom(self, direction: int) -> None:
        if self._reader_service.current_document is None:
            return
        if direction > 0:
            self._zoom_in()
        else:
            self._zoom_out()

    def _add_bookmark(self) -> None:
        document = self._reader_service.current_document
        if document is None:
            self._show_error("Open a document before adding a bookmark.")
            return
        default_label = f"Page {self._reader_service.current_page_index + 1}"
        label, accepted = QInputDialog.getText(
            self,
            "Add Bookmark",
            "Bookmark label:",
            text=default_label,
        )
        if not accepted:
            return
        try:
            self._bookmark_service.add_bookmark(
                document,
                self._reader_service.current_page_index,
                label=label,
            )
            self._refresh_bookmarks(animate_button=True)
            self._inspector.setVisible(True)
            self._toolbar.set_inspector_checked(True)
            self._inspector.show_bookmarks_tab()
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _rename_bookmark(self, bookmark_id: str, current_label: str) -> None:
        new_label, accepted = QInputDialog.getText(
            self,
            "Rename Bookmark",
            "Bookmark label:",
            text=current_label,
        )
        if not accepted:
            return
        try:
            self._bookmark_service.rename_bookmark(
                self._reader_service.current_document,
                bookmark_id,
                new_label,
            )
            self._refresh_bookmarks()
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _delete_bookmark(self, bookmark_id: str) -> None:
        response = QMessageBox.question(
            self,
            "Delete Bookmark",
            "Delete the selected bookmark?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return
        try:
            self._bookmark_service.delete_bookmark(
                self._reader_service.current_document,
                bookmark_id,
            )
            self._refresh_bookmarks()
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _clear_document_bookmarks(self) -> None:
        document = self._reader_service.current_document
        if document is None:
            return
        response = QMessageBox.question(
            self,
            "Clear Bookmarks",
            f'Delete all bookmarks in "{document.title}"?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return
        try:
            self._bookmark_service.clear_document_bookmarks(document)
            self._refresh_bookmarks()
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _toggle_bookmark_pin(self, bookmark_id: str, pinned: bool) -> None:
        try:
            self._bookmark_service.set_bookmark_pinned(
                self._reader_service.current_document,
                bookmark_id,
                pinned,
            )
            self._refresh_bookmarks()
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _run_smart_search(self, query: str) -> None:
        document = self._reader_service.current_document
        if document is None:
            self._show_error("Open a document before using smart search.")
            return
        cleaned = query.strip()
        if not cleaned:
            self._inspector.search_panel.clear_results()
            return

        self._inspector.setVisible(True)
        self._toolbar.set_inspector_checked(True)
        self._inspector.show_search_tab()

        cache = self._search_service._cache
        if cache is not None and cache.document_id == document.document_id:
            self._execute_cached_search(cleaned)
        else:
            self._inspector.search_panel.set_searching(cleaned)
            self._start_background_index(document, query=cleaned)

    def _execute_cached_search(self, query: str) -> None:
        try:
            results = self._search_service.search(query, record_history=True)
            self._inspector.search_panel.set_history(self._search_service.get_history())
            self._inspector.search_panel.set_results(results, query=query)
        except PdfReaderError as exc:
            self._show_error(str(exc))

    def _run_history_search(self, query: str) -> None:
        self._toolbar.set_search_text(query)
        self._run_smart_search(query)

    def _delete_search_history_item(self, query: str) -> None:
        updated = self._search_service.delete_history_item(query)
        self._inspector.search_panel.set_history(updated)

    def _clear_search_history(self) -> None:
        self._search_service.clear_history()
        self._inspector.search_panel.set_history([])

    def _handle_search_text_changed(self, text: str) -> None:
        if not text.strip():
            self._inspector.search_panel.clear_results()

    def _toggle_inspector(self) -> None:
        visible = not self._inspector.isVisible()
        self._inspector.setVisible(visible)
        self._toolbar.set_inspector_checked(visible)

    def _display_page(self, image: QImage, reset_scroll: bool) -> None:
        self._viewer.set_page_image(image, reset_scroll=reset_scroll)
        self._refresh_reader_chrome()

    def _refresh_reader_chrome(self) -> None:
        document = self._reader_service.current_document
        self._toolbar.update_state(
            can_add_bookmark=document is not None,
            can_search=document is not None,
            can_zoom=document is not None,
            zoom_label=self._reader_service.zoom_label(),
            document_title=document.title if document else "No document open",
            file_format=document.file_format if document else "",
        )
        self._navigation_controls.update_state(
            current_page=self._reader_service.current_page_index,
            total_pages=self._reader_service.total_pages,
            can_go_previous=self._reader_service.can_go_previous(),
            can_go_next=self._reader_service.can_go_next(),
        )
        self._sync_bookmark_visual_state()

    def _refresh_bookmarks(self, animate_button: bool = False) -> None:
        bookmarks = self._bookmark_service.get_bookmarks(self._reader_service.current_document)
        self._inspector.bookmarks_panel.set_bookmarks(bookmarks)
        self._sync_bookmark_visual_state(bookmarks, animate=animate_button)

    def _sync_bookmark_visual_state(
        self,
        bookmarks: list | None = None,
        animate: bool = False,
    ) -> None:
        document = self._reader_service.current_document
        if document is None:
            is_bookmarked = False
        else:
            if bookmarks is None:
                bookmarks = self._bookmark_service.get_bookmarks(document)
            current_page = self._reader_service.current_page_index
            is_bookmarked = any(bm.page_index == current_page for bm in bookmarks)
        self._toolbar.set_page_bookmarked(is_bookmarked, animate=animate)

    # ------------------------------------------------------------------
    # Shortcut helpers
    # ------------------------------------------------------------------

    def _focus_active_search(self) -> None:
        if self._stack.currentIndex() == 0:
            self._drive_view._search_input.setFocus()
            self._drive_view._search_input.selectAll()
        elif self._reader_service.current_document is not None:
            self._toolbar.focus_search()

    def _add_bookmark_if_reading(self) -> None:
        if self._stack.currentIndex() == 1 and self._reader_service.current_document is not None:
            self._add_bookmark()

    def _zoom_in_if_reading(self) -> None:
        if self._stack.currentIndex() == 1 and self._reader_service.current_document is not None:
            self._zoom_in()

    def _zoom_out_if_reading(self) -> None:
        if self._stack.currentIndex() == 1 and self._reader_service.current_document is not None:
            self._zoom_out()

    def _reset_zoom_if_reading(self) -> None:
        if self._stack.currentIndex() == 1 and self._reader_service.current_document is not None:
            self._reset_zoom()

    def _prev_page_shortcut(self) -> None:
        if self._stack.currentIndex() == 1 and self._reader_service.can_go_previous():
            self._show_previous_page()

    def _next_page_shortcut(self) -> None:
        if self._stack.currentIndex() == 1 and self._reader_service.can_go_next():
            self._show_next_page()

    def _show_error(self, message: str) -> None:
        QMessageBox.warning(self, APP_NAME, message)

    # ------------------------------------------------------------------
    # Help AI Chat actions
    # ------------------------------------------------------------------

    def _refresh_ai_chat(self) -> None:
        document = self._reader_service.current_document
        self._inspector.help_panel.set_settings(self._ai_chat_service.get_settings())
        self._inspector.help_panel.set_document_state(
            has_document=document is not None,
            page_count=document.page_count if document else 0,
        )
        self._inspector.help_panel.set_messages(self._ai_chat_service.get_messages(document))

    def _open_ai_settings_dialog(self) -> None:
        dialog = AiSettingsDialog(self._ai_chat_service.get_settings(), self)
        if dialog.exec() == AiSettingsDialog.DialogCode.Accepted:
            try:
                self._ai_chat_service.save_settings(dialog.get_settings())
                self._refresh_ai_chat()
            except PdfReaderError as exc:
                self._show_error(str(exc))

    def _ask_ai_question(self, question: str) -> None:
        self._start_ai_request(
            mode="question",
            user_prompt=question,
            context_label=f"Page {self._reader_service.current_page_index + 1}",
        )

    def _run_ai_quick_action(self, mode: str) -> None:
        page_num = self._reader_service.current_page_index + 1
        if mode == "page":
            prompt = f"Summarize and explain Page {page_num} clearly with key takeaways."
            label = f"Page {page_num}"
        elif mode == "chapter":
            prompt = (
                "Summarize this chapter clearly with its main ideas, key terms, "
                "and bullet-point takeaways. Cite page numbers."
            )
            label = "Current Chapter"
        else:
            prompt = (
                "Provide a clear overview and structured summary of this document, "
                "including its main topics and key takeaways. Cite page numbers."
            )
            label = "Full Document"
        self._start_ai_request(mode=mode, user_prompt=prompt, context_label=label)

    def _start_ai_request(self, *, mode: str, user_prompt: str, context_label: str) -> None:
        document = self._reader_service.current_document
        if document is None:
            self._show_error("Open a document before using the AI Help assistant.")
            return

        settings = self._ai_chat_service.get_settings()
        if not settings.is_configured():
            self._open_ai_settings_dialog()
            settings = self._ai_chat_service.get_settings()
            if not settings.is_configured():
                return

        if self._ai_worker is not None and self._ai_worker.isRunning():
            return

        prior_history = self._ai_chat_service.get_messages(document)
        self._ai_chat_service.add_message(document, "user", user_prompt, context_label=context_label)
        self._inspector.help_panel.set_messages(self._ai_chat_service.get_messages(document))
        self._inspector.help_panel.set_busy(True, f"Thinking with {settings.model}...")

        cache = self._search_service._cache
        cached_text = cache.page_text if (cache and cache.document_id == document.document_id) else None
        cached_chapters = cache.chapters if (cache and cache.document_id == document.document_id) else None

        worker = _AiChatWorker(
            ai_service=self._ai_chat_service,
            settings=settings,
            document=document,
            password=self._active_password,
            current_page_index=self._reader_service.current_page_index,
            cached_page_text=cached_text,
            cached_chapters=cached_chapters,
            mode=mode,
            user_prompt=user_prompt,
            history=prior_history,
            parent=self,
        )
        worker.reply_ready.connect(self._on_ai_reply_ready)
        worker.reply_failed.connect(self._on_ai_reply_failed)
        self._ai_worker = worker
        worker.start()

    def _on_ai_reply_ready(self, document_id: str, reply_text: str, context_label: str) -> None:
        self._inspector.help_panel.set_busy(False)
        active = self._reader_service.current_document
        if active is None or active.document_id != document_id:
            return
        self._ai_chat_service.add_message(active, "assistant", reply_text, context_label=context_label)
        self._inspector.help_panel.set_messages(self._ai_chat_service.get_messages(active))

    def _on_ai_reply_failed(self, document_id: str, error_message: str) -> None:
        self._inspector.help_panel.set_busy(False)
        active = self._reader_service.current_document
        if active is None or active.document_id != document_id:
            return
        self._show_error(error_message)

    def _delete_ai_chat_message(self, message_id: str) -> None:
        document = self._reader_service.current_document
        if document is None:
            return
        self._ai_chat_service.delete_message(document, message_id)
        self._inspector.help_panel.set_messages(self._ai_chat_service.get_messages(document))

    def _clear_ai_chat_history(self) -> None:
        document = self._reader_service.current_document
        if document is None:
            return
        reply = QMessageBox.question(
            self,
            "Clear AI Chat History",
            f'Delete all AI chat messages for "{document.title}"?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._ai_chat_service.clear_document_history(document)
        self._inspector.help_panel.set_messages([])

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._index_worker is not None and self._index_worker.isRunning():
            self._index_worker.wait(500)
        if self._ai_worker is not None and self._ai_worker.isRunning():
            self._ai_worker.wait(500)
        self._reader_service.close()
        super().closeEvent(event)
