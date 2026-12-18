from __future__ import annotations

from typing import TypeAlias

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models.chapter_result import ChapterResult
from src.models.search_result import SearchResult


SearchPanelItem: TypeAlias = SearchResult | ChapterResult


class SearchResultsPanel(QFrame):
    page_selected = pyqtSignal(int)
    clear_results_requested = pyqtSignal()
    history_query_selected = pyqtSignal(str)
    history_item_deleted = pyqtSignal(str)
    history_cleared = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SearchResultsPanel")

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        self._heading = QLabel("Search Results")
        self._heading.setObjectName("PanelHeading")
        self._clear_results_btn = QPushButton("Clear")
        self._clear_results_btn.setObjectName("GhostButton")
        self._clear_results_btn.setToolTip("Delete current search results")
        self._clear_results_btn.clicked.connect(self._on_clear_results_clicked)
        header_row.addWidget(self._heading)
        header_row.addStretch(1)
        header_row.addWidget(self._clear_results_btn)

        self._status_label = QLabel("")
        self._status_label.setObjectName("MutedLabel")
        self._status_label.setVisible(False)

        # Recent search history section (deletable per item or all at once)
        self._history_container = QWidget()
        history_outer = QVBoxLayout(self._history_container)
        history_outer.setContentsMargins(0, 0, 0, 0)
        history_outer.setSpacing(6)

        history_header = QHBoxLayout()
        history_header.setContentsMargins(0, 0, 0, 0)
        history_title = QLabel("Recent Searches")
        history_title.setObjectName("SectionSubheading")
        self._clear_history_btn = QPushButton("Clear History")
        self._clear_history_btn.setObjectName("GhostButton")
        self._clear_history_btn.clicked.connect(self.history_cleared.emit)
        history_header.addWidget(history_title)
        history_header.addStretch(1)
        history_header.addWidget(self._clear_history_btn)

        self._history_chips_widget = QWidget()
        self._history_chips_layout = QHBoxLayout(self._history_chips_widget)
        self._history_chips_layout.setContentsMargins(0, 0, 0, 0)
        self._history_chips_layout.setSpacing(6)

        self._history_scroll = QScrollArea()
        self._history_scroll.setObjectName("HistoryScrollArea")
        self._history_scroll.setWidgetResizable(True)
        self._history_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._history_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._history_scroll.setFixedHeight(38)
        self._history_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._history_scroll.setWidget(self._history_chips_widget)

        history_outer.addLayout(history_header)
        history_outer.addWidget(self._history_scroll)

        self._tree = QTreeWidget()
        self._tree.setObjectName("SearchResultsTree")
        self._tree.setHeaderLabels(["Match", "Details"])
        self._tree.setRootIsDecorated(True)
        self._tree.setWordWrap(True)
        self._tree.itemClicked.connect(self._handle_item_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addLayout(header_row)
        layout.addWidget(self._status_label)
        layout.addWidget(self._history_container)
        layout.addWidget(self._tree, 1)

        self.set_history([])
        self.set_results([])

    def set_searching(self, query: str) -> None:
        self._status_label.setText(f'Searching for "{query}"...')
        self._status_label.setVisible(True)
        self._clear_results_btn.setEnabled(False)

    def set_history(self, queries: list[str]) -> None:
        while self._history_chips_layout.count():
            child = self._history_chips_layout.takeAt(0)
            if child.widget() is not None:
                child.widget().deleteLater()

        self._history_container.setVisible(bool(queries))
        for query in queries:
            chip = QFrame()
            chip.setObjectName("SearchHistoryChip")
            chip_layout = QHBoxLayout(chip)
            chip_layout.setContentsMargins(8, 2, 4, 2)
            chip_layout.setSpacing(4)

            query_btn = QPushButton(query)
            query_btn.setObjectName("ChipLabelButton")
            query_btn.setToolTip(f'Search "{query}"')
            query_btn.clicked.connect(lambda _=False, q=query: self.history_query_selected.emit(q))

            del_btn = QPushButton("×")
            del_btn.setObjectName("ChipDeleteButton")
            del_btn.setToolTip(f'Delete "{query}" from search history')
            del_btn.clicked.connect(lambda _=False, q=query: self.history_item_deleted.emit(q))

            chip_layout.addWidget(query_btn)
            chip_layout.addWidget(del_btn)
            self._history_chips_layout.addWidget(chip)

        self._history_chips_layout.addStretch(1)

    def set_results(self, results: list[SearchPanelItem], query: str = "") -> None:
        self._tree.clear()
        self._status_label.setVisible(False)

        if not results:
            self._clear_results_btn.setEnabled(False)
            self._add_empty_state(
                f'No matches for "{query}"' if query else "Type a page number, chapter, or text to search"
            )
            return

        self._clear_results_btn.setEnabled(True)
        page_jump_results = [
            result for result in results if isinstance(result, SearchResult) and result.result_type == "page_jump"
        ]
        chapter_results = [result for result in results if isinstance(result, ChapterResult)]
        text_results = [
            result for result in results if isinstance(result, SearchResult) and result.result_type == "text"
        ]

        if page_jump_results:
            group = self._add_group("Page Jump")
            for result in page_jump_results:
                self._add_search_result(group, result)

        if chapter_results:
            group = self._add_group(f"Chapters ({len(chapter_results)})")
            for chapter in chapter_results:
                self._add_chapter_result(group, chapter)

        if text_results:
            group = self._add_group(f"Text Matches ({len(text_results)})")
            for result in text_results:
                self._add_search_result(group, result)

        self._tree.expandAll()

    def clear_results(self) -> None:
        self.set_results([])

    def _on_clear_results_clicked(self) -> None:
        self.clear_results()
        self.clear_results_requested.emit()

    def _add_empty_state(self, message: str) -> None:
        item = QTreeWidgetItem([message, ""])
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setFirstColumnSpanned(True)
        self._tree.addTopLevelItem(item)

    def _add_group(self, label: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem([label, ""])
        item.setFirstColumnSpanned(True)
        self._tree.addTopLevelItem(item)
        return item

    def _add_search_result(self, parent: QTreeWidgetItem, result: SearchResult) -> None:
        item = QTreeWidgetItem([result.title, result.subtitle])
        item.setToolTip(1, result.subtitle)
        item.setData(0, Qt.ItemDataRole.UserRole, result.page_index)
        parent.addChild(item)

    def _add_chapter_result(self, parent: QTreeWidgetItem, chapter: ChapterResult) -> None:
        chapter_item = QTreeWidgetItem([chapter.title, chapter.page_range_label()])
        chapter_item.setToolTip(0, chapter.title)
        chapter_item.setData(0, Qt.ItemDataRole.UserRole, chapter.start_page_index)
        parent.addChild(chapter_item)

    def _handle_item_clicked(self, item: QTreeWidgetItem) -> None:
        page_index = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(page_index, int):
            self.page_selected.emit(page_index)
