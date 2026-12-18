from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox, QWidget


class NavigationControls(QFrame):
    """Sleek bottom pill bar for page-by-page and direct page number navigation."""

    previous_requested = pyqtSignal()
    next_requested = pyqtSignal()
    page_jump_requested = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BottomNavBar")

        self._pill = QFrame()
        self._pill.setObjectName("NavigationPill")

        self._previous_button = QPushButton("◀  Prev")
        self._previous_button.setObjectName("PillNavButton")

        self._page_spin = QSpinBox()
        self._page_spin.setObjectName("PageJumpSpin")
        self._page_spin.setMinimum(1)
        self._page_spin.setMaximum(1)
        self._page_spin.setKeyboardTracking(False)
        self._page_spin.setToolTip("Enter page number and press Enter")

        self._total_label = QLabel("/ -")
        self._total_label.setObjectName("PageTotalLabel")

        self._next_button = QPushButton("Next  ▶")
        self._next_button.setObjectName("PillNavButton")

        self._previous_button.clicked.connect(self.previous_requested.emit)
        self._next_button.clicked.connect(self.next_requested.emit)
        self._page_spin.editingFinished.connect(self._emit_page_jump)

        pill_layout = QHBoxLayout(self._pill)
        pill_layout.setContentsMargins(10, 6, 10, 6)
        pill_layout.setSpacing(10)
        pill_layout.addWidget(self._previous_button)
        pill_layout.addWidget(QLabel("Page"))
        pill_layout.addWidget(self._page_spin)
        pill_layout.addWidget(self._total_label)
        pill_layout.addWidget(self._next_button)

        outer_layout = QHBoxLayout(self)
        outer_layout.setContentsMargins(16, 8, 16, 12)
        outer_layout.addStretch(1)
        outer_layout.addWidget(self._pill)
        outer_layout.addStretch(1)

        self.update_state(current_page=0, total_pages=0, can_go_previous=False, can_go_next=False)

    def update_state(
        self,
        *,
        current_page: int,
        total_pages: int,
        can_go_previous: bool,
        can_go_next: bool,
    ) -> None:
        has_doc = total_pages > 0
        self._previous_button.setEnabled(can_go_previous)
        self._next_button.setEnabled(can_go_next)
        self._page_spin.setEnabled(has_doc)

        self._page_spin.blockSignals(True)
        if has_doc:
            self._page_spin.setRange(1, total_pages)
            self._page_spin.setValue(current_page + 1)
            self._total_label.setText(f"/ {total_pages}")
        else:
            self._page_spin.setRange(1, 1)
            self._page_spin.setValue(1)
            self._total_label.setText("/ -")
        self._page_spin.blockSignals(False)

    def _emit_page_jump(self) -> None:
        if not self._page_spin.isEnabled():
            return
        self.page_jump_requested.emit(self._page_spin.value() - 1)
