# LOOkiN — Document & PDF Reader

A modern desktop document and PDF reader built with Python, PyQt6, and PyMuPDF, featuring a Google Drive-inspired library workspace and a distraction-free reader.

## Implemented Features

- **Google Drive-Style Document Workspace**:
  - **Home, My Library, Recent History, Starred, and All Bookmarks** navigation views
  - **Grid View** (cover thumbnails, format badges, reading progress bars) and **List View**
  - **Folders / Collections**: create folders, import entire directories of documents, move files between folders, and delete folders
  - **Live Library Search & Sorting**: filter by title, format, or folder; sort by last opened, title, or file size
- **Supported Formats**: PDF (`.pdf`), EPUB (`.epub`), XPS (`.xps`), CBZ (`.cbz`), and FB2 (`.fb2`), including password-protected PDFs
- **Document Reader**:
  - High-DPI page rendering with zoom in/out, reset to `100%`, Fit Width, and `Ctrl+Wheel` zoom
  - Bottom pill navigation bar with Previous/Next buttons and direct page jump input
  - Automatic reading progress save & restore per document
- **Bookmarks**:
  - Save, rename, pin/unpin, jump to page, delete individual bookmarks, or clear all bookmarks for a book or across the whole library
- **Recent History**:
  - Automatically tracks opened documents with timestamps and reading progress; remove single entries or clear all history on demand
- **Smart Search & Chapters**:
  - Background indexing for fast, non-blocking search across page numbers, chapters/TOC, and full-text matches
  - Dedicated Chapters (TOC) tab in the Inspector drawer
  - Reusable recent search history chips with on-demand deletion of individual queries, search results, or full search history
- **Themes & Shortcuts**:
  - Live **Light & Dark theme** toggle (`Ctrl+O` Open, `Ctrl+F` Search, `Ctrl+B` Bookmark, `Left`/`Right`/`PgUp`/`PgDown` Navigate, `Ctrl++`/`Ctrl+-`/`Ctrl+0` Zoom)

## Setup & Run

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Tests

```bash
python -m unittest discover -s tests -v
```

## Build & Publish for Windows

1. Build the standalone app bundle:
   ```powershell
   .\.venv\Scripts\python.exe -m PyInstaller main.spec --noconfirm
   ```
2. Package `dist\LOOkiN\` into `release\LOOkiN-Windows.zip`:
   ```powershell
   Compress-Archive -Path "dist\LOOkiN" -DestinationPath "release\LOOkiN-Windows.zip" -Force
   ```
3. *(Optional)* Compile [installer/LOOkiN.iss](installer/LOOkiN.iss) with **Inno Setup 6** to produce `release\LOOkiN-Setup.exe`, or push a `v*` tag to trigger `.github/workflows/release-windows.yml`.
