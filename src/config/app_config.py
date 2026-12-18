from __future__ import annotations


APP_NAME = "DriveRead"
APP_SUBTITLE = "Document & PDF Reader"
DEFAULT_WINDOW_WIDTH = 1280
DEFAULT_WINDOW_HEIGHT = 860

SUPPORTED_EXTENSIONS = (".pdf", ".epub", ".xps", ".cbz", ".fb2")
SUPPORTED_FILE_FILTER = (
    "Supported Documents (*.pdf *.epub *.xps *.cbz *.fb2);;"
    "PDF Files (*.pdf);;"
    "eBooks (*.epub *.fb2);;"
    "Comics & XPS (*.cbz *.xps);;"
    "All Files (*)"
)

# Base rendering scale controls sharpness.
PDF_RENDER_ZOOM = 1.6
DEFAULT_ZOOM_PERCENT = 100
MIN_ZOOM_PERCENT = 50
MAX_ZOOM_PERCENT = 250
ZOOM_STEP_PERCENT = 10

THUMBNAIL_MAX_WIDTH = 260
THUMBNAIL_MAX_HEIGHT = 340
