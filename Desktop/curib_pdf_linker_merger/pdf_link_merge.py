import sys, os, json, webbrowser
from typing import List, Optional, Tuple
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFileDialog, QListWidget, QListWidgetItem,
    QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QCheckBox, QLineEdit, QMessageBox,
    QFrame, QSpacerItem, QSizePolicy, QStyle, QDialog, QFormLayout, QComboBox,
    QInputDialog, QProgressDialog
)
from pypdf import PdfReader, PdfWriter

APP_TITLE = "PDF Joiner & Organizer"
APP_ICON = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(__file__)), "assets", "icon.svg")
SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".pdf_joiner_settings.json")

def _file_label(path: str, pages: Optional[int], meta_title: Optional[str], range_text: Optional[str], rotate: int) -> str:
    base = meta_title.strip() if meta_title else os.path.basename(path)
    parts = [base]
    if pages is not None:
        parts.append(f"({pages}p)")
    if range_text and range_text.lower() != "all":
        parts.append(f"[{range_text}]")
    if rotate in (90,180,270):
        parts.append(f"⤾{rotate}°")
    return " ".join(parts)

def parse_ranges(spec: str, max_pages: int) -> List[int]:
    if not spec or spec.strip().lower() == "all":
        return list(range(max_pages))
    out = set()
    for chunk in spec.split(","):
        s = chunk.strip()
        if not s:
            continue
        if "-" in s:
            a,b = s.split("-",1)
            a = a.strip()
            b = b.strip()
            start = int(a) if a else 1
            end = int(b) if b else max_pages
            start = max(1,start)
            end = min(max_pages,end)
            if start <= end:
                out.update(range(start-1, end))
        else:
            n = int(s)
            if 1 <= n <= max_pages:
                out.add(n-1)
    return sorted(out)

def load_settings() -> dict:
    try:
        with open(SETTINGS_PATH,"r",encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_settings(data: dict):
    try:
        with open(SETTINGS_PATH,"w",encoding="utf-8") as f:
            json.dump(data,f)
    except Exception:
        pass

class EditItemDialog(QDialog):
    def __init__(self, parent, path: str, pages: int|None, title: str|None, range_text: str|None, rotate: int):
        super().__init__(parent)
        self.setWindowTitle("Edit PDF")
        self.setModal(True)
        form = QFormLayout(self)
        self.le_title = QLineEdit(title or os.path.basename(path))
        self.le_range = QLineEdit(range_text or "all")
        self.cb_rotate = QComboBox()
        self.cb_rotate.addItems(["0","90","180","270"])
        self.cb_rotate.setCurrentText(str(rotate))
        self.lbl_meta = QLabel(f"{os.path.basename(path)} — {'?' if pages is None else str(pages)+' pages'}")
        btns = QHBoxLayout()
        ok = QPushButton("Save"); ok.clicked.connect(self.accept)
        cancel = QPushButton("Cancel"); cancel.clicked.connect(self.reject)
        btns.addStretch(1); btns.addWidget(cancel); btns.addWidget(ok)
        form.addRow(self.lbl_meta)
        form.addRow("Bookmark title", self.le_title)
        form.addRow("Page range", self.le_range)
        form.addRow("Rotate", self.cb_rotate)
        form.addRow(btns)

    def values(self) -> Tuple[str,str,int]:
        return self.le_title.text().strip(), self.le_range.text().strip(), int(self.cb_rotate.currentText())

class DragDropList(QListWidget):
    def __init__(self, on_change=None):
        super().__init__()
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setMinimumHeight(280)
        self._on_change = on_change

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            if any(u.toLocalFile().lower().endswith(".pdf") for u in e.mimeData().urls()):
                e.acceptProposedAction(); return
        super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction(); return
        super().dragMoveEvent(e)    

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            n=0
            for u in e.mimeData().urls():
                p=u.toLocalFile()
                if p and p.lower().endswith(".pdf") and os.path.isfile(p):
                    self.add_pdf(p)
                    n+=1
            if n==0:
                QMessageBox.information(self,"No PDFs","Drag and drop PDF files here.")
            e.acceptProposedAction()
            self._fire_change()
            return
        super().dropEvent(e)

    def add_pdf(self, path: str):
        pages = None
        try:
            r = PdfReader(path)
            if r.is_encrypted:
                ok=False
                for _ in range(3):
                    pwd, okp = QInputDialog.getText(self, "Password", f"Enter password for:\n{os.path.basename(path)}")
                    if not okp: break
                    try:
                        if r.decrypt(pwd):
                            ok=True; break
                    except Exception: pass
                if not ok:
                    QMessageBox.warning(self,"Encrypted","Could not open encrypted PDF.")
                    return
            pages = len(r.pages)
        except Exception:
            pages = None
        meta = {'path': path, 'pages': pages, 'title': None, 'range': 'all', 'rotate': 0}
        it = QListWidgetItem(_file_label(path,pages,meta['title'],meta['range'],meta['rotate']))
        it.setToolTip(path)
        it.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
        it.setData(Qt.UserRole, meta)
        self.addItem(it)

    def edit_selected(self, parent):
        items = self.selectedItems()
        if not items: return
        for it in items:
            meta = it.data(Qt.UserRole)
            d = EditItemDialog(parent, meta['path'], meta['pages'], meta.get('title'), meta.get('range'), meta.get('rotate',0))
            if d.exec() == QDialog.Accepted:
                title, rng, rot = d.values()
                meta['title'] = title or None
                meta['range'] = rng or "all"
                meta['rotate'] = rot
                it.setText(_file_label(meta['path'], meta['pages'], meta['title'], meta['range'], meta['rotate']))
                it.setData(Qt.UserRole, meta)
        self._fire_change()

    def duplicate_selected(self):
        rows = sorted({self.row(i) for i in self.selectedItems()})
        for r in rows:
            it = self.item(r)
            meta = dict(it.data(Qt.UserRole))
            new = QListWidgetItem(_file_label(meta['path'], meta['pages'], meta['title'], meta['range'], meta['rotate']))
            new.setToolTip(meta['path'])
            new.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
            new.setData(Qt.UserRole, meta)
            self.insertItem(r+1,new)
        self._fire_change()

    def reverse_order(self):
        items=[]
        for _ in range(self.count()):
            items.append(self.takeItem(0))
        for it in reversed(items):
            self.addItem(it)
        self._fire_change()

    def sort_by_name(self, reverse=False):
        items=[]
        for _ in range(self.count()):
            items.append(self.takeItem(0))
        items.sort(key=lambda it: os.path.basename((it.data(Qt.UserRole) or {}).get('path',"")).lower(), reverse=reverse)
        for it in items: self.addItem(it)
        self._fire_change()

    def paths_meta(self) -> List[dict]:
        out=[]
        for i in range(self.count()):
            out.append(self.item(i).data(Qt.UserRole))
        return out

    def total_pages_effective(self) -> Optional[int]:
        total=0
        for i in range(self.count()):
            meta = self.item(i).data(Qt.UserRole) or {}
            pages = meta.get('pages')
            if pages is None: return None
            rng = parse_ranges(meta.get('range',"all"), pages)
            total += len(rng)
        return total

    def _fire_change(self):
        if callable(self._on_change): self._on_change()

class PdfMergerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        if os.path.exists(APP_ICON): self.setWindowIcon(QIcon(APP_ICON))
        self.setMinimumSize(980, 640)
        s = load_settings()
        self.is_dark = bool(s.get("theme_dark", True))
        self.output_dir = s.get("last_dir", os.path.expanduser("~/Documents"))
        self._build_ui()
        self._apply_theme(self.is_dark)
        self._build_menu()
        self.out_dir_label.setText(self.output_dir)

    def _build_ui(self):
        container = QWidget(); root = QVBoxLayout(container)
        root.setContentsMargins(24,24,24,24); root.setSpacing(16)
        header = self._build_header(); root.addWidget(header)
        root.addWidget(self._build_files_card())
        root.addWidget(self._build_options_card())
        root.addWidget(self._build_action_row())
        self.setCentralWidget(container)

    def _build_header(self) -> QWidget:
        w = QWidget(); h = QHBoxLayout(w)
        title = QLabel(APP_TITLE); title.setObjectName("AppTitle")
        subtitle = QLabel("Merge, reorder, ranges, rotation • light/dark"); subtitle.setObjectName("Subtitle")
        left = QVBoxLayout(); left.addWidget(title); left.addWidget(subtitle)
        self.theme_btn = QPushButton("🌙"); self.theme_btn.setToolTip("Toggle theme"); self.theme_btn.setCheckable(True)
        self.theme_btn.setChecked(self.is_dark); self.theme_btn.clicked.connect(self._toggle_theme); self.theme_btn.setFixedWidth(44)
        h.addLayout(left); h.addStretch(1); h.addWidget(self.theme_btn)
        return w

    def _build_files_card(self) -> QWidget:
        card = QFrame(); card.setObjectName("Card"); v = QVBoxLayout(card); v.setSpacing(12)
        top = QHBoxLayout()
        lbl = QLabel("Files"); lbl.setObjectName("SectionTitle"); top.addWidget(lbl); top.addStretch(1)
        btn_add = QPushButton("Add"); btn_add.clicked.connect(self._on_add_files)
        btn_remove = QPushButton("Remove"); btn_remove.clicked.connect(self._on_remove_selected)
        btn_clear = QPushButton("Clear"); btn_clear.clicked.connect(self._on_clear)
        btn_edit = QPushButton("Edit"); btn_edit.clicked.connect(self._on_edit)
        btn_dup = QPushButton("Duplicate"); btn_dup.clicked.connect(self._on_duplicate)
        btn_rev = QPushButton("Reverse"); btn_rev.clicked.connect(self._on_reverse)
        btn_sort_a = QPushButton("Sort A→Z"); btn_sort_a.clicked.connect(lambda: self.list.sort_by_name(False))
        btn_sort_z = QPushButton("Sort Z→A"); btn_sort_z.clicked.connect(lambda: self.list.sort_by_name(True))
        btn_sel_all = QPushButton("Select All"); btn_sel_all.clicked.connect(lambda: self.list.selectAll())
        btn_clear_sel = QPushButton("Clear Selection"); btn_clear_sel.clicked.connect(lambda: self.list.clearSelection())
        for b in (btn_add,btn_remove,btn_clear,btn_edit,btn_dup,btn_rev,btn_sort_a,btn_sort_z,btn_sel_all,btn_clear_sel):
            top.addWidget(b)
        v.addLayout(top)
        self.list = DragDropList(on_change=self._update_total_pages_label); v.addWidget(self.list)
        row = QHBoxLayout()
        btn_up = QPushButton("Move Up"); btn_up.clicked.connect(self._on_move_up)
        btn_down = QPushButton("Move Down"); btn_down.clicked.connect(self._on_move_down)
        row.addWidget(btn_up); row.addWidget(btn_down); row.addStretch(1)
        self.total_pages_label = QLabel("Total pages: —"); self.total_pages_label.setObjectName("MetaLabel"); row.addWidget(self.total_pages_label)
        v.addLayout(row)
        return card

    def _build_options_card(self) -> QWidget:
        card = QFrame(); card.setObjectName("Card"); v = QVBoxLayout(card); v.setSpacing(12)
        row1 = QHBoxLayout()
        self.chk_bookmarks = QCheckBox("Bookmarks"); self.chk_bookmarks.setChecked(True)
        self.chk_separator = QCheckBox("Separator page")
        self.chk_open_after_save = QCheckBox("Open after save")
        row1.addWidget(self.chk_bookmarks); row1.addWidget(self.chk_separator); row1.addWidget(self.chk_open_after_save); row1.addStretch(1)
        v.addLayout(row1)
        row2 = QHBoxLayout()
        lbl = QLabel("Output name"); lbl.setMinimumWidth(140)
        self.out_name = QLineEdit("merged.pdf"); self.out_name.setPlaceholderText("output.pdf")
        row2.addWidget(lbl); row2.addWidget(self.out_name,1); v.addLayout(row2)
        row3 = QHBoxLayout()
        lbl2 = QLabel("Folder"); lbl2.setMinimumWidth(140)
        self.out_dir_label = QLabel(""); self.out_dir_label.setObjectName("PathLabel")
        btn_browse = QPushButton("Choose"); btn_browse.clicked.connect(self._on_choose_folder)
        row3.addWidget(lbl2); row3.addWidget(self.out_dir_label,1); row3.addWidget(btn_browse); v.addLayout(row3)
        return card

    def _build_action_row(self) -> QWidget:
        w = QWidget(); h = QHBoxLayout(w); h.addItem(QSpacerItem(40,20,QSizePolicy.Expanding,QSizePolicy.Minimum))
        merge_btn = QPushButton("Merge"); merge_btn.setObjectName("PrimaryButton"); merge_btn.setMinimumHeight(32); merge_btn.clicked.connect(self._on_merge); h.addWidget(merge_btn)
        return w

    def _build_menu(self):
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        add_act = QAction("Add…", self); add_act.triggered.connect(self._on_add_files); file_menu.addAction(add_act)
        file_menu.addSeparator(); quit_act = QAction("Quit", self); quit_act.triggered.connect(self.close); file_menu.addAction(quit_act)
        help_menu = bar.addMenu("&Help")
        about_act = QAction("About", self); about_act.triggered.connect(self._on_about); help_menu.addAction(about_act)

    def _on_about(self):
        QMessageBox.information(self,"About",
            f"{APP_TITLE}\n\nDeveloper: Curib John Paul"
        )

    def _on_add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self,"Add files", self.output_dir or os.path.expanduser("~"), "PDF files (*.pdf)")
        for p in paths:
            if p and os.path.isfile(p) and p.lower().endswith(".pdf"):
                self.list.add_pdf(p)
        self._update_total_pages_label()

    def _on_remove_selected(self):
        for it in self.list.selectedItems():
            self.list.takeItem(self.list.row(it))
        self._update_total_pages_label()

    def _on_clear(self):
        self.list.clear()
        self._update_total_pages_label()

    def _on_edit(self):
        self.list.edit_selected(self)
        self._update_total_pages_label()

    def _on_move_up(self):
        rows = sorted({self.list.row(i) for i in self.list.selectedItems()})
        for r in rows:
            if r>0:
                it=self.list.takeItem(r); self.list.insertItem(r-1,it); it.setSelected(True)
        self._update_total_pages_label()

    def _on_move_down(self):
        rows = sorted({self.list.row(i) for i in self.list.selectedItems()}, reverse=True)
        for r in rows:
            if r< self.list.count()-1:
                it=self.list.takeItem(r); self.list.insertItem(r+1,it); it.setSelected(True)
        self._update_total_pages_label()

    def _on_duplicate(self):
        self.list.duplicate_selected()

    def _on_reverse(self):
        self.list.reverse_order()

    def _on_choose_folder(self):
        d = QFileDialog.getExistingDirectory(self,"Choose folder", self.output_dir or os.path.expanduser("~"))
        if d:
            self.output_dir = d
            self.out_dir_label.setText(d)

    def _on_merge(self):
        metas = self.list.paths_meta()
        if not metas:
            QMessageBox.warning(self,"No files","Add at least one PDF."); return
        name = (self.out_name.text() or "").strip()
        if not name.lower().endswith(".pdf"): name += ".pdf"
        if not name or any(c in name for c in "\\/:*?\"<>|"):
            QMessageBox.warning(self,"Invalid name","Enter a valid PDF name."); return
        out_dir = self.output_dir or os.path.expanduser("~/Documents"); os.makedirs(out_dir,exist_ok=True)
        out_path = os.path.join(out_dir, name)
        if os.path.exists(out_path):
            resp = QMessageBox.question(self,"Overwrite?",f"File exists:\n{out_path}\nOverwrite?", QMessageBox.Yes|QMessageBox.No, QMessageBox.No)
            if resp != QMessageBox.Yes: return
        total_est = sum(len(parse_ranges(m['range'], m['pages'])) if m.get('pages') else 0 for m in metas)
        prog = QProgressDialog("Merging…", "Cancel", 0, max(1,total_est), self)
        prog.setWindowModality(Qt.WindowModal); prog.setMinimumWidth(360)
        ok = self._merge_pdfs(metas, out_path, self.chk_bookmarks.isChecked(), self.chk_separator.isChecked(), prog)
        if not ok: return
        msg = QMessageBox(self); msg.setIcon(QMessageBox.Information); msg.setWindowTitle("Done")
        msg.setText(f"Saved:\n{out_path}")
        open_folder_btn = msg.addButton("Open Folder", QMessageBox.ActionRole)
        ok_btn = msg.addButton("OK", QMessageBox.AcceptRole)
        msg.exec()
        if msg.clickedButton()==open_folder_btn: self._open_folder(out_path)
        if self.chk_open_after_save.isChecked(): self._open_file(out_path)

    def _merge_pdfs(self, metas: List[dict], out_path: str, add_bookmarks: bool, insert_separator: bool, prog: QProgressDialog) -> bool:
        writer = PdfWriter(); current_page = 0; step=0
        for i, meta in enumerate(metas):
            reader = PdfReader(meta['path'])
            if reader.is_encrypted:
                ok=False
                for _ in range(3):
                    pwd, okp = QInputDialog.getText(self, "Password", f"Enter password for:\n{os.path.basename(meta['path'])}")
                    if not okp: break
                    try:
                        if reader.decrypt(pwd): ok=True; break
                    except Exception: pass
                if not ok:
                    QMessageBox.warning(self,"Encrypted","Could not open encrypted PDF.")
                    return False
            pages = len(reader.pages)
            indices = parse_ranges(meta.get('range',"all"), pages)
            rot = int(meta.get('rotate',0) or 0)
            for idx in indices:
                pg = reader.pages[idx]
                if rot in (90,180,270): pg.rotate(rot)
                writer.add_page(pg)
                step += 1
                if step % 5 == 0:
                    prog.setValue(step); QApplication.processEvents()
                if prog.wasCanceled():
                    return False
            if add_bookmarks and indices:
                title = meta.get('title') or os.path.basename(meta['path'])
                writer.add_outline_item(title, current_page)
            current_page += len(indices)
            if insert_separator and i < len(metas)-1:
                w=h=None
                try:
                    mb = reader.pages[indices[-1]].mediabox
                    w,h = float(mb.width), float(mb.height)
                except Exception:
                    w,h = 595.0,842.0
                writer.add_blank_page(width=w, height=h); current_page += 1
        writer.add_metadata({
            "/Title": os.path.basename(out_path),
            "/Author": "Curib John Paul",
            "/Producer": APP_TITLE
        })
        with open(out_path,"wb") as f: writer.write(f)
        prog.setValue(prog.maximum()); QApplication.processEvents()
        return True

    def _toggle_theme(self):
        self.is_dark = not self.is_dark
        self._apply_theme(self.is_dark)
        self.theme_btn.setText("🌙" if self.is_dark else "☀️")
        self.theme_btn.setChecked(self.is_dark)
        self._save_prefs()

    def _apply_theme(self, dark: bool):
        if dark:
            self.setStyleSheet(f"""
                QMainWindow {{ background: #222; }}
                #AppTitle {{ color:#fff; font-size:24px; letter-spacing:.3px; }}
                #Subtitle {{ color:#cfcfcf; font-size:13px; margin-top:4px; }}
                #SectionTitle {{ color:#fff; font-size:16px; }}
                #Card {{ background:#2a2a2a; border:1px solid #333; border-radius:16px; padding:16px; }}
                QListWidget {{ background:#262626; border:1px solid #333; border-radius:12px; color:#efefef; padding:10px; alternate-background-color:#202020; }}
                QListWidget::item {{ padding:10px 8px; border-radius:8px; }}
                QListWidget::item:selected {{ background:#303030; border:1px solid #3a3a3a; }}
                QPushButton {{ background:#2b2b2b; color:#f2f2f2; border:1px solid #3a3a3a; border-radius:12px; padding:6px 10px; font-size:11px; font-weight:400; }}
                QPushButton:hover {{ border-color:#4a4a4a; background:#2f2f2f; }}
                QPushButton:focus {{ outline:none; border-color:#7f86ff; }}
                QPushButton#PrimaryButton {{ background:#fff; color:#0b0b0c; border:1px solid #fff; font-size:11px; font-weight:400; }}
                QPushButton#PrimaryButton:hover {{ background:#eaeaea; border-color:#eaeaea; }}
                QLabel {{ color:#e0e0e0; }}
                #MetaLabel {{ color:#d0d0d0; font-size:12px; }}
                QLineEdit {{ background:#262626; color:#f0f0f0; border:1px solid #3a3a3a; border-radius:12px; padding:10px 12px; selection-background-color:#3a3a3a; }}
                QCheckBox {{ color:#e0e0e0; }}
                #PathLabel {{ color:#c0c0c0; background:#262626; border:1px dashed #3a3a3a; border-radius:12px; padding:10px 12px; }}
                QMenuBar {{ background:#222; color:#f0f0f0; }}
                QMenuBar::item:selected {{ background:#2f2f2f; }}
                QMenu {{ background:#2a2a2a; color:#f0f0f0; border:1px solid #3a3a3a; }}
                QMenu::item:selected {{ background:#2f2f2f; }}
            """)
        else:
            self.setStyleSheet("""
                QMainWindow { background:#f6f7f9; }
                #AppTitle { color:#111; font-size:24px; letter-spacing:.3px; }
                #Subtitle { color:#444; font-size:13px; margin-top:4px; }
                #SectionTitle { color:#111; font-size:16px; }
                #Card { background:#ffffff; border:1px solid #e5e5e5; border-radius:16px; padding:16px; }
                QListWidget { background:#fff; border:1px solid #e5e5e5; border-radius:12px; color:#222; padding:10px; alternate-background-color:#fafafa; }
                QListWidget::item { padding:10px 8px; border-radius:8px; }
                QListWidget::item:selected { background:#f0f0f0; border:1px solid #e0e0e0; }
                QPushButton { background:#fff; color:#111; border:1px solid #d6d6d6; border-radius:12px; padding:6px 10px; font-size:11px; font-weight:400; }
                QPushButton:hover { background:#f4f4f4; border-color:#cfcfcf; }
                QPushButton:focus { outline:none; border-color:#6c8cff; }
                QPushButton#PrimaryButton { background:#111; color:#fff; border:1px solid #111; font-size:11px; font-weight:400; }
                QPushButton#PrimaryButton:hover { background:#222; border-color:#222; }
                QLabel { color:#222; }
                #MetaLabel { color:#555; font-size:12px; }
                QLineEdit { background:#fff; color:#111; border:1px solid #d6d6d6; border-radius:12px; padding:10px 12px; }
                QCheckBox { color:#222; }
                #PathLabel { color:#666; background:#fff; border:1px dashed #d6d6d6; border-radius:12px; padding:10px 12px; }
                QMenuBar { background:#f6f7f9; color:#111; }
                QMenuBar::item:selected { background:#efefef; }
                QMenu { background:#fff; color:#111; border:1px solid #e5e5e5; }
                QMenu::item:selected { background:#efefef; }
            """)

    def _open_folder(self, path: str):
        folder = os.path.dirname(path)
        if sys.platform.startswith("win"):
            os.startfile(folder)
        elif sys.platform == "darwin":
            os.system(f'open "{folder}"')
        else:
            try: os.system(f'xdg-open "{folder}"')
            except Exception: webbrowser.open(f"file://{folder}")

    def _open_file(self, path: str):
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            os.system(f'open "{path}"')
        else:
            try: os.system(f'xdg-open "{path}"')
            except Exception: webbrowser.open(f"file://{path}")

    def _update_total_pages_label(self):
        total = self.list.total_pages_effective()
        self.total_pages_label.setText(f"Total pages: {total if total is not None else '—'}")

    def _save_prefs(self):
        save_settings({"theme_dark": self.is_dark, "last_dir": self.output_dir})

    def closeEvent(self, e):
        self._save_prefs()
        super().closeEvent(e)

def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    win = PdfMergerWindow()
    win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
