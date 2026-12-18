from __future__ import annotations


class PdfReaderError(Exception):
    """Raised when a document operation fails in a way the UI can show to the user."""


class PasswordRequiredError(PdfReaderError):
    """Raised when an encrypted document requires a password before opening."""
