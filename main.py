from __future__ import annotations

import ctypes
import sys

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from src.config.app_config import APP_NAME
from src.config.paths import APP_ICON_ICO_PATH, APP_ICON_PNG_PATH
from src.ui.main_window import MainWindow


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LOOkiN.DocumentReader.1")
        except Exception:
            pass


def _load_app_icon() -> QIcon:
    for path in (APP_ICON_ICO_PATH, APP_ICON_PNG_PATH):
        if path.exists():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return QIcon()


def main() -> int:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app_icon = _load_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = MainWindow()
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
