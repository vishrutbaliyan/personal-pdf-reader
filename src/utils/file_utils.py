from __future__ import annotations

from pathlib import Path

from src.config.app_config import SUPPORTED_EXTENSIONS


def is_supported_document(file_path: Path) -> bool:
    return file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS


def display_file_name(file_path: Path) -> str:
    return file_path.stem or file_path.name


def file_format_label(file_path: Path) -> str:
    suffix = file_path.suffix.lstrip(".").upper()
    return suffix or "DOC"


def format_file_size(size_bytes: int) -> str:
    if size_bytes < 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB")
    size = float(size_bytes)
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size_bytes} B"
