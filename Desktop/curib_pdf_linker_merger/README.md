# PDF Link & Merge — Fintech Minimal

A clean, minimalist black-and-white desktop app to **merge multiple PDF files** and optionally **add bookmarks** so each original file is "connected" inside the merged PDF.

https://user-images.githubusercontent.com/ (screenshot placeholder)

## Features
- Drag & drop PDFs; reorder via drag
- Merge into one file
- Optional bookmarks (each source PDF becomes a bookmark to its first page)
- Choose output filename and destination folder
- Modern fintech UI (black/white, minimalist)

## Tech
- UI: [PySide6 (Qt for Python)](https://doc.qt.io/qtforpython/)
- PDFs: [pypdf](https://pypdf.readthedocs.io/)

## Setup

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
python pdf_link_merge.py
```

## Build a Desktop Executable (optional)

Install PyInstaller (uncomment in `requirements.txt` if you like):

```bash
pip install pyinstaller
```

Build (bundles icon/assets automatically):
```bash
pyinstaller --noconsole --name "PDF Joiner & Organizer" `
  --add-data "assets\icon.svg;assets" `
  --onefile pdf_link_merge.py           

python pdf_link_merge.py 
```

Output binary will be in `dist/`.

### macOS Gatekeeper Note
If you get a security warning the first run, you can right-click the app → **Open**.

## How "Connect PDFs" works
When **Add bookmarks per source PDF** is enabled, the app inserts a bookmark for each file you add. In the merged PDF’s Bookmarks/Outlines pane, each original filename appears—clicking jumps to that section. This is a robust way to connect documents inside one PDF.

## Folder Structure
```
pdf-link-merge/
├─ assets/
│  └─ icon.svg
├─ build/
├─ pdf_link_merge.py
├─ requirements.txt
└─ README.md
```

## License
MIT
