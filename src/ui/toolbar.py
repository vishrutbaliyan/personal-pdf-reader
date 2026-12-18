from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QWidget

from src.ui.panels.liquid_effects import LiquidBookmarkButton


class ReaderToolbar(QFrame):
    back_to_drive_requested = pyqtSignal()
    open_requested = pyqtSignal()
    bookmark_requested = pyqtSignal()
    zoom_in_requested = pyqtSignal()
    zoom_out_requested = pyqtSignal()
    reset_zoom_requested = pyqtSignal()
    fit_width_requested = pyqtSignal()
    smart_search_requested = pyqtSignal(str)
    search_text_changed = pyqtSignal(str)
    toggle_inspector_requested = pyqtSignal()
    theme_toggle_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ReaderToolbar")

        self._back_button = QPushButton("← Drive")
        self._back_button.setObjectName("SecondaryButton")
        self._back_button.setToolTip("Back to Drive Library (Esc)")

        self._open_button = QPushButton("Open")
        self._open_button.setObjectName("SecondaryButton")

        self._format_badge = QLabel("PDF")
        self._format_badge.setObjectName("FormatBadge")

        self._title_label = QLabel("No document open")
        self._title_label.setObjectName("DocumentTitle")
        self._title_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self._search_input = QLineEdit()
        self._search_input.setObjectName("SmartSearchInput")
        self._search_input.setPlaceholderText("Search page #, chapter, or text... (Ctrl+F)")
        self._search_input.setMinimumWidth(220)
        self._search_input.setMaximumWidth(320)

        self._search_button = QPushButton("Search")
        self._clear_search_button = QPushButton("×")
        self._clear_search_button.setObjectName("IconClearButton")
        self._clear_search_button.setToolTip("Clear search")

        self._zoom_out_button = QPushButton("−")
        self._zoom_out_button.setObjectName("SecondaryButton")
        self._reset_zoom_button = QPushButton("100%")
        self._reset_zoom_button.setObjectName("SecondaryButton")
        self._zoom_in_button = QPushButton("+")
        self._zoom_in_button.setObjectName("SecondaryButton")
        self._fit_width_button = QPushButton("Fit")
        self._fit_width_button.setObjectName("SecondaryButton")
        self._fit_width_button.setToolTip("Fit page to window width")

        self._bookmark_button = LiquidBookmarkButton()
        self._bookmark_button.setToolTip("Bookmark current page (Ctrl+B)")

        self._inspector_button = QPushButton("Panel")
        self._inspector_button.setObjectName("SecondaryButton")
        self._inspector_button.setCheckable(True)
        self._inspector_button.setChecked(True)
        self._inspector_button.setToolTip("Show / hide Search, Chapters & Bookmarks drawer")

        self._theme_button = QPushButton("🌙")
        self._theme_button.setObjectName("IconButton")
        self._theme_button.setToolTip("Toggle Light / Dark theme")

        self._back_button.clicked.connect(self.back_to_drive_requested.emit)
        self._open_button.clicked.connect(self.open_requested.emit)
        self._bookmark_button.clicked.connect(self.bookmark_requested.emit)
        self._search_button.clicked.connect(self._emit_search_requested)
        self._search_input.returnPressed.connect(self._emit_search_requested)
        self._search_input.textChanged.connect(self._handle_search_text_changed)
        self._clear_search_button.clicked.connect(self.clear_search)
        self._zoom_out_button.clicked.connect(self.zoom_out_requested.emit)
        self._reset_zoom_button.clicked.connect(self.reset_zoom_requested.emit)
        self._zoom_in_button.clicked.connect(self.zoom_in_requested.emit)
        self._fit_width_button.clicked.connect(self.fit_width_requested.emit)
        self._inspector_button.clicked.connect(self.toggle_inspector_requested.emit)
        self._theme_button.clicked.connect(self.theme_toggle_requested.emit)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)
        layout.addWidget(self._back_button)
        layout.addWidget(self._open_button)
        layout.addWidget(self._format_badge)
        layout.addWidget(self._title_label, 1)
        layout.addWidget(self._search_input)
        layout.addWidget(self._search_button)
        layout.addWidget(self._clear_search_button)
        layout.addWidget(self._zoom_out_button)
        layout.addWidget(self._reset_zoom_button)
        layout.addWidget(self._zoom_in_button)
        layout.addWidget(self._fit_width_button)
        layout.addWidget(self._bookmark_button)
        layout.addWidget(self._inspector_button)
        layout.addWidget(self._theme_button)

        self.update_state(
            can_add_bookmark=False,
            can_search=False,
            can_zoom=False,
            zoom_label="100%",
            document_title="No document open",
            file_format="",
        )

    def update_state(
        self,
        *,
        can_add_bookmark: bool,
        can_search: bool,
        can_zoom: bool,
        zoom_label: str,
        document_title: str,
        file_format: str,
    ) -> None:
        self._bookmark_button.setEnabled(can_add_bookmark)
        self._search_input.setEnabled(can_search)
        self._search_button.setEnabled(can_search)
        self._clear_search_button.setEnabled(can_search and bool(self._search_input.text().strip()))
        self._zoom_out_button.setEnabled(can_zoom)
        self._reset_zoom_button.setEnabled(can_zoom)
        self._zoom_in_button.setEnabled(can_zoom)
        self._fit_width_button.setEnabled(can_zoom)
        self._reset_zoom_button.setText(zoom_label)
        self._reset_zoom_button.setToolTip(f"Zoom {zoom_label} — click to reset to 100% (Ctrl+0)")
        self._title_label.setText(document_title)
        self._title_label.setToolTip(document_title)
        self._format_badge.setVisible(bool(file_format))
        self._format_badge.setText(file_format)

    def focus_search(self) -> None:
        self._search_input.setFocus()
        self._search_input.selectAll()

    def set_search_text(self, text: str) -> None:
        self._search_input.setText(text)

    def clear_search(self) -> None:
        self._search_input.clear()

    def set_inspector_checked(self, checked: bool) -> None:
        self._inspector_button.setChecked(checked)

    def set_page_bookmarked(self, bookmarked: bool, animate: bool = False) -> None:
        self._bookmark_button.set_bookmarked(bookmarked, animate=animate)

    def set_theme_icon(self, theme: str) -> None:
        self._theme_button.setText("☀" if theme == "dark" else "🌙")

    def _emit_search_requested(self) -> None:
        self.smart_search_requested.emit(self._search_input.text())

    def _handle_search_text_changed(self, text: str) -> None:
        self._clear_search_button.setEnabled(self._search_input.isEnabled() and bool(text.strip()))
        self.search_text_changed.emit(text)
