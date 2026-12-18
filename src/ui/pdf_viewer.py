from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap, QWheelEvent
from PyQt6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget


class PdfViewer(QWidget):
    """Scrollable document canvas that displays a rendered page with clean framing."""

    zoom_wheel_requested = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PdfViewer")

        self._page_label = QLabel("Open a document from your Drive to start reading")
        self._page_label.setObjectName("PdfPageCanvas")
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._scroll_area = QScrollArea()
        self._scroll_area.setObjectName("PdfScrollArea")
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll_area.setWidget(self._page_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._scroll_area)

    def set_page_image(self, image: QImage, reset_scroll: bool = True) -> None:
        pixmap = QPixmap.fromImage(image)
        self._page_label.setPixmap(pixmap)
        self._page_label.setText("")
        self._page_label.resize(pixmap.size())
        if reset_scroll:
            self._scroll_area.verticalScrollBar().setValue(0)
            self._scroll_area.horizontalScrollBar().setValue(0)

    def clear(self) -> None:
        self._page_label.clear()
        self._page_label.setText("Open a document from your Drive to start reading")

    def viewport_width(self) -> int:
        return self._scroll_area.viewport().width()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta != 0:
                self.zoom_wheel_requested.emit(1 if delta > 0 else -1)
                event.accept()
                return
        super().wheelEvent(event)
