from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from src.models.chapter_result import ChapterResult


CHAPTER_PAGE_ROLE = Qt.ItemDataRole.UserRole


class ChaptersPanel(QFrame):
    """Displays the document's Table of Contents or detected chapters."""

    chapter_selected = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ChaptersPanel")

        self._heading = QLabel("Chapters & Contents")
        self._heading.setObjectName("PanelHeading")

        self._list = QListWidget()
        self._list.setObjectName("ChaptersList")
        self._list.itemClicked.connect(self._handle_item_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(self._heading)
        layout.addWidget(self._list, 1)

        self.set_chapters([])

    def set_chapters(self, chapters: list[ChapterResult]) -> None:
        self._list.clear()

        if not chapters:
            item = QListWidgetItem("No table of contents or chapters detected")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self._list.addItem(item)
            return

        for chapter in chapters:
            indent = "  " * max(0, chapter.level - 1)
            page_num = chapter.start_page_index + 1
            item = QListWidgetItem(f"{indent}{chapter.title}  (p. {page_num})")
            item.setToolTip(f"{chapter.title} — {chapter.page_range_label()}")
            item.setData(CHAPTER_PAGE_ROLE, chapter.start_page_index)
            self._list.addItem(item)

    def _handle_item_clicked(self, item: QListWidgetItem) -> None:
        page_index = item.data(CHAPTER_PAGE_ROLE)
        if isinstance(page_index, int):
            self.chapter_selected.emit(page_index)
