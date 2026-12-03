"""Side-by-side Collaborative Canvas, Interactive Artifacts Preview, and 'Install as App' Studio."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from heynova.config import APP_VERSION, get_data_dir
from heynova.theme import InlineToast, apply_dialog_theme


def _wrap_html_artifact(title: str, content: str, kind: str) -> str:
    """Wrap raw HTML/Markdown/Code into a self-contained runnable HTML5 desktop micro-app."""
    low = content.strip().lower()
    if kind == "html_app" and ("<html" in low or "<!doctype" in low):
        return content
    esc_title = (title or "HeyNova Artifact").replace("<", "&lt;").replace(">", "&gt;")
    if kind == "html_app":
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc_title}</title>
<style>
  :root {{ color-scheme: dark light; font-family: 'Segoe UI Variable', 'Segoe UI', system-ui, sans-serif; }}
  body {{ margin: 0; padding: 24px; background: #0B1020; color: #F8FAFC; min-height: 100vh; }}
  .card {{ max-width: 1020px; margin: 0 auto; background: rgba(20, 27, 48, 0.9); border: 1px solid rgba(56,189,248,0.28); border-radius: 18px; padding: 22px; }}
</style>
</head>
<body>
<div class="card">{content}</div>
</body>
</html>"""

    esc_body = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{esc_title}</title>
<style>
  body {{ margin: 0; padding: 28px; background: #0B1020; color: #E2E8F0; font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; }}
  .shell {{ max-width: 960px; margin: 0 auto; background: #111827; border: 1px solid #1E293B; border-radius: 16px; padding: 24px; }}
  h1 {{ margin-top: 0; font-size: 22px; color: #38BDF8; }}
  pre {{ white-space: pre-wrap; font-family: Consolas, monospace; font-size: 13.5px; line-height: 1.55; background: #090D16; padding: 16px; border-radius: 12px; border: 1px solid #1E293B; }}
</style>
</head>
<body>
<div class="shell">
  <h1>{esc_title}</h1>
  <pre>{esc_body}</pre>
</div>
</body>
</html>"""


def _find_app_browser() -> str | None:
    if sys.platform == "win32":
        candidates = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ]
        for c in candidates:
            if Path(c).exists():
                return c
    return shutil.which("msedge") or shutil.which("chrome") or shutil.which("google-chrome")


def install_artifact_as_app(
    title: str,
    content: str,
    kind: str = "html_app",
    launch_now: bool = True,
    create_desktop_shortcut: bool = True,
    base_dir: Path | None = None,
) -> dict[str, object]:
    """Package any HeyNova Artifact into a standalone native app window + Windows shortcut."""
    clean_title = (title or "HeyNova Mini App").strip()
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", clean_title.lower()).strip("_")[:40] or "heynova_app"
    app_dir = (base_dir if base_dir is not None else (get_data_dir() / "InstalledApps")) / slug
    app_dir.mkdir(parents=True, exist_ok=True)

    html_file = app_dir / "index.html"
    html_file.write_text(_wrap_html_artifact(clean_title, content, kind), encoding="utf-8")

    browser = _find_app_browser()
    uri = html_file.resolve().as_uri()
    launcher_bat = app_dir / f"{slug}.bat"
    if browser:
        launcher_bat.write_text(f'@echo off\nstart "" "{browser}" --app="{uri}"\n', encoding="utf-8")
    else:
        launcher_bat.write_text(f'@echo off\nstart "" "{uri}"\n', encoding="utf-8")

    shortcut_path = ""
    if sys.platform == "win32" and create_desktop_shortcut:
        try:
            desktop_lnk = Path.home() / "Desktop" / f"{clean_title[:36]}.lnk"
            ps_cmd = (
                f'$ws = New-Object -ComObject WScript.Shell; '
                f'$sc = $ws.CreateShortcut("{desktop_lnk}"); '
                f'$sc.TargetPath = "{browser or str(launcher_bat)}"; '
                + (f'$sc.Arguments = "--app={uri}"; ' if browser else "")
                + f'$sc.WorkingDirectory = "{app_dir}"; '
                f'$sc.WindowStyle = 1; '
                f'$sc.Save()'
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                capture_output=True,
                timeout=8,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if desktop_lnk.exists():
                shortcut_path = str(desktop_lnk)
        except Exception:
            pass

    if launch_now:
        try:
            if browser:
                subprocess.Popen([browser, f"--app={uri}"])
            else:
                webbrowser.open(uri)
        except Exception:
            pass

    return {
        "ok": True,
        "title": clean_title,
        "app_dir": str(app_dir),
        "html_path": str(html_file),
        "launcher_path": str(launcher_bat),
        "shortcut_path": shortcut_path,
    }


def _strip_code_fences(raw: str) -> str:
    m = re.search(r"```(?:html|htm)?\s*\n([\s\S]*?)```", raw, re.IGNORECASE)
    return m.group(1).strip() if m else raw.strip()


def speak_app_into_existence(
    llm,
    prompt: str,
    store=None,
    project_id: int | None = None,
    launch_now: bool = True,
    create_desktop_shortcut: bool = True,
    base_dir: Path | None = None,
) -> dict[str, object]:
    """Generate a live interactive HTML5/CSS3/JS desktop micro-app from natural language & launch it."""
    clean_goal = (prompt or "").strip()
    if not clean_goal:
        return {"ok": False, "error": "App description is empty."}

    title_hint = re.sub(
        r"^(?:build|create|make|speak(?:\s+into\s+existence)?|generate)\s+(?:me\s+)?(?:an?\s+)?(?:interactive\s+)?(?:app|tool|widget|tracker|dashboard)\s*(?:for|to|called|named)?\s*",
        "",
        clean_goal,
        flags=re.IGNORECASE,
    ).strip().title()
    app_title = (title_hint[:42] or "HeyNova Live App").strip()

    html_src = ""
    if llm is not None:
        gen_prompt = (
            f"Build a complete, self-contained, polished single-file HTML5 + CSS3 + vanilla JS desktop app for:\n"
            f"{clean_goal}\n\n"
            "Requirements:\n"
            "- Include <!DOCTYPE html>, dark Liquid-Glass aesthetic (#090D16 background, #22D3EE cyan accent), interactive controls, localStorage persistence, and zero external CDN dependencies so it works offline.\n"
            "- Output ONLY the raw HTML code starting with <!DOCTYPE html>."
        )
        raw = llm.chat(
            "You are HeyNova App Synthesizer. Build complete working single-file HTML5 desktop apps cleanly.",
            gen_prompt,
            max_tokens=2600,
        )
        if raw and ("<html" in raw.lower() or "<script" in raw.lower()):
            html_src = _strip_code_fences(raw)

    if not html_src:
        esc_goal = clean_goal.replace("<", "&lt;").replace(">", "&gt;")
        esc_title = app_title.replace("<", "&lt;").replace(">", "&gt;")
        html_src = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc_title}</title>
<style>
  * {{ box-sizing: border-box; font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; }}
  body {{ margin: 0; min-height: 100vh; background: radial-gradient(circle at top right, #0f2942, #070b14 65%); color: #f8fafc; display: flex; justify-content: center; padding: 28px; }}
  .app {{ width: 100%; max-width: 680px; background: rgba(15, 23, 42, 0.85); border: 1px solid rgba(56, 189, 248, 0.35); border-radius: 20px; padding: 24px; backdrop-filter: blur(18px); box-shadow: 0 24px 60px rgba(0,0,0,0.45); }}
  h1 {{ margin: 0 0 6px; font-size: 24px; color: #38bdf8; }}
  p.sub {{ margin: 0 0 18px; color: #94a3b8; font-size: 13px; }}
  .row {{ display: flex; gap: 10px; margin-bottom: 16px; }}
  input {{ flex: 1; padding: 10px 14px; border-radius: 10px; border: 1px solid #334155; background: #0b1120; color: #f8fafc; font-size: 14px; }}
  button {{ padding: 10px 16px; border-radius: 10px; border: none; background: linear-gradient(135deg,#0284c7,#2563eb); color: #fff; font-weight: 700; cursor: pointer; }}
  ul {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }}
  li {{ display: flex; justify-content: space-between; align-items: center; background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.08); padding: 10px 14px; border-radius: 12px; }}
  .del {{ background: rgba(239,68,68,0.22); color: #fca5a5; padding: 4px 10px; font-size: 12px; }}
</style>
</head>
<body>
<div class="app">
  <h1>{esc_title}</h1>
  <p class="sub">Generated by HeyNova Live App Builder — "{esc_goal}"</p>
  <div class="row">
    <input id="inp" placeholder="Add an item, entry, or task..." />
    <button onclick="addItem()">Add</button>
  </div>
  <ul id="list"></ul>
</div>
<script>
  const KEY = 'heynova_app_' + encodeURIComponent(document.title);
  let items = JSON.parse(localStorage.getItem(KEY) || '[]');
  function render() {{
    localStorage.setItem(KEY, JSON.stringify(items));
    document.getElementById('list').innerHTML = items.map((x, i) =>
      `<li><span>${{x.replace(/</g,'&lt;')}}</span><button class="del" onclick="del(${{i}})">Remove</button></li>`
    ).join('');
  }}
  function addItem() {{
    const el = document.getElementById('inp');
    if (!el.value.trim()) return;
    items.unshift(el.value.trim()); el.value = ''; render();
  }}
  function del(i) {{ items.splice(i, 1); render(); }}
  document.getElementById('inp').addEventListener('keydown', e => {{ if (e.key === 'Enter') addItem(); }});
  render();
</script>
</body>
</html>"""

    doc_id = None
    if store is not None:
        try:
            doc_id = store.save_canvas_doc(
                app_title, html_src, kind="html_app", language="html_app", project_id=project_id, version_note="Spoken into existence"
            )
            store.log_audit("artifact", "speak_app_into_existence", app_title, reversible=True)
        except Exception:
            pass

    pkg = install_artifact_as_app(
        app_title,
        html_src,
        kind="html_app",
        launch_now=launch_now,
        create_desktop_shortcut=create_desktop_shortcut,
        base_dir=base_dir,
    )
    pkg["doc_id"] = doc_id
    return pkg


class CanvasStudioDialog(QDialog):
    """Side-by-side Canvas & Artifacts Editor with AI Inline Edit, Versions & Install as App."""

    _ai_done = Signal(str, str)

    def __init__(
        self,
        store,
        llm=None,
        initial_title: str = "New Canvas",
        initial_content: str = "",
        initial_kind: str = "markdown",
        project_id: int | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.llm = llm
        self._project_id = project_id
        self._doc_id: int | None = None
        self.setWindowTitle(f"HeyNova Canvas & Artifacts Studio — v{APP_VERSION}")
        self.resize(1040, 680)
        apply_dialog_theme(self)

        self._ai_done.connect(self._on_ai_edit_ready)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Top toolbar
        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_edit = QLineEdit(initial_title)
        self.title_edit.setPlaceholderText("Document / Artifact title...")
        self.title_edit.setMinimumWidth(220)
        top.addWidget(self.title_edit, stretch=1)

        self.kind_combo = QComboBox()
        for lbl, k in (
            ("Markdown Doc", "markdown"),
            ("Interactive HTML App", "html_app"),
            ("Python Code", "python"),
            ("JavaScript / TS", "javascript"),
            ("Plain Text", "text"),
        ):
            self.kind_combo.addItem(lbl, k)
        idx = self.kind_combo.findData(initial_kind)
        if idx >= 0:
            self.kind_combo.setCurrentIndex(idx)
        self.kind_combo.currentIndexChanged.connect(self._sync_preview)
        top.addWidget(self.kind_combo)

        self.ver_combo = QComboBox()
        self.ver_combo.setMinimumWidth(145)
        self.ver_combo.currentIndexChanged.connect(self._restore_selected_version)
        top.addWidget(self.ver_combo)

        save_btn = QPushButton("Save Snapshot")
        save_btn.setObjectName("SoftBtn")
        save_btn.clicked.connect(lambda: self._save_doc("Manual save"))
        top.addWidget(save_btn)

        export_btn = QPushButton("Export...")
        export_btn.setObjectName("SoftBtn")
        export_btn.clicked.connect(self._export_file)
        top.addWidget(export_btn)

        install_btn = QPushButton("🚀 Install as App")
        install_btn.setObjectName("PrimaryBtn")
        install_btn.setToolTip("Package this Artifact as a standalone desktop window & Desktop shortcut")
        install_btn.clicked.connect(self._install_as_app)
        top.addWidget(install_btn)
        root.addLayout(top)

        # AI Inline Quick Actions bar
        ai_bar = QHBoxLayout()
        ai_bar.setSpacing(6)
        for lbl, instr in (
            ("✨ Improve", "Improve clarity, flow, and formatting while preserving key facts."),
            ("✂️ Shorter", "Condense to the sharpest, most concise version (~50% shorter)."),
            ("📝 Expand", "Expand with helpful examples, edge cases, and clear structure."),
            ("💼 Executive", "Rewrite in crisp executive memo tone."),
            ("🐞 Debug Code", "Inspect for bugs, edge cases, and output fixed clean code only."),
            ("🧩 To HTML App", "Convert this into a self-contained interactive HTML/CSS/JS micro-app."),
        ):
            b = QPushButton(lbl)
            b.setObjectName("SoftBtn")
            b.clicked.connect(lambda _=False, p=instr: self._run_ai_transform(p))
            ai_bar.addWidget(b)

        self.custom_instr = QLineEdit()
        self.custom_instr.setPlaceholderText("Ask Canvas AI (e.g., 'Highlight action items' or 'Add dark mode chart')...")
        self.custom_instr.returnPressed.connect(self._run_custom_ai)
        ai_bar.addWidget(self.custom_instr, stretch=1)
        go_ai = QPushButton("Apply")
        go_ai.setObjectName("PrimaryBtn")
        go_ai.clicked.connect(self._run_custom_ai)
        ai_bar.addWidget(go_ai)
        root.addLayout(ai_bar)

        # Split Workspace: Saved List | Editor | Live Preview
        split = QSplitter(Qt.Orientation.Horizontal)

        left_rail = QWidget()
        lr_l = QVBoxLayout(left_rail)
        lr_l.setContentsMargins(0, 0, 4, 0)
        lr_l.setSpacing(6)
        lr_hdr = QHBoxLayout()
        lr_hdr.addWidget(QLabel("<b>Saved Canvases</b>"))
        new_b = QPushButton("+ New")
        new_b.setObjectName("SoftBtn")
        new_b.clicked.connect(self._new_doc)
        lr_hdr.addWidget(new_b)
        lr_l.addLayout(lr_hdr)
        self.docs_list = QListWidget()
        self.docs_list.itemClicked.connect(self._load_doc_item)
        lr_l.addWidget(self.docs_list)
        left_rail.setMaximumWidth(210)
        split.addWidget(left_rail)

        ed_wrap = QFrame()
        ed_wrap.setObjectName("CardPanel")
        ed_l = QVBoxLayout(ed_wrap)
        ed_l.setContentsMargins(8, 8, 8, 8)
        ed_l.addWidget(QLabel("<b>Source / Draft</b>"))
        self.editor = QTextEdit()
        self.editor.setFont(QFont("Consolas", 10))
        self.editor.setPlainText(
            initial_content
            or "# Welcome to HeyNova Canvas & Artifacts\n\nWrite docs, code, or interactive HTML apps here — preview live on the right and click **Install as App** anytime."
        )
        self.editor.textChanged.connect(self._sync_preview)
        ed_l.addWidget(self.editor)
        split.addWidget(ed_wrap)

        pv_wrap = QFrame()
        pv_wrap.setObjectName("CardPanel")
        pv_l = QVBoxLayout(pv_wrap)
        pv_l.setContentsMargins(8, 8, 8, 8)
        pv_hdr = QHBoxLayout()
        pv_hdr.addWidget(QLabel("<b>Live Interactive Preview</b>"))
        pv_hdr.addStretch()
        open_web = QPushButton("Open in Browser ↗")
        open_web.setObjectName("SoftBtn")
        open_web.clicked.connect(self._open_browser_preview)
        pv_hdr.addWidget(open_web)
        pv_l.addLayout(pv_hdr)

        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        pv_l.addWidget(self.preview)
        split.addWidget(pv_wrap)

        split.setSizes([180, 430, 430])
        root.addWidget(split, stretch=1)

        bot = QHBoxLayout()
        self.toast = InlineToast()
        self.status_lbl = QLabel("Ready")
        self.status_lbl.setObjectName("MutedLabel")
        close_b = QPushButton("Close")
        close_b.clicked.connect(self.accept)
        bot.addWidget(self.status_lbl)
        bot.addStretch()
        bot.addWidget(self.toast)
        bot.addWidget(close_b)
        root.addLayout(bot)

        self._refresh_docs_list()
        self._sync_preview()

    def _sync_preview(self) -> None:
        kind = str(self.kind_combo.currentData() or "markdown")
        txt = self.editor.toPlainText()
        if kind == "markdown":
            self.preview.setMarkdown(txt)
        elif kind == "html_app":
            self.preview.setHtml(txt)
        else:
            self.preview.setMarkdown(f"```{kind}\n{txt}\n```")

    def _refresh_docs_list(self) -> None:
        self.docs_list.clear()
        for row in self.store.list_canvas_docs():
            it = QListWidgetItem(f"📄 {row['title']} ({row['kind']})")
            it.setData(Qt.ItemDataRole.UserRole, row)
            self.docs_list.addItem(it)

    def _refresh_versions(self) -> None:
        self.ver_combo.blockSignals(True)
        self.ver_combo.clear()
        if self._doc_id is not None:
            for v in self.store.list_canvas_versions(self._doc_id):
                self.ver_combo.addItem(f"v{v['id']}: {v['note'][:24]}", str(v["content"]))
        self.ver_combo.blockSignals(False)

    def _restore_selected_version(self) -> None:
        data = self.ver_combo.currentData()
        if isinstance(data, str) and data != self.editor.toPlainText():
            self.editor.setPlainText(data)
            self.toast.show_message("Restored version snapshot", kind="info")

    def _new_doc(self) -> None:
        self._doc_id = None
        self.title_edit.setText("New Canvas")
        self.editor.clear()
        self.ver_combo.clear()

    def _load_doc_item(self, item: QListWidgetItem) -> None:
        row = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(row, dict):
            return
        self._doc_id = int(row["id"])
        self.title_edit.setText(str(row["title"]))
        idx = self.kind_combo.findData(row["kind"])
        if idx >= 0:
            self.kind_combo.setCurrentIndex(idx)
        self.editor.setPlainText(str(row["content"]))
        self._refresh_versions()

    def _save_doc(self, note: str = "Saved") -> None:
        kind = str(self.kind_combo.currentData() or "markdown")
        self._doc_id = self.store.save_canvas_doc(
            self.title_edit.text().strip() or "Untitled Canvas",
            self.editor.toPlainText(),
            kind=kind,
            language=kind,
            project_id=self._project_id,
            doc_id=self._doc_id,
            version_note=note,
        )
        self._refresh_docs_list()
        self._refresh_versions()
        self.toast.show_message("✓ Canvas snapshot saved")

    def _run_custom_ai(self) -> None:
        q = self.custom_instr.text().strip()
        if q:
            self.custom_instr.clear()
            self._run_ai_transform(q)

    def _run_ai_transform(self, instruction: str) -> None:
        if self.llm is None:
            self.toast.show_message("Configure an AI key or Local AI in Settings first.", kind="warn")
            return
        src = self.editor.toPlainText()
        kind = str(self.kind_combo.currentData() or "markdown")
        self.status_lbl.setText("Applying Canvas AI edit...")

        def _worker() -> None:
            out = self.llm.chat(
                f"You are HeyNova Canvas Editor. Output ONLY the updated {kind} content—no markdown wrapper preamble unless it belongs inside the document.",
                f"Instruction: {instruction}\n\nCurrent Content:\n{src[:12000]}",
                max_tokens=2200,
            )
            self._ai_done.emit(out or "", instruction[:26])

        threading.Thread(target=_worker, daemon=True).start()

    def _on_ai_edit_ready(self, updated: str, note: str) -> None:
        self.status_lbl.setText("Ready")
        if not updated.strip():
            self.toast.show_message("AI edit returned empty output.", kind="warn")
            return
        if "<html" in updated.lower() or "<!doctype" in updated.lower():
            idx = self.kind_combo.findData("html_app")
            if idx >= 0:
                self.kind_combo.setCurrentIndex(idx)
        self.editor.setPlainText(updated)
        self._save_doc(f"AI: {note}")

    def _install_as_app(self) -> None:
        res = install_artifact_as_app(
            self.title_edit.text().strip() or "HeyNova App",
            self.editor.toPlainText(),
            kind=str(self.kind_combo.currentData() or "html_app"),
            launch_now=True,
        )
        self.store.log_audit("artifact", "install_as_app", str(res.get("app_dir", "")), reversible=True)
        self.toast.show_message(f"✓ Installed standalone app: {Path(str(res['app_dir'])).name}")

    def _open_browser_preview(self) -> None:
        kind = str(self.kind_combo.currentData() or "markdown")
        tmp = get_data_dir() / "canvas_preview.html"
        tmp.write_text(_wrap_html_artifact(self.title_edit.text(), self.editor.toPlainText(), kind), encoding="utf-8")
        webbrowser.open(tmp.resolve().as_uri())

    def _export_file(self) -> None:
        kind = str(self.kind_combo.currentData() or "markdown")
        ext_map = {"markdown": ".md", "html_app": ".html", "python": ".py", "javascript": ".js", "text": ".txt"}
        ext = ext_map.get(kind, ".txt")
        path, _ = QFileDialog.getSaveFileName(self, "Export Canvas", str(Path.home() / "Desktop" / f"canvas{ext}"))
        if path:
            Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")
            self.toast.show_message("✓ Exported")
