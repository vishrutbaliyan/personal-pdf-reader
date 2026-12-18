from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.config.paths import THUMBNAILS_DIR
from src.models.bookmark import Bookmark
from src.models.reading_progress import ReadingProgress
from src.utils.file_utils import format_file_size
from src.utils.time_utils import format_relative_time


@dataclass(frozen=True)
class DriveDocumentEntry:
    document_id: str
    file_path: str
    title: str
    file_format: str
    folder: str
    starred: bool
    timestamp: str
    file_size_bytes: int
    progress: ReadingProgress | None = None


@dataclass(frozen=True)
class GlobalBookmarkEntry:
    bookmark: Bookmark
    document_title: str
    file_path: str


class DocumentCard(QFrame):
    """Google Drive-style card showing document cover preview, progress, and quick actions."""

    open_requested = pyqtSignal(str)
    star_toggled = pyqtSignal(str)
    delete_requested = pyqtSignal(str)
    move_folder_requested = pyqtSignal(str)

    def __init__(
        self,
        entry: DriveDocumentEntry,
        section: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._entry = entry
        self._section = section
        self.setObjectName("DocumentCard")
        self.setFixedSize(224, 304)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        # Cover thumbnail area
        self._thumb_frame = QFrame()
        self._thumb_frame.setObjectName("CardThumbnailFrame")
        self._thumb_frame.setFixedHeight(148)
        thumb_layout = QVBoxLayout(self._thumb_frame)
        thumb_layout.setContentsMargins(6, 6, 6, 6)

        self._thumb_label = QLabel()
        self._thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb_label.setObjectName("CardThumbnailLabel")
        self._load_thumbnail()
        thumb_layout.addWidget(self._thumb_label)

        # Top badge + quick buttons row
        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(4)

        format_badge = QLabel(entry.file_format or "PDF")
        format_badge.setObjectName("CardFormatBadge")
        meta_row.addWidget(format_badge)

        if entry.folder:
            folder_badge = QLabel(entry.folder)
            folder_badge.setObjectName("CardFolderBadge")
            folder_badge.setMaximumWidth(86)
            meta_row.addWidget(folder_badge)

        meta_row.addStretch(1)

        if section != "recent":
            star_btn = QPushButton("★" if entry.starred else "☆")
            star_btn.setObjectName("CardStarButton" if entry.starred else "CardIconButton")
            star_btn.setToolTip("Remove star" if entry.starred else "Add star")
            star_btn.setFixedSize(26, 26)
            star_btn.clicked.connect(lambda: self.star_toggled.emit(entry.document_id))
            meta_row.addWidget(star_btn)

        delete_btn = QPushButton("×")
        delete_btn.setObjectName("CardDeleteButton")
        delete_btn.setToolTip(
            "Remove from Recent History" if section == "recent" else "Remove from Drive Library"
        )
        delete_btn.setFixedSize(26, 26)
        delete_btn.clicked.connect(lambda: self.delete_requested.emit(entry.document_id))
        meta_row.addWidget(delete_btn)

        # Title
        title_label = QLabel(entry.title)
        title_label.setObjectName("CardTitle")
        title_label.setWordWrap(True)
        title_label.setMaximumHeight(40)
        title_label.setToolTip(f"{entry.title}\n{entry.file_path}")

        # Subtitle
        parts: list[str] = []
        if entry.file_size_bytes > 0:
            parts.append(format_file_size(entry.file_size_bytes))
        if entry.timestamp:
            parts.append(format_relative_time(entry.timestamp))
        subtitle_label = QLabel(" • ".join(parts) if parts else Path(entry.file_path).name)
        subtitle_label.setObjectName("CardSubtitle")

        # Progress bar
        progress_widget = QWidget()
        prog_layout = QVBoxLayout(progress_widget)
        prog_layout.setContentsMargins(0, 0, 0, 0)
        prog_layout.setSpacing(3)

        if entry.progress is not None:
            pct = entry.progress.progress_percent()
            page_num = entry.progress.page_index + 1
            if entry.progress.total_pages > 0:
                prog_text = f"Page {page_num} / {entry.progress.total_pages} ({pct}%)"
            else:
                prog_text = f"Last read: Page {page_num}"
            prog_label = QLabel(prog_text)
            prog_label.setObjectName("CardProgressLabel")
            prog_layout.addWidget(prog_label)

            if entry.progress.total_pages > 0:
                bar = QProgressBar()
                bar.setObjectName("CardProgressBar")
                bar.setRange(0, 100)
                bar.setValue(pct)
                bar.setTextVisible(False)
                bar.setFixedHeight(5)
                prog_layout.addWidget(bar)
        else:
            prog_label = QLabel("Not opened yet")
            prog_label.setObjectName("CardProgressLabel")
            prog_layout.addWidget(prog_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(7)
        layout.addWidget(self._thumb_frame)
        layout.addLayout(meta_row)
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        layout.addStretch(1)
        layout.addWidget(progress_widget)

    def document_id(self) -> str:
        return self._entry.document_id

    def refresh_thumbnail(self) -> None:
        self._load_thumbnail()

    def _load_thumbnail(self) -> None:
        thumb_path = THUMBNAILS_DIR / f"{self._entry.document_id}.png"
        if thumb_path.exists():
            pixmap = QPixmap(str(thumb_path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    196,
                    136,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._thumb_label.setPixmap(scaled)
                self._thumb_label.setText("")
                return
        self._thumb_label.setPixmap(QPixmap())
        self._thumb_label.setText(self._entry.file_format or "DOC")

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_requested.emit(self._entry.file_path)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:  # type: ignore[override]
        menu = QMenu(self)
        open_action = menu.addAction("Open Document")
        move_action = None
        star_action = None
        if self._section != "recent":
            star_action = menu.addAction("Remove Star" if self._entry.starred else "Add Star")
            move_action = menu.addAction("Move to Folder...")
        remove_label = "Remove from Recent" if self._section == "recent" else "Remove from Library"
        remove_action = menu.addAction(remove_label)

        chosen = menu.exec(event.globalPos())
        if chosen == open_action:
            self.open_requested.emit(self._entry.file_path)
        elif star_action is not None and chosen == star_action:
            self.star_toggled.emit(self._entry.document_id)
        elif move_action is not None and chosen == move_action:
            self.move_folder_requested.emit(self._entry.document_id)
        elif chosen == remove_action:
            self.delete_requested.emit(self._entry.document_id)


class DriveView(QWidget):
    """Google Drive-inspired workspace for managing and opening books, PDFs, and bookmarks."""

    open_file_dialog_requested = pyqtSignal()
    add_folder_dialog_requested = pyqtSignal()
    new_folder_requested = pyqtSignal()
    delete_folder_requested = pyqtSignal(str)
    document_open_requested = pyqtSignal(str)
    document_star_toggled = pyqtSignal(str)
    document_delete_requested = pyqtSignal(str, str)  # document_id, section
    document_move_folder_requested = pyqtSignal(str)
    clear_section_requested = pyqtSignal(str)  # section: recent, library, bookmarks
    section_changed = pyqtSignal(str)
    folder_filter_changed = pyqtSignal(str)
    search_changed = pyqtSignal(str)
    sort_changed = pyqtSignal(str)
    view_mode_changed = pyqtSignal(str)
    theme_toggle_requested = pyqtSignal()
    bookmark_open_requested = pyqtSignal(str, int)  # file_path, page_index
    bookmark_delete_requested = pyqtSignal(str, str)  # document_id, bookmark_id

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DriveView")

        self._current_section = "home"
        self._current_folder = ""
        self._view_mode = "grid"
        self._entries: list[DriveDocumentEntry] = []
        self._cards: dict[str, DocumentCard] = {}

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_sidebar())
        root_layout.addWidget(self._build_main_area(), 1)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("DriveSidebar")
        sidebar.setFixedWidth(236)

        brand_title = QLabel("DriveRead")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("Books, PDFs & Docs")
        brand_sub.setObjectName("MutedLabel")

        self._add_file_btn = QPushButton("＋  Open / Add File")
        self._add_file_btn.setObjectName("PrimaryPillButton")
        self._add_file_btn.clicked.connect(self.open_file_dialog_requested.emit)

        self._add_folder_btn = QPushButton("Import Folder...")
        self._add_folder_btn.setObjectName("SecondaryButton")
        self._add_folder_btn.clicked.connect(self.add_folder_dialog_requested.emit)

        self._nav_buttons: dict[str, QPushButton] = {}
        nav_defs = [
            ("home", "🏠  Home"),
            ("library", "📁  My Library"),
            ("recent", "🕒  Recent History"),
            ("starred", "⭐  Starred"),
            ("bookmarks", "🔖  All Bookmarks"),
        ]
        nav_container = QVBoxLayout()
        nav_container.setContentsMargins(0, 0, 0, 0)
        nav_container.setSpacing(4)
        for key, label in nav_defs:
            btn = QPushButton(label)
            btn.setObjectName("NavItemButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self._select_section(k))
            self._nav_buttons[key] = btn
            nav_container.addWidget(btn)
        self._nav_buttons["home"].setChecked(True)

        folders_header = QHBoxLayout()
        folders_header.setContentsMargins(0, 8, 0, 0)
        folders_title = QLabel("FOLDERS")
        folders_title.setObjectName("SidebarGroupTitle")
        new_folder_btn = QPushButton("＋")
        new_folder_btn.setObjectName("GhostButton")
        new_folder_btn.setToolTip("Create new folder")
        new_folder_btn.clicked.connect(self.new_folder_requested.emit)
        folders_header.addWidget(folders_title)
        folders_header.addStretch(1)
        folders_header.addWidget(new_folder_btn)

        self._folders_list = QListWidget()
        self._folders_list.setObjectName("FoldersList")
        self._folders_list.itemClicked.connect(self._on_folder_clicked)
        self._folders_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._folders_list.customContextMenuRequested.connect(self._on_folder_context_menu)

        self._summary_label = QLabel("0 documents")
        self._summary_label.setObjectName("MutedLabel")

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(brand_title)
        layout.addWidget(brand_sub)
        layout.addSpacing(4)
        layout.addWidget(self._add_file_btn)
        layout.addWidget(self._add_folder_btn)
        layout.addSpacing(6)
        layout.addLayout(nav_container)
        layout.addLayout(folders_header)
        layout.addWidget(self._folders_list, 1)
        layout.addWidget(self._summary_label)

        return sidebar

    def _build_main_area(self) -> QWidget:
        container = QWidget()
        container.setObjectName("DriveMainArea")

        # Top Drive Header
        header = QFrame()
        header.setObjectName("DriveHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 12, 20, 12)
        header_layout.setSpacing(10)

        self._search_input = QLineEdit()
        self._search_input.setObjectName("DriveSearchInput")
        self._search_input.setPlaceholderText("Search books, PDFs, or folders...")
        self._search_input.textChanged.connect(self._on_search_text_changed)

        self._clear_search_btn = QPushButton("×")
        self._clear_search_btn.setObjectName("IconClearButton")
        self._clear_search_btn.setToolTip("Clear search")
        self._clear_search_btn.setEnabled(False)
        self._clear_search_btn.clicked.connect(self._search_input.clear)

        self._sort_combo = QComboBox()
        self._sort_combo.setObjectName("DriveCombo")
        self._sort_combo.addItem("Sort: Last opened", "recent")
        self._sort_combo.addItem("Sort: Title A–Z", "title")
        self._sort_combo.addItem("Sort: File size", "size")
        self._sort_combo.currentIndexChanged.connect(
            lambda: self.sort_changed.emit(str(self._sort_combo.currentData()))
        )

        self._grid_btn = QPushButton("Grid")
        self._grid_btn.setObjectName("SegmentButton")
        self._grid_btn.setCheckable(True)
        self._grid_btn.setChecked(True)
        self._grid_btn.clicked.connect(lambda: self._set_view_mode("grid"))

        self._list_btn = QPushButton("List")
        self._list_btn.setObjectName("SegmentButton")
        self._list_btn.setCheckable(True)
        self._list_btn.clicked.connect(lambda: self._set_view_mode("list"))

        self._theme_btn = QPushButton("🌙")
        self._theme_btn.setObjectName("IconButton")
        self._theme_btn.setToolTip("Toggle Light / Dark theme")
        self._theme_btn.clicked.connect(self.theme_toggle_requested.emit)

        header_layout.addWidget(self._search_input, 1)
        header_layout.addWidget(self._clear_search_btn)
        header_layout.addWidget(self._sort_combo)
        header_layout.addWidget(self._grid_btn)
        header_layout.addWidget(self._list_btn)
        header_layout.addWidget(self._theme_btn)

        # Sub-header bar (title + count + clear button)
        sub_bar = QHBoxLayout()
        sub_bar.setContentsMargins(24, 14, 24, 6)
        sub_bar.setSpacing(10)
        self._section_title = QLabel("Home")
        self._section_title.setObjectName("SectionHeading")
        self._count_label = QLabel("")
        self._count_label.setObjectName("MutedLabel")

        self._clear_section_btn = QPushButton("Clear All")
        self._clear_section_btn.setObjectName("DangerGhostButton")
        self._clear_section_btn.clicked.connect(
            lambda: self.clear_section_requested.emit(self._current_section)
        )

        sub_bar.addWidget(self._section_title)
        sub_bar.addWidget(self._count_label)
        sub_bar.addStretch(1)
        sub_bar.addWidget(self._clear_section_btn)

        # Content stack: 0 = Grid, 1 = List, 2 = Bookmarks Table, 3 = Empty State
        self._content_stack = QStackedWidget()

        # 0: Grid ScrollArea
        self._grid_host = QWidget()
        self._grid_host.setObjectName("DriveGridHost")
        self._grid_layout = QGridLayout(self._grid_host)
        self._grid_layout.setContentsMargins(24, 8, 24, 24)
        self._grid_layout.setSpacing(16)
        self._grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        self._grid_scroll = QScrollArea()
        self._grid_scroll.setObjectName("DriveScrollArea")
        self._grid_scroll.setWidgetResizable(True)
        self._grid_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._grid_scroll.setWidget(self._grid_host)

        # 1: List Table
        self._list_table = QTableWidget(0, 6)
        self._list_table.setObjectName("DriveTable")
        self._list_table.setHorizontalHeaderLabels(
            ["Document", "Format", "Folder", "Progress", "Updated", "Actions"]
        )
        self._list_table.verticalHeader().setVisible(False)
        self._list_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._list_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._list_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5):
            self._list_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self._list_table.cellDoubleClicked.connect(self._on_table_double_clicked)

        list_wrapper = QWidget()
        list_layout = QVBoxLayout(list_wrapper)
        list_layout.setContentsMargins(24, 8, 24, 24)
        list_layout.addWidget(self._list_table)

        # 2: Global Bookmarks Table
        self._bookmarks_table = QTableWidget(0, 5)
        self._bookmarks_table.setObjectName("DriveTable")
        self._bookmarks_table.setHorizontalHeaderLabels(
            ["Document", "Bookmark Label", "Page", "Pinned", "Actions"]
        )
        self._bookmarks_table.verticalHeader().setVisible(False)
        self._bookmarks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._bookmarks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._bookmarks_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._bookmarks_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4):
            self._bookmarks_table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )

        bm_wrapper = QWidget()
        bm_layout = QVBoxLayout(bm_wrapper)
        bm_layout.setContentsMargins(24, 8, 24, 24)
        bm_layout.addWidget(self._bookmarks_table)

        # 3: Empty state
        empty_widget = QWidget()
        empty_layout = QVBoxLayout(empty_widget)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(10)
        self._empty_title = QLabel("Your Drive is empty")
        self._empty_title.setObjectName("EmptyStateTitle")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_subtitle = QLabel("Click '+ Open / Add File' or 'Import Folder...' to add PDFs and books.")
        self._empty_subtitle.setObjectName("MutedLabel")
        self._empty_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_btn = QPushButton("＋  Add Your First Document")
        empty_btn.setObjectName("PrimaryPillButton")
        empty_btn.clicked.connect(self.open_file_dialog_requested.emit)
        empty_layout.addWidget(self._empty_title)
        empty_layout.addWidget(self._empty_subtitle)
        empty_layout.addSpacing(6)
        empty_layout.addWidget(empty_btn, 0, Qt.AlignmentFlag.AlignCenter)

        self._content_stack.addWidget(self._grid_scroll)
        self._content_stack.addWidget(list_wrapper)
        self._content_stack.addWidget(bm_wrapper)
        self._content_stack.addWidget(empty_widget)

        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(header)
        outer.addLayout(sub_bar)
        outer.addWidget(self._content_stack, 1)

        return container

    def set_theme_icon(self, theme: str) -> None:
        self._theme_btn.setText("☀" if theme == "dark" else "🌙")

    def set_summary_count(self, total_library_docs: int) -> None:
        noun = "document" if total_library_docs == 1 else "documents"
        self._summary_label.setText(f"{total_library_docs} {noun} in library")

    def set_folders(self, folders: list[str], selected_folder: str) -> None:
        self._current_folder = selected_folder
        self._folders_list.clear()

        all_item = QListWidgetItem("All Folders")
        all_item.setData(Qt.ItemDataRole.UserRole, "")
        self._folders_list.addItem(all_item)

        selected_row = 0
        for idx, folder in enumerate(folders, start=1):
            item = QListWidgetItem(f"📂  {folder}")
            item.setData(Qt.ItemDataRole.UserRole, folder)
            self._folders_list.addItem(item)
            if folder == selected_folder:
                selected_row = idx

        self._folders_list.setCurrentRow(selected_row)

    def set_view_mode(self, mode: str) -> None:
        self._view_mode = mode if mode in ("grid", "list") else "grid"
        self._grid_btn.setChecked(self._view_mode == "grid")
        self._list_btn.setChecked(self._view_mode == "list")
        if self._current_section != "bookmarks":
            self._render_entries()

    def set_sort_mode(self, sort_by: str) -> None:
        index = self._sort_combo.findData(sort_by)
        if index >= 0:
            self._sort_combo.blockSignals(True)
            self._sort_combo.setCurrentIndex(index)
            self._sort_combo.blockSignals(False)

    def set_documents(
        self,
        *,
        section: str,
        title: str,
        entries: list[DriveDocumentEntry],
    ) -> None:
        self._current_section = section
        self._entries = entries
        self._section_title.setText(title)
        noun = "item" if len(entries) == 1 else "items"
        self._count_label.setText(f"({len(entries)} {noun})")

        can_clear = section in ("recent", "library") and bool(entries)
        self._clear_section_btn.setVisible(can_clear)
        self._clear_section_btn.setText(
            "Clear Recent History" if section == "recent" else "Clear Library"
        )
        self._sort_combo.setVisible(True)
        self._grid_btn.setVisible(True)
        self._list_btn.setVisible(True)

        self._render_entries()

    def set_global_bookmarks(self, entries: list[GlobalBookmarkEntry]) -> None:
        self._current_section = "bookmarks"
        self._section_title.setText("All Bookmarks")
        noun = "bookmark" if len(entries) == 1 else "bookmarks"
        self._count_label.setText(f"({len(entries)} {noun})")

        self._clear_section_btn.setVisible(bool(entries))
        self._clear_section_btn.setText("Clear All Bookmarks")
        self._sort_combo.setVisible(False)
        self._grid_btn.setVisible(False)
        self._list_btn.setVisible(False)

        if not entries:
            self._empty_title.setText("No saved bookmarks")
            self._empty_subtitle.setText("Bookmark pages while reading and they will appear here.")
            self._content_stack.setCurrentIndex(3)
            return

        self._bookmarks_table.setRowCount(len(entries))
        for row, item in enumerate(entries):
            bm = item.bookmark
            doc_item = QTableWidgetItem(item.document_title)
            doc_item.setToolTip(item.file_path)
            label_item = QTableWidgetItem(bm.label)
            page_item = QTableWidgetItem(f"Page {bm.page_index + 1}")
            pinned_item = QTableWidgetItem("📌 Pinned" if bm.pinned else "—")

            self._bookmarks_table.setItem(row, 0, doc_item)
            self._bookmarks_table.setItem(row, 1, label_item)
            self._bookmarks_table.setItem(row, 2, page_item)
            self._bookmarks_table.setItem(row, 3, pinned_item)

            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(6)

            open_btn = QPushButton("Open")
            open_btn.setObjectName("SmallPrimaryButton")
            open_btn.clicked.connect(
                lambda _=False, fp=item.file_path, pg=bm.page_index: self.bookmark_open_requested.emit(fp, pg)
            )
            del_btn = QPushButton("Delete")
            del_btn.setObjectName("SmallDangerButton")
            del_btn.clicked.connect(
                lambda _=False, did=bm.document_id, bid=bm.bookmark_id: self.bookmark_delete_requested.emit(
                    did, bid
                )
            )
            actions_layout.addWidget(open_btn)
            actions_layout.addWidget(del_btn)
            self._bookmarks_table.setCellWidget(row, 4, actions_widget)
            self._bookmarks_table.setRowHeight(row, 42)

        self._content_stack.setCurrentIndex(2)

    def refresh_card_thumbnail(self, document_id: str) -> None:
        card = self._cards.get(document_id)
        if card is not None:
            card.refresh_thumbnail()

    def _render_entries(self) -> None:
        self._cards.clear()
        while self._grid_layout.count():
            child = self._grid_layout.takeAt(0)
            if child.widget() is not None:
                child.widget().deleteLater()

        if not self._entries:
            if self._current_section == "recent":
                self._empty_title.setText("No recent reading history")
                self._empty_subtitle.setText("Documents you open will appear here for quick access.")
            elif self._current_section == "starred":
                self._empty_title.setText("No starred documents")
                self._empty_subtitle.setText("Click ☆ on any document card to star your favorites.")
            else:
                self._empty_title.setText("No matching documents")
                self._empty_subtitle.setText(
                    "Open a PDF/eBook or import a folder to build your Drive library."
                )
            self._content_stack.setCurrentIndex(3)
            return

        if self._view_mode == "grid":
            cols = max(1, (self.width() - 300) // 244)
            for index, entry in enumerate(self._entries):
                card = DocumentCard(entry, self._current_section)
                card.open_requested.connect(self.document_open_requested.emit)
                card.star_toggled.connect(self.document_star_toggled.emit)
                card.delete_requested.connect(
                    lambda did, sec=self._current_section: self.document_delete_requested.emit(did, sec)
                )
                card.move_folder_requested.connect(self.document_move_folder_requested.emit)
                row, col = divmod(index, cols)
                self._grid_layout.addWidget(card, row, col)
                self._cards[entry.document_id] = card
            self._content_stack.setCurrentIndex(0)
            return

        # List view
        self._list_table.setRowCount(len(self._entries))
        for row, entry in enumerate(self._entries):
            title_item = QTableWidgetItem(entry.title)
            title_item.setData(Qt.ItemDataRole.UserRole, entry.file_path)
            title_item.setToolTip(entry.file_path)
            fmt_item = QTableWidgetItem(entry.file_format)
            folder_item = QTableWidgetItem(entry.folder or "—")

            if entry.progress is not None and entry.progress.total_pages > 0:
                prog_str = (
                    f"Page {entry.progress.page_index + 1}/{entry.progress.total_pages} "
                    f"({entry.progress.progress_percent()}%)"
                )
            elif entry.progress is not None:
                prog_str = f"Page {entry.progress.page_index + 1}"
            else:
                prog_str = "Unread"
            prog_item = QTableWidgetItem(prog_str)
            time_item = QTableWidgetItem(
                format_relative_time(entry.timestamp) if entry.timestamp else "—"
            )

            self._list_table.setItem(row, 0, title_item)
            self._list_table.setItem(row, 1, fmt_item)
            self._list_table.setItem(row, 2, folder_item)
            self._list_table.setItem(row, 3, prog_item)
            self._list_table.setItem(row, 4, time_item)

            actions_widget = QWidget()
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(4, 2, 4, 2)
            actions_layout.setSpacing(6)
            actions_layout.setSizeConstraint(QHBoxLayout.SizeConstraint.SetMinimumSize)

            open_btn = QPushButton("Open")
            open_btn.setObjectName("SmallPrimaryButton")
            open_btn.clicked.connect(lambda _=False, fp=entry.file_path: self.document_open_requested.emit(fp))
            actions_layout.addWidget(open_btn)

            if self._current_section != "recent":
                star_btn = QPushButton("★" if entry.starred else "☆")
                star_btn.setObjectName("SmallSecondaryButton")
                star_btn.clicked.connect(
                    lambda _=False, did=entry.document_id: self.document_star_toggled.emit(did)
                )
                actions_layout.addWidget(star_btn)

            del_btn = QPushButton("Delete")
            del_btn.setObjectName("SmallDangerButton")
            del_btn.clicked.connect(
                lambda _=False, did=entry.document_id, sec=self._current_section: self.document_delete_requested.emit(
                    did, sec
                )
            )
            actions_layout.addWidget(del_btn)

            self._list_table.setCellWidget(row, 5, actions_widget)
            self._list_table.setRowHeight(row, 44)

        self._content_stack.setCurrentIndex(1)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self._current_section != "bookmarks" and self._view_mode == "grid" and self._entries:
            self._render_entries()

    def _select_section(self, section: str) -> None:
        for key, btn in self._nav_buttons.items():
            btn.setChecked(key == section)
        self.section_changed.emit(section)

    def _set_view_mode(self, mode: str) -> None:
        self.set_view_mode(mode)
        self.view_mode_changed.emit(mode)

    def _on_folder_clicked(self, item: QListWidgetItem) -> None:
        folder = str(item.data(Qt.ItemDataRole.UserRole) or "")
        self._select_section("library")
        self.folder_filter_changed.emit(folder)

    def _on_folder_context_menu(self, pos) -> None:
        item = self._folders_list.itemAt(pos)
        if item is None:
            return
        folder = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if not folder:
            return
        menu = QMenu(self)
        delete_action = menu.addAction(f'Delete Folder "{folder}"')
        if menu.exec(self._folders_list.mapToGlobal(pos)) == delete_action:
            self.delete_folder_requested.emit(folder)

    def _on_table_double_clicked(self, row: int, _col: int) -> None:
        item = self._list_table.item(row, 0)
        if item is not None:
            file_path = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(file_path, str):
                self.document_open_requested.emit(file_path)

    def _on_search_text_changed(self, text: str) -> None:
        self._clear_search_btn.setEnabled(bool(text.strip()))
        self.search_changed.emit(text)
