from __future__ import annotations

import math

from PyQt6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QPushButton, QWidget


def paint_liquid_backdrop(
    painter: QPainter,
    rect: QRectF,
    *,
    radius: float,
    fill_progress: float,
    phase: float,
    base_color: QColor,
    dark_color: QColor,
    wave_back_color: QColor,
    wave_front_color: QColor,
    border_color: QColor,
) -> None:
    """Paint a rounded translucent button with a rising dark-blue liquid wave."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    clip_path = QPainterPath()
    clip_path.addRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    painter.setClipPath(clip_path)

    # Transparent blue base
    painter.fillPath(clip_path, base_color)

    clamped = max(0.0, min(1.0, fill_progress))
    if clamped > 0.005:
        width = rect.width()
        height = rect.height()
        surface_y = rect.bottom() - clamped * (height + 4.0)
        amp1 = 3.2 * (1.0 - max(0.0, (clamped - 0.85) / 0.15))
        amp2 = 2.4 * (1.0 - max(0.0, (clamped - 0.85) / 0.15))

        dark_path = QPainterPath()
        dark_path.moveTo(rect.left(), rect.bottom())
        step = max(3.0, width / 28.0)
        x = rect.left()
        while x <= rect.right() + step:
            nx = min(x, rect.right())
            y = surface_y + math.sin((nx * 0.06) + phase) * amp1
            dark_path.lineTo(nx, y)
            x += step
        dark_path.lineTo(rect.right(), rect.bottom())
        dark_path.closeSubpath()

        dark_grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        dark_grad.setColorAt(0.0, QColor(dark_color.red(), dark_color.green(), dark_color.blue(), 230))
        dark_grad.setColorAt(1.0, QColor(dark_color.red(), dark_color.green(), dark_color.blue(), 248))
        painter.fillPath(dark_path, dark_grad)

        if amp1 > 0.1:
            back_wave = QPainterPath()
            back_wave.moveTo(rect.left(), rect.bottom())
            x = rect.left()
            while x <= rect.right() + step:
                nx = min(x, rect.right())
                y = surface_y - 1.5 + math.sin((nx * 0.05) - phase * 0.9 + 1.4) * amp2
                back_wave.lineTo(nx, y)
                x += step
            back_wave.lineTo(rect.right(), rect.bottom())
            back_wave.closeSubpath()
            painter.fillPath(back_wave, wave_back_color)

            front_wave = QPainterPath()
            front_wave.moveTo(rect.left(), rect.bottom())
            x = rect.left()
            while x <= rect.right() + step:
                nx = min(x, rect.right())
                y = surface_y + 1.5 + math.cos((nx * 0.065) + phase * 1.15) * amp1
                front_wave.lineTo(nx, y)
                x += step
            front_wave.lineTo(rect.right(), rect.bottom())
            front_wave.closeSubpath()
            painter.fillPath(front_wave, wave_front_color)

    painter.setClipping(False)
    painter.setPen(QPen(border_color, 1.0))
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    painter.restore()


class LiquidBookmarkButton(QPushButton):
    """Bookmark button that fills with dark-blue liquid only when pressed to bookmark a page."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("☆ Bookmark", parent)
        self.setObjectName("LiquidBookmarkButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(118)

        self._bookmarked = False
        self._fill_progress = 0.0
        self._phase = 0.0

        self._fill_anim = QVariantAnimation(self)
        self._fill_anim.setDuration(680)
        self._fill_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fill_anim.valueChanged.connect(self._on_fill_changed)
        self._fill_anim.finished.connect(self._on_anim_finished)

        self._wave_timer = QTimer(self)
        self._wave_timer.setInterval(30)
        self._wave_timer.timeout.connect(self._advance_wave)

    def is_bookmarked(self) -> bool:
        return self._bookmarked

    def set_bookmarked(self, bookmarked: bool, animate: bool = False) -> None:
        self._bookmarked = bookmarked
        self._update_label()
        target = 1.0 if bookmarked else 0.0

        if not animate:
            self._fill_anim.stop()
            self._wave_timer.stop()
            self._fill_progress = target
            self.update()
            return

        # Restart liquid fill from 0 -> 1 on bookmark button press
        self._fill_anim.stop()
        self._fill_progress = 0.0 if bookmarked else self._fill_progress
        self._fill_anim.setStartValue(self._fill_progress)
        self._fill_anim.setEndValue(target)
        self._wave_timer.start()
        self._fill_anim.start()

    def _update_label(self) -> None:
        self.setText("★ Bookmarked" if self._bookmarked else "☆ Bookmark")

    def _on_fill_changed(self, value: object) -> None:
        self._fill_progress = float(value)
        self.update()

    def _on_anim_finished(self) -> None:
        self._wave_timer.stop()
        self.update()

    def _advance_wave(self) -> None:
        self._phase = (self._phase + 0.28) % (math.tau * 4)
        self.update()

    def hideEvent(self, event) -> None:  # type: ignore[override]
        super().hideEvent(event)
        self._wave_timer.stop()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())

        hovered = self.underMouse() and self.isEnabled()
        base_alpha = 54 if hovered else 36
        if not self.isEnabled():
            base_color = QColor(37, 99, 235, 16)
            border_color = QColor(59, 130, 246, 55)
        else:
            base_color = QColor(37, 99, 235, base_alpha)
            border_color = QColor(59, 130, 246, 165 if self._bookmarked else 115)

        paint_liquid_backdrop(
            painter,
            rect,
            radius=8.0,
            fill_progress=self._fill_progress,
            phase=self._phase,
            base_color=base_color,
            dark_color=QColor(10, 18, 36),
            wave_back_color=QColor(37, 99, 235, 120),
            wave_front_color=QColor(56, 189, 248, 85),
            border_color=border_color,
        )

        if not self.isEnabled():
            text_color = QColor(148, 163, 184)
        elif self._fill_progress > 0.45:
            text_color = QColor(224, 242, 254)
        else:
            text_color = QColor(37, 99, 235)

        painter.setPen(text_color)
        font = self.font()
        font.setWeight(font.Weight.DemiBold)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        painter.end()
