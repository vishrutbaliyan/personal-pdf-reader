from __future__ import annotations

from PyQt6.QtWidgets import QFrame, QTabWidget, QVBoxLayout, QWidget

from src.ui.panels.bookmarks_panel import BookmarksPanel
from src.ui.panels.chapters_panel import ChaptersPanel
from src.ui.panels.search_results_panel import SearchResultsPanel


class InspectorDrawer(QFrame):
    """Tabbed right-side drawer in Reader mode for Search, Chapters, and Bookmarks."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("InspectorDrawer")
        self.setMinimumWidth(320)
        self.setMaximumWidth(400)

        self.search_panel = SearchResultsPanel()
        self.chapters_panel = ChaptersPanel()
        self.bookmarks_panel = BookmarksPanel()

        self._tabs = QTabWidget()
        self._tabs.setObjectName("InspectorTabs")
        self._tabs.addTab(self.search_panel, "Search")
        self._tabs.addTab(self.chapters_panel, "Chapters")
        self._tabs.addTab(self.bookmarks_panel, "Bookmarks")
        self._tabs.currentChanged.connect(self._on_tab_changed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._tabs)

    def show_search_tab(self) -> None:
        self._tabs.setCurrentWidget(self.search_panel)

    def show_chapters_tab(self) -> None:
        self._tabs.setCurrentWidget(self.chapters_panel)

    def show_bookmarks_tab(self) -> None:
        self._tabs.setCurrentWidget(self.bookmarks_panel)

    def _on_tab_changed(self, index: int) -> None:
        is_bookmarks = self._tabs.widget(index) is self.bookmarks_panel
        self.setProperty("bookmarksTabActive", "true" if is_bookmarks else "false")
        self.style().unpolish(self)
        self.style().polish(self)
