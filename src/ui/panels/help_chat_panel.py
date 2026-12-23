from __future__ import annotations

import html
import math
import re

from PyQt6.QtCore import QPointF, QSize, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from src.models.chat_message import ChatMessage
from src.services.ai_chat_service import AiSettings


_PAGE_REF_RE = re.compile(
    r"\b(?:pages?|pp?\.)\s*(\d{1,5})\b",
    re.IGNORECASE,
)
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_CODE_RE = re.compile(r"`([^`]+)`")


def format_chat_message_html(text: str, page_count: int = 0) -> str:
    """Safely escape text, apply lightweight markdown, and linkify 'Page N' references."""
    escaped = html.escape(text)
    lines = escaped.splitlines()
    rendered_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("### "):
            content = _inline_format(stripped[4:], page_count)
            rendered_lines.append(f"<b>{content}</b>")
        elif stripped.startswith("## "):
            content = _inline_format(stripped[3:], page_count)
            rendered_lines.append(f"<b>{content}</b>")
        elif stripped.startswith(("- ", "* ")):
            content = _inline_format(stripped[2:], page_count)
            rendered_lines.append(f"&bull;&nbsp;{content}")
        else:
            rendered_lines.append(_inline_format(line, page_count))
    return "<br>".join(rendered_lines)


def _inline_format(escaped_line: str, page_count: int) -> str:
    formatted = _CODE_RE.sub(r"<code>\1</code>", escaped_line)
    formatted = _BOLD_RE.sub(r"<b>\1</b>", formatted)

    def _replace_page(match: re.Match[str]) -> str:
        page_num = int(match.group(1))
        if page_num < 1 or (page_count > 0 and page_num > page_count):
            return match.group(0)
        return f'<a href="page:{page_num - 1}">{match.group(0)}</a>'

    return _PAGE_REF_RE.sub(_replace_page, formatted)


def _build_gear_icon(color_hex: str, size: int = 36) -> QIcon:
    """Draw a crisp antialiased vector gear icon for the Help settings button."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    cx, cy = size / 2.0, size / 2.0
    teeth = 8
    outer_r = size * 0.42
    mid_r = size * 0.31
    inner_r = size * 0.145
    tooth_half = math.pi / (teeth * 2.5)

    gear_path = QPainterPath()
    for i in range(teeth):
        angle = (i * math.tau) / teeth
        a0 = angle - tooth_half * 1.45
        a1 = angle - tooth_half * 0.85
        a2 = angle + tooth_half * 0.85
        a3 = angle + tooth_half * 1.45
        pts = [
            QPointF(cx + math.cos(a0) * mid_r, cy + math.sin(a0) * mid_r),
            QPointF(cx + math.cos(a1) * outer_r, cy + math.sin(a1) * outer_r),
            QPointF(cx + math.cos(a2) * outer_r, cy + math.sin(a2) * outer_r),
            QPointF(cx + math.cos(a3) * mid_r, cy + math.sin(a3) * mid_r),
        ]
        if i == 0:
            gear_path.moveTo(pts[0])
        else:
            gear_path.lineTo(pts[0])
        for pt in pts[1:]:
            gear_path.lineTo(pt)
    gear_path.closeSubpath()

    hole_path = QPainterPath()
    hole_path.addEllipse(QPointF(cx, cy), inner_r, inner_r)
    final_path = gear_path.subtracted(hole_path)

    color = QColor(color_hex)
    painter.setBrush(color)
    painter.setPen(QPen(color, 0.5))
    painter.drawPath(final_path)
    painter.end()
    return QIcon(pixmap)


class HelpChatPanel(QFrame):
    """AI Help tab for summarizing, explaining, and asking questions about the open document."""

    question_submitted = pyqtSignal(str)
    quick_action_requested = pyqtSignal(str)  # "page" | "chapter" | "document"
    settings_requested = pyqtSignal()
    clear_chat_requested = pyqtSignal()
    delete_message_requested = pyqtSignal(str)  # message_id
    page_reference_clicked = pyqtSignal(int)  # 0-based page_index

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HelpChatPanel")

        self._theme = "light"
        self._page_count = 0
        self._has_document = False
        self._busy = False
        self._messages: list[ChatMessage] = []
        self._settings = AiSettings()

        # Header row
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(6)

        heading = QLabel("Help")
        heading.setObjectName("PanelHeading")

        self._settings_btn = QPushButton()
        self._settings_btn.setObjectName("HelpSettingsButton")
        self._settings_btn.setIcon(_build_gear_icon("#334155"))
        self._settings_btn.setIconSize(QSize(18, 18))
        self._settings_btn.setToolTip("Set API Key")
        self._settings_btn.setFixedSize(32, 32)
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.clicked.connect(self.settings_requested.emit)

        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setObjectName("DangerGhostButton")
        self._clear_btn.setToolTip("Delete chat history for this document")
        self._clear_btn.clicked.connect(self.clear_chat_requested.emit)

        header_row.addWidget(heading)
        header_row.addStretch(1)
        header_row.addWidget(self._settings_btn)
        header_row.addWidget(self._clear_btn)

        # Provider / model badge
        self._provider_badge = QLabel("")
        self._provider_badge.setObjectName("AiProviderBadge")
        self._provider_badge.setWordWrap(True)

        # Quick summarize buttons
        quick_row = QHBoxLayout()
        quick_row.setContentsMargins(0, 0, 0, 0)
        quick_row.setSpacing(6)

        self._sum_page_btn = QPushButton("Page")
        self._sum_page_btn.setObjectName("QuickActionButton")
        self._sum_page_btn.setToolTip("Summarize and explain the current page")
        self._sum_page_btn.clicked.connect(lambda: self.quick_action_requested.emit("page"))

        self._sum_chapter_btn = QPushButton("Chapter")
        self._sum_chapter_btn.setObjectName("QuickActionButton")
        self._sum_chapter_btn.setToolTip("Summarize the current chapter")
        self._sum_chapter_btn.clicked.connect(lambda: self.quick_action_requested.emit("chapter"))

        self._sum_doc_btn = QPushButton("Document")
        self._sum_doc_btn.setObjectName("QuickActionButton")
        self._sum_doc_btn.setToolTip("Summarize the full document")
        self._sum_doc_btn.clicked.connect(lambda: self.quick_action_requested.emit("document"))

        quick_label = QLabel("Summarize:")
        quick_label.setObjectName("MutedLabel")
        quick_row.addWidget(quick_label)
        quick_row.addWidget(self._sum_page_btn)
        quick_row.addWidget(self._sum_chapter_btn)
        quick_row.addWidget(self._sum_doc_btn)
        quick_row.addStretch(1)

        # Chat transcript
        self._transcript = QTextBrowser()
        self._transcript.setObjectName("HelpChatBrowser")
        self._transcript.setOpenLinks(False)
        self._transcript.setOpenExternalLinks(False)
        self._transcript.anchorClicked.connect(self._on_anchor_clicked)

        # Status label
        self._status_label = QLabel("")
        self._status_label.setObjectName("MutedLabel")
        self._status_label.setVisible(False)

        # Input row
        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(6)

        self._input = QLineEdit()
        self._input.setObjectName("HelpChatInput")
        self._input.setPlaceholderText("Ask about this page or document...")
        self._input.returnPressed.connect(self._emit_question)

        self._send_btn = QPushButton("Send")
        self._send_btn.clicked.connect(self._emit_question)

        input_row.addWidget(self._input, 1)
        input_row.addWidget(self._send_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.addLayout(header_row)
        layout.addWidget(self._provider_badge)
        layout.addLayout(quick_row)
        layout.addWidget(self._transcript, 1)
        layout.addWidget(self._status_label)
        layout.addLayout(input_row)

        self._refresh_controls()
        self._render_messages()

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        icon_color = "#cbd5e1" if self._theme == "dark" else "#334155"
        self._settings_btn.setIcon(_build_gear_icon(icon_color))
        self._render_messages()

    def set_settings(self, settings: AiSettings) -> None:
        self._settings = settings
        if settings.is_configured():
            self._provider_badge.setText(f"{settings.provider_label()}  •  {settings.model}")
        else:
            self._provider_badge.setText("API key not set — click the settings icon to add one")
        self._render_messages()

    def set_document_state(self, has_document: bool, page_count: int) -> None:
        self._has_document = has_document
        self._page_count = max(0, page_count)
        self._refresh_controls()
        self._render_messages()

    def set_messages(self, messages: list[ChatMessage]) -> None:
        self._messages = list(messages)
        self._refresh_controls()
        self._render_messages()

    def set_busy(self, busy: bool, status_text: str = "") -> None:
        self._busy = busy
        self._status_label.setText(status_text)
        self._status_label.setVisible(busy and bool(status_text))
        self._refresh_controls()

    def _refresh_controls(self) -> None:
        enabled = self._has_document and not self._busy
        self._sum_page_btn.setEnabled(enabled)
        self._sum_chapter_btn.setEnabled(enabled)
        self._sum_doc_btn.setEnabled(enabled)
        self._input.setEnabled(enabled)
        self._send_btn.setEnabled(enabled)
        self._clear_btn.setEnabled(bool(self._messages) and not self._busy)

    def _emit_question(self) -> None:
        text = self._input.text().strip()
        if not text or not self._has_document or self._busy:
            return
        self._input.clear()
        self.question_submitted.emit(text)

    def _on_anchor_clicked(self, url: QUrl) -> None:
        scheme = url.scheme()
        if scheme == "page":
            raw_index = url.path().lstrip("/") or url.host()
            if raw_index.isdigit():
                self.page_reference_clicked.emit(int(raw_index))
        elif scheme == "delete":
            message_id = url.path().lstrip("/") or url.host()
            if message_id:
                self.delete_message_requested.emit(message_id)
        elif scheme == "settings":
            self.settings_requested.emit()

    def _render_messages(self) -> None:
        is_dark = self._theme == "dark"
        text_color = "#e5e7eb" if is_dark else "#1f2937"
        muted_color = "#9ca3af" if is_dark else "#6b7280"
        user_bg = "#1e3a5f" if is_dark else "#e8f0fe"
        assistant_bg = "#202631" if is_dark else "#f8fafc"
        border_color = "#2f3847" if is_dark else "#e2e8f0"
        link_color = "#60a5fa" if is_dark else "#1d4ed8"
        del_color = "#f87171" if is_dark else "#dc2626"

        if not self._messages:
            if not self._has_document:
                empty = "Open a PDF or document to start asking questions or summarizing."
            elif not self._settings.is_configured():
                empty = (
                    f'Click <a href="settings:open" style="color:{link_color};"><b>Settings</b></a> '
                    "to add your API key and start summarizing or asking questions."
                )
            else:
                empty = (
                    "Ask anything about this document, or use the <b>Summarize: Page / Chapter / Document</b> "
                    "buttons above. Click any <b>Page N</b> reference in replies to jump right to it."
                )
            self._transcript.setHtml(
                f"""
                <html><body style="color:{muted_color}; font-family:'Segoe UI', sans-serif; font-size:12px;">
                  <div style="padding:14px; text-align:center; line-height:1.5;">
                    {empty}
                  </div>
                </body></html>
                """
            )
            return

        blocks: list[str] = []
        for msg in self._messages:
            is_user = msg.role == "user"
            bg = user_bg if is_user else assistant_bg
            role_label = "You" if is_user else "LOOkiN Help"
            ctx_html = (
                f' <span style="color:{muted_color}; font-size:10px;">• {html.escape(msg.context_label)}</span>'
                if msg.context_label
                else ""
            )
            body_html = format_chat_message_html(msg.content, self._page_count)
            blocks.append(
                f"""
                <table width="100%" cellspacing="0" cellpadding="8"
                       style="background-color:{bg}; border:1px solid {border_color};
                              border-radius:8px; margin-bottom:8px;">
                  <tr>
                    <td>
                      <div style="margin-bottom:4px;">
                        <b style="color:{link_color if not is_user else text_color}; font-size:11px;">{role_label}</b>{ctx_html}
                        &nbsp;&nbsp;<a href="delete:{html.escape(msg.message_id)}"
                           style="color:{del_color}; font-size:10px; text-decoration:none;">Delete</a>
                      </div>
                      <div style="color:{text_color}; font-size:12px; line-height:1.45;">
                        {body_html}
                      </div>
                    </td>
                  </tr>
                </table>
                """
            )

        self._transcript.setHtml(
            f"""
            <html>
              <head>
                <style>
                  a {{ color: {link_color}; text-decoration: underline; }}
                  code {{ font-family: Consolas, monospace; font-size: 11px; }}
                </style>
              </head>
              <body style="font-family:'Segoe UI', sans-serif; color:{text_color};">
                {''.join(blocks)}
              </body>
            </html>
            """
        )
        scrollbar = self._transcript.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
