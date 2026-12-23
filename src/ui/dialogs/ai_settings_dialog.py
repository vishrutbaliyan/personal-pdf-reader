from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.services.ai_chat_service import (
    DEFAULT_PROVIDER_CONFIG,
    PROVIDER_GEMINI,
    AiSettings,
)


class AiSettingsDialog(QDialog):
    """Minimal API key dialog for enabling the Help AI assistant."""

    def __init__(self, current: AiSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Help — API Key")
        self.setFixedWidth(400)
        self._current = current
        self._result_settings = current

        title_label = QLabel("API Key")
        title_label.setObjectName("PanelHeading")

        self._api_key_input = QLineEdit(current.api_key)
        self._api_key_input.setObjectName("HelpChatInput")
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_input.setPlaceholderText("Paste your API key here")

        self._show_key_btn = QPushButton("Show")
        self._show_key_btn.setObjectName("SecondaryButton")
        self._show_key_btn.setCheckable(True)
        self._show_key_btn.toggled.connect(self._toggle_key_visibility)

        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.setSpacing(8)
        key_row.addWidget(self._api_key_input, 1)
        key_row.addWidget(self._show_key_btn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        layout.addWidget(title_label)
        layout.addLayout(key_row)
        layout.addWidget(buttons)

        self._api_key_input.setFocus()

    def get_settings(self) -> AiSettings:
        return self._result_settings

    def _toggle_key_visibility(self, visible: bool) -> None:
        self._api_key_input.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self._show_key_btn.setText("Hide" if visible else "Show")

    def _on_save(self) -> None:
        api_key = self._api_key_input.text().strip()
        if not api_key:
            QMessageBox.warning(self, "API Key", "Please enter an API key.")
            return

        defaults = DEFAULT_PROVIDER_CONFIG[PROVIDER_GEMINI]
        provider = self._current.provider if self._current.provider in DEFAULT_PROVIDER_CONFIG else PROVIDER_GEMINI
        model = self._current.model or defaults["model"]
        base_url = self._current.base_url or defaults["base_url"]

        self._result_settings = AiSettings(
            provider=provider,
            api_key=api_key,
            model=model,
            base_url=base_url,
        )
        self.accept()
