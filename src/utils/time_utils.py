from __future__ import annotations

from datetime import datetime, timezone


def current_timestamp() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def format_relative_time(iso_timestamp: str) -> str:
    if not iso_timestamp:
        return "Unknown"
    try:
        parsed = datetime.fromisoformat(iso_timestamp)
    except ValueError:
        return iso_timestamp

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc).astimezone()

    now = datetime.now(parsed.tzinfo)
    delta_seconds = max(0, int((now - parsed).total_seconds()))
    if delta_seconds < 60:
        return "Just now"
    if delta_seconds < 3600:
        return f"{delta_seconds // 60}m ago"
    if delta_seconds < 86400:
        return f"{delta_seconds // 3600}h ago"
    days = delta_seconds // 86400
    if days == 1:
        return "Yesterday"
    if days < 7:
        return f"{days}d ago"
    return parsed.strftime("%b %d, %Y")
