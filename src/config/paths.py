from __future__ import annotations

import sys
from pathlib import Path


def _resolve_bundle_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parents[2]


def _resolve_data_root(project_root: Path) -> Path:
    if getattr(sys, "frozen", False):
        return Path.home() / ".lookin" / "data"
    return project_root / "data"


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BUNDLE_ROOT = _resolve_bundle_root()
SRC_ROOT = BUNDLE_ROOT / "src"
DATA_DIR = _resolve_data_root(PROJECT_ROOT)
THUMBNAILS_DIR = DATA_DIR / "thumbnails"
STYLE_DIR = SRC_ROOT / "ui" / "styles"
ASSETS_DIR = SRC_ROOT / "assets"

PROGRESS_FILE_PATH = DATA_DIR / "progress.json"
BOOKMARKS_FILE_PATH = DATA_DIR / "bookmarks.json"
RECENT_BOOKS_FILE_PATH = DATA_DIR / "recent_books.json"
LIBRARY_FILE_PATH = DATA_DIR / "library.json"
SEARCH_HISTORY_FILE_PATH = DATA_DIR / "search_history.json"
CHAT_HISTORY_FILE_PATH = DATA_DIR / "ai_chat_history.json"
SETTINGS_FILE_PATH = DATA_DIR / "settings.json"

LIGHT_STYLE_PATH = STYLE_DIR / "light.qss"
DARK_STYLE_PATH = STYLE_DIR / "dark.qss"
APP_ICON_ICO_PATH = ASSETS_DIR / "app_icon.ico"
APP_ICON_PNG_PATH = ASSETS_DIR / "app_icon.png"
