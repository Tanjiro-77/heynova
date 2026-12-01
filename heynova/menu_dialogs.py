"""Interactive dialogs backing the HeyNova right-click Menu grid actions."""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
import webbrowser
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from heynova.commands import APP_MAP, WEB_APPS, _launch_target
from heynova.config import APP_VERSION, HeyNovaConfig, get_data_dir
from heynova.setup_wizard import NovaMascotPill
from heynova.storage import LocalStore
from heynova.theme import enable_dark_titlebar


class _BaseMenuDialog(QDialog):
    """Shared Apple-clean layout & positioning for Menu feature dialogs."""

    def __init__(self, title: str, heading: str, subtitle: str, width: int = 640, height: int = 500, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            w = min(width, max(460, avail.width() - 40))
            h = min(height, int(avail.height() * 0.82))
            self.resize(w, h)
            self.move(avail.x() + (avail.width() - w) // 2, avail.y() + max(16, (avail.height() - h) // 2))
        else:
            self.resize(width, height)
        enable_dark_titlebar(self)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(20, 16, 20, 18)
        self._root.setSpacing(12)

        top = QHBoxLayout()
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        hdr_col = QVBoxLayout()
        hdr_col.setSpacing(2)
        h_lbl = QLabel(heading)
        h_lbl.setStyleSheet("font-size: 19px; font-weight: 800; color: #0F172A;")
        s_lbl = QLabel(subtitle)
        s_lbl.setWordWrap(True)
        s_lbl.setStyleSheet("font-size: 11.5px; color: #64748B;")
        hdr_col.addWidget(h_lbl)
        hdr_col.addWidget(s_lbl)
        top.addLayout(hdr_col, stretch=1)
        self._root.addLayout(top)

    def _add_footer(self, left_widgets: list[QWidget] | None = None, close_text: str = "Done") -> None:
        row = QHBoxLayout()
        for w in left_widgets or []:
            row.addWidget(w)
        row.addStretch()
        done_btn = QPushButton(close_text)
        done_btn.setObjectName("PrimaryBtn")
        done_btn.clicked.connect(self.accept)
        row.addWidget(done_btn)
        self._root.addLayout(row)

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)


class WhatNovaCanDoDialog(_BaseMenuDialog):
    """Interactive showcase of HeyNova capabilities with 1-click Try buttons."""

    def __init__(self, run_prompt_cb: Callable[[str], None], parent=None) -> None:
        super().__init__(
            "What Nova Can Do",
            "What Nova Can Do",
            "Click any Try button below to test a feature right now, or speak naturally with 'Hey Nova'.",
            width=660,
            height=540,
            parent=parent,
        )
        self._run_prompt = run_prompt_cb

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        col = QVBoxLayout(inner)
        col.setSpacing(10)

        sections = [
            (
                "Voice → Microsoft Word Live Sync",
                [
                    ("Explain artificial intelligence in 4 lines and write these lines in Word", "Try in Word"),
                    ("Write a leave email for tomorrow and write it in Word", "Try in Word"),
                ],
            ),
            (
                "Multilingual Support (16+ Languages)",
                [
                    ("Speak in Hindi: भारत के बारे में तीन वाक्य बताओ", "Try Hindi"),
                    ("Speak in Japanese: 人工知能とは何か分かりやすく教えてください", "Try Japanese"),
                    ("Switch to Hindi", "Switch Lang"),
                ],
            ),
            (
                "Office Studio (PowerPoint, Excel & PDF)",
                [
                    ("Create a 5 slide PowerPoint presentation on Solar System on Desktop", "Create PPTX"),
                    ("Create an Excel monthly budget sheet on Desktop with formulas", "Create XLSX"),
                ],
            ),
            (
                "Music, Soundscapes & Focus",
                [
                    ("Play some rain sounds", "Play Rain"),
                    ("Stop ambient sound", "Stop Audio"),
                    ("Start a 25 minute focus timer", "Focus 25m"),
                ],
            ),
            (
                "Windows System, Network & Memory",
                [
                    ("What is my Wi-Fi password?", "Wi-Fi Pass"),
                    ("Remember that my favorite IDE is VS Code", "Save Memory"),
                    ("What is on my screen?", "Screen Vision"),
                ],
            ),
            (
                "Power Tools: Briefing, Drives, Voice Memo & Dev",
                [
                    ("Daily briefing", "Daily Briefing"),
                    ("Check disk space", "Disk Drives"),
                    ("Bluetooth devices", "Bluetooth"),
                    ("Battery health", "Battery Health"),
                    ("Extract screen colors", "Color Palette"),
                    ("Record voice memo for 6 seconds", "Voice Memo"),
                    ("Screenshots to PDF", "Images -> PDF"),
                    ("Check github.com", "Site Status"),
                ],
            ),
        ]

        for cat_title, examples in sections:
            card = QFrame()
            card.setObjectName("CardPanel")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(8)
            t = QLabel(cat_title)
            t.setStyleSheet("font-size: 13.5px; font-weight: 700; color: #0F172A;")
            cl.addWidget(t)
            for prompt, btn_lbl in examples:
                row = QHBoxLayout()
                p_lbl = QLabel(f'“{prompt}”')
                p_lbl.setWordWrap(True)
                p_lbl.setStyleSheet("font-size: 12px; color: #334155;")
                try_btn = QPushButton(btn_lbl)
                try_btn.setObjectName("SoftBtn")
                try_btn.clicked.connect(lambda _=False, p=prompt: self._try(p))
                row.addWidget(p_lbl, stretch=1)
                row.addWidget(try_btn)
                cl.addLayout(row)
            col.addWidget(card)

        col.addStretch()
        scroll.setWidget(inner)
        self._root.addWidget(scroll, stretch=1)
        self._add_footer()

    def _try(self, prompt: str) -> None:
        self.accept()
        self._run_prompt(prompt)


class YourSitesDialog(_BaseMenuDialog):
    """Manage custom quick websites launched by voice ('open <site name>')."""

    def __init__(self, store: LocalStore, parent=None) -> None:
        super().__init__(
            "Your Sites",
            "Your Sites",
            "Add quick website names so you can say 'open github' or 'open classroom' anytime.",
            width=600,
            height=480,
            parent=parent,
        )
        self.store = store

        form = QFrame()
        form.setObjectName("CardPanel")
        fl = QHBoxLayout(form)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(8)
        self.name_in = QLineEdit()
        self.name_in.setPlaceholderText("Site name (e.g. github)")
        self.url_in = QLineEdit()
        self.url_in.setPlaceholderText("URL (e.g. https://github.com)")
        add_btn = QPushButton("+ Add Site")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._add_site)
        fl.addWidget(self.name_in, stretch=2)
        fl.addWidget(self.url_in, stretch=3)
        fl.addWidget(add_btn)
        self._root.addWidget(form)

        self.list_w = QListWidget()
        self.list_w.itemDoubleClicked.connect(lambda _item: self._open_selected())
        self._root.addWidget(self.list_w, stretch=1)

        open_btn = QPushButton("Open Selected")
        open_btn.clicked.connect(self._open_selected)
        del_btn = QPushButton("Remove Custom")
        del_btn.clicked.connect(self._delete_selected)
        self._add_footer([open_btn, del_btn])
        self._refresh()

    def _refresh(self) -> None:
        self.list_w.clear()
        for name, url in self.store.get_custom_sites().items():
            it = QListWidgetItem(f"[Custom] {name}  →  {url}")
            it.setData(Qt.ItemDataRole.UserRole, ("custom", name, url))
            self.list_w.addItem(it)
        for name, (url, _clip) in sorted(WEB_APPS.items()):
            it = QListWidgetItem(f"[Built-in] {name}  →  {url}")
            it.setData(Qt.ItemDataRole.UserRole, ("builtin", name, url))
            self.list_w.addItem(it)

    def _add_site(self) -> None:
        name = self.name_in.text().strip().lower()
        url = self.url_in.text().strip()
        if not name or not url:
            QMessageBox.information(self, "Your Sites", "Enter both a site name and URL.")
            return
        self.store.save_custom_site(name, url)
        self.name_in.clear()
        self.url_in.clear()
        self._refresh()

    def _open_selected(self) -> None:
        it = self.list_w.currentItem()
        if it is None:
            return
        _kind, _name, url = it.data(Qt.ItemDataRole.UserRole)
        webbrowser.open(url)

    def _delete_selected(self) -> None:
        it = self.list_w.currentItem()
        if it is None:
            return
        kind, name, _url = it.data(Qt.ItemDataRole.UserRole)
        if kind != "custom":
            QMessageBox.information(self, "Your Sites", "Built-in sites cannot be removed.")
            return
        self.store.delete_custom_site(name)
        self._refresh()


class AppNamesDialog(_BaseMenuDialog):
    """Manage custom Windows app aliases ('open <app name>') + inspect built-in app names."""

    def __init__(self, store: LocalStore, parent=None) -> None:
        super().__init__(
            "App Names",
            "App Names & Aliases",
            "Create custom spoken app names (e.g. 'open my editor') or browse built-in Windows app shortcuts.",
            width=620,
            height=500,
            parent=parent,
        )
        self.store = store

        form = QFrame()
        form.setObjectName("CardPanel")
        fl = QHBoxLayout(form)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(8)
        self.alias_in = QLineEdit()
        self.alias_in.setPlaceholderText("App nickname (e.g. my code)")
        self.target_in = QLineEdit()
        self.target_in.setPlaceholderText("Executable path or command")
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_exe)
        add_btn = QPushButton("+ Add App")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._add_app)
        fl.addWidget(self.alias_in, stretch=2)
        fl.addWidget(self.target_in, stretch=3)
        fl.addWidget(browse_btn)
        fl.addWidget(add_btn)
        self._root.addWidget(form)

        self.list_w = QListWidget()
        self.list_w.itemDoubleClicked.connect(lambda _item: self._launch_selected())
        self._root.addWidget(self.list_w, stretch=1)

        launch_btn = QPushButton("Launch Selected")
        launch_btn.clicked.connect(self._launch_selected)
        del_btn = QPushButton("Remove Custom")
        del_btn.clicked.connect(self._delete_selected)
        self._add_footer([launch_btn, del_btn])
        self._refresh()

    def _browse_exe(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Application", "C:\\Program Files", "Executables (*.exe *.bat *.lnk);;All Files (*)"
        )
        if path:
            self.target_in.setText(f'"{path}"' if " " in path else path)
            if not self.alias_in.text().strip():
                self.alias_in.setText(Path(path).stem.lower())

    def _refresh(self) -> None:
        self.list_w.clear()
        for name, target in self.store.get_custom_apps().items():
            it = QListWidgetItem(f"[Custom] {name}  →  {target}")
            it.setData(Qt.ItemDataRole.UserRole, ("custom", name, target))
            self.list_w.addItem(it)
        for name, (target, _clip) in sorted(APP_MAP.items()):
            it = QListWidgetItem(f"[Built-in] {name}  →  {target}")
            it.setData(Qt.ItemDataRole.UserRole, ("builtin", name, target))
            self.list_w.addItem(it)

    def _add_app(self) -> None:
        alias = self.alias_in.text().strip().lower()
        target = self.target_in.text().strip()
        if not alias or not target:
            QMessageBox.information(self, "App Names", "Enter both an app nickname and target path/command.")
            return
        self.store.save_custom_app(alias, target)
        self.alias_in.clear()
        self.target_in.clear()
        self._refresh()

    def _launch_selected(self) -> None:
        it = self.list_w.currentItem()
        if it is None:
            return
        _kind, _name, target = it.data(Qt.ItemDataRole.UserRole)
        _launch_target(target)

    def _delete_selected(self) -> None:
        it = self.list_w.currentItem()
        if it is None:
            return
        kind, name, _target = it.data(Qt.ItemDataRole.UserRole)
        if kind != "custom":
            QMessageBox.information(self, "App Names", "Built-in app shortcuts cannot be removed.")
            return
        self.store.delete_custom_app(name)
        self._refresh()


class GuideDialog(_BaseMenuDialog):
    """Interactive guide for HeyNova shortcuts, notch controls, and welcome tour."""

    def __init__(self, on_run_setup: Callable[[], None], parent=None) -> None:
        super().__init__(
            "HeyNova Guide",
            "HeyNova Quick Guide",
            "Master voice commands, notch gestures, hotkeys, and Look customization in seconds.",
            width=600,
            height=480,
            parent=parent,
        )
        self._on_run_setup = on_run_setup

        cards = [
            (
                "Global Hotkeys (Work in Any App)",
                "• Ctrl + Alt + Space  —  Ask / Voice Command\n"
                "• Ctrl + Alt + D  —  Voice Dictate into active app\n"
                "• Ctrl + Alt + W  —  AI Write / Rewrite selected text\n"
                "• Ctrl + Alt + K  —  Open Spotlight Type Bar",
            ),
            (
                "Notch Gestures & Customization",
                "• Hover the top notch to expand quick controls & status\n"
                "• Right-click the notch anytime to open Menu & Look customizer\n"
                "• Drag downward to detach as a floating Island anywhere on screen\n"
                "• Drag back to the very top edge to snap cleanly into Dock mode",
            ),
            (
                "Multilingual & Live Word Writing",
                "• Speak naturally in English, हिन्दी Hindi, 日本語 Japanese, or 16+ languages\n"
                "• End any request with '...and write these lines in Word' to sync live word-by-word",
            ),
        ]
        for title, body in cards:
            card = QFrame()
            card.setObjectName("CardPanel")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 10)
            t = QLabel(title)
            t.setStyleSheet("font-size: 13px; font-weight: 700; color: #0F172A;")
            b = QLabel(body)
            b.setWordWrap(True)
            b.setStyleSheet("font-size: 12px; color: #334155;")
            cl.addWidget(t)
            cl.addWidget(b)
            self._root.addWidget(card)

        self._root.addStretch()
        tour_btn = QPushButton("Open Welcome Setup Tour")
        tour_btn.clicked.connect(self._launch_tour)
        self._add_footer([tour_btn])

    def _launch_tour(self) -> None:
        self.accept()
        self._on_run_setup()


class PrivacyDialog(_BaseMenuDialog):
    """Local-first privacy inspector, export, and history cleanup controls."""

    def __init__(self, store: LocalStore, on_cleared: Callable[[], None] | None = None, parent=None) -> None:
        super().__init__(
            "HeyNova Privacy",
            "Local-First Privacy",
            f"All personal data is stored locally on your Windows PC at {get_data_dir()}",
            width=600,
            height=470,
            parent=parent,
        )
        self.store = store
        self._on_cleared = on_cleared

        summary_card = QFrame()
        summary_card.setObjectName("CardPanel")
        sl = QVBoxLayout(summary_card)
        sl.setContentsMargins(14, 12, 14, 12)
        self.stats_lbl = QLabel("")
        self.stats_lbl.setWordWrap(True)
        self.stats_lbl.setStyleSheet("font-size: 12.5px; color: #0F172A;")
        sl.addWidget(self.stats_lbl)
        note = QLabel(
            "Your tasks, notes, memories, chat history, API key, and Look preferences never auto-sync to external "
            "servers and remain intact across HeyNova updates."
        )
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 11.5px; color: #64748B;")
        sl.addWidget(note)
        self._root.addWidget(summary_card)

        actions_card = QFrame()
        actions_card.setObjectName("CardPanel")
        al = QGridLayout(actions_card)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(8)
        open_dir_btn = QPushButton("Open Data Folder")
        open_dir_btn.clicked.connect(lambda: os.startfile(str(get_data_dir())))  # noqa: S606
        exp_btn = QPushButton("Export JSON Backup...")
        exp_btn.clicked.connect(self._export_all)
        clr_hist_btn = QPushButton("Clear Chat History")
        clr_hist_btn.clicked.connect(self._clear_history)
        clr_clip_btn = QPushButton("Clear Clipboard Log")
        clr_clip_btn.clicked.connect(self._clear_clipboard)
        for idx_b, b in enumerate((open_dir_btn, exp_btn, clr_hist_btn, clr_clip_btn)):
            al.addWidget(b, idx_b // 2, idx_b % 2)
        self._root.addWidget(actions_card)
        self._root.addStretch()
        self._add_footer()
        self._refresh_stats()

    def _refresh_stats(self) -> None:
        mems = len(self.store.list_memories())
        hist = len(self.store.recent_history(500))
        tasks = len(self.store.list_tasks(include_done=True))
        notes = len(self.store.list_notes())
        clips = len(self.store.list_clipboard_history(50))
        sites = len(self.store.get_custom_sites())
        apps = len(self.store.get_custom_apps())
        self.stats_lbl.setText(
            f"Saved locally right now:\n"
            f"• Memories: {mems}   • Chat turns: {hist}   • Tasks: {tasks}   • Notes: {notes}\n"
            f"• Clipboard items: {clips}   • Custom sites: {sites}   • Custom app names: {apps}"
        )

    def _export_all(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Privacy Backup", str(Path.home() / "Desktop" / "heynova_backup.json"), "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(json.dumps(self.store.export_all_json(), indent=2), encoding="utf-8")
                QMessageBox.information(self, "Export Complete", f"Saved backup to {path}")
            except OSError as exc:
                QMessageBox.warning(self, "Export Failed", f"Could not save backup:\n{exc}")

    def _clear_history(self) -> None:
        ans = QMessageBox.question(self, "Clear Chat History", "Delete saved conversation history from local storage?")
        if ans == QMessageBox.StandardButton.Yes:
            self.store.clear_history()
            if self._on_cleared:
                self._on_cleared()
            self._refresh_stats()

    def _clear_clipboard(self) -> None:
        ans = QMessageBox.question(self, "Clear Clipboard Log", "Delete saved clipboard history entries?")
        if ans == QMessageBox.StandardButton.Yes:
            self.store.clear_clipboard()
            self._refresh_stats()


class ReportProblemDialog(_BaseMenuDialog):
    """Compose a problem report with redacted diagnostics and System Check shortcut."""

    def __init__(
        self,
        cfg: HeyNovaConfig,
        store: LocalStore,
        on_system_check: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(
            "Report a Problem",
            "Report a Problem & Diagnostics",
            "Describe what happened. System diagnostics below redact your API keys automatically.",
            width=620,
            height=520,
            parent=parent,
        )
        self._on_system_check = on_system_check

        self.desc_edit = QTextEdit()
        self.desc_edit.setPlaceholderText("What happened or what were you trying to do? (optional)")
        self.desc_edit.setFixedHeight(95)
        self._root.addWidget(self.desc_edit)

        diag_lines = [
            f"HeyNova Version: {APP_VERSION}",
            f"OS: {platform.platform()}",
            f"Timestamp: {dt.datetime.now().isoformat(timespec='seconds')}",
            f"AI Mode: {cfg.ai_provider} | Gemini Model: {cfg.gemini_model} | Local Model: {cfg.llm_model}",
            f"Gemini Keys Configured: {'yes' if bool(cfg.gemini_api_key.strip()) else 'no'} (backups={len(cfg.gemini_fallback_keys)})",
            f"Local Fallback: {cfg.local_auto_fallback} | Local URL: {cfg.llm_base_url}",
            f"STT Mode: {cfg.stt_mode} (auto-fallback={cfg.stt_auto_fallback}) | Language: {cfg.language} | Voice: {cfg.voice_enabled}",
            f"Wake Word: {cfg.wake_word_enabled} | Shape: {cfg.notch_shape}",
            f"DB Path: {store.db_path} (exists={store.db_path.exists()})",
        ]
        self.diag_text = "\n".join(diag_lines)

        diag_box = QTextEdit()
        diag_box.setReadOnly(True)
        diag_box.setPlainText(self.diag_text)
        self._root.addWidget(diag_box, stretch=1)

        copy_btn = QPushButton("Copy Report")
        copy_btn.clicked.connect(self._copy_report)
        save_btn = QPushButton("Save Report (.txt)...")
        save_btn.clicked.connect(self._save_report)
        chk_btn = QPushButton("Run System Check")
        chk_btn.clicked.connect(self._run_check)
        self._add_footer([copy_btn, save_btn, chk_btn])

    def _full_report(self) -> str:
        user_note = self.desc_edit.toPlainText().strip() or "(No description provided)"
        return f"Issue Description:\n{user_note}\n\nDiagnostics:\n{self.diag_text}\n"

    def _copy_report(self) -> None:
        QApplication.clipboard().setText(self._full_report())
        QMessageBox.information(self, "Copied", "Problem report & diagnostics copied to clipboard.")

    def _save_report(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Problem Report", str(Path.home() / "Desktop" / "heynova_report.txt"), "Text (*.txt)"
        )
        if path:
            try:
                Path(path).write_text(self._full_report(), encoding="utf-8")
                QMessageBox.information(self, "Saved", f"Saved report to {path}")
            except OSError as exc:
                QMessageBox.warning(self, "Save Failed", f"Could not write report:\n{exc}")

    def _run_check(self) -> None:
        self.accept()
        self._on_system_check()
