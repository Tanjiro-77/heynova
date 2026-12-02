"""Interactive theme-aware dialogs backing the HeyNova right-click Menu grid actions."""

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
from heynova.theme import InlineToast, apply_dialog_theme, flash_button, make_card


class _BaseMenuDialog(QDialog):
    """Shared Light/Dark theme-aware layout & positioning for Menu feature dialogs."""

    def __init__(
        self,
        title: str,
        heading: str,
        subtitle: str,
        width: int = 660,
        height: int = 520,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            w = min(width, max(480, avail.width() - 40))
            h = min(height, int(avail.height() * 0.84))
            self.resize(w, h)
            self.move(avail.x() + (avail.width() - w) // 2, avail.y() + max(16, (avail.height() - h) // 2))
        else:
            self.resize(width, height)
        apply_dialog_theme(self)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(20, 16, 20, 16)
        self._root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        hdr_col = QVBoxLayout()
        hdr_col.setSpacing(2)
        h_lbl = QLabel(heading)
        h_lbl.setObjectName("HeaderTitle")
        s_lbl = QLabel(subtitle)
        s_lbl.setWordWrap(True)
        s_lbl.setObjectName("HeaderSub")
        hdr_col.addWidget(h_lbl)
        hdr_col.addWidget(s_lbl)
        top.addLayout(hdr_col, stretch=1)
        self._root.addLayout(top)
        self.toast = InlineToast()

    def _add_footer(self, left_widgets: list[QWidget] | None = None, close_text: str = "Done") -> None:
        row = QHBoxLayout()
        row.setSpacing(8)
        for w in left_widgets or []:
            row.addWidget(w)
        row.addStretch(1)
        row.addWidget(self.toast)
        done_btn = QPushButton(close_text)
        done_btn.setObjectName("PrimaryBtn")
        done_btn.clicked.connect(self.accept)
        row.addWidget(done_btn)
        self._root.addLayout(row)

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)


class WhatNovaCanDoDialog(_BaseMenuDialog):
    """Searchable interactive showcase of HeyNova capabilities with 1-click Try buttons."""

    def __init__(self, run_prompt_cb: Callable[[str], None], parent=None) -> None:
        super().__init__(
            "What Nova Can Do",
            "What Nova Can Do",
            "Click any Try button below to test a feature right now, or speak naturally with 'Hey Nova'.",
            width=690,
            height=560,
            parent=parent,
        )
        self._run_prompt = run_prompt_cb

        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Search capabilities (e.g. Word, Hindi, PowerPoint, battery, PDF)...")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._filter_cards)
        self._root.addWidget(self.filter_edit)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 6, 0)
        col.setSpacing(10)

        sections = [
            (
                "Voice → Microsoft Word Live Sync & Document Studio",
                [
                    ("Explain artificial intelligence in 4 lines and write these lines in Word", "Try in Word"),
                    ("Make a Word file about renewable energy on Desktop", "Live Word Doc"),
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
            (
                "Autonomous Copilot, Second Brain, Undo & Pocket Remote",
                [
                    ("Index my documents", "Index Brain"),
                    ("Search my second brain for notes and files", "Search Brain"),
                    ("Start meeting copilot", "Meeting Live"),
                    ("Start pocket remote", "Phone QR"),
                    ("List browser tabs", "Browser Tabs"),
                    ("Undo what you just did", "Undo Vault"),
                ],
            ),
        ]

        self._section_cards: list[tuple[QFrame, str, list[tuple[QWidget, str]]]] = []
        for cat_title, examples in sections:
            card = QFrame()
            card.setObjectName("CardPanel")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(8)
            t = QLabel(cat_title)
            t.setObjectName("CardTitle")
            cl.addWidget(t)
            row_items: list[tuple[QWidget, str]] = []
            for prompt, btn_lbl in examples:
                row_w = QWidget()
                row = QHBoxLayout(row_w)
                row.setContentsMargins(0, 0, 0, 0)
                p_lbl = QLabel(f'“{prompt}”')
                p_lbl.setWordWrap(True)
                p_lbl.setObjectName("BodyText")
                try_btn = QPushButton(btn_lbl)
                try_btn.setObjectName("SoftBtn")
                try_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                try_btn.clicked.connect(lambda _=False, p=prompt: self._try(p))
                row.addWidget(p_lbl, stretch=1)
                row.addWidget(try_btn)
                cl.addWidget(row_w)
                row_items.append((row_w, f"{cat_title} {prompt} {btn_lbl}".lower()))
            col.addWidget(card)
            self._section_cards.append((card, cat_title.lower(), row_items))

        col.addStretch()
        scroll.setWidget(inner)
        self._root.addWidget(scroll, stretch=1)
        self._add_footer()

    def _filter_cards(self, raw_q: str) -> None:
        q = raw_q.strip().lower()
        for card, _cat, rows in self._section_cards:
            any_vis = False
            for rw, haystack in rows:
                vis = (not q) or (q in haystack)
                rw.setVisible(vis)
                if vis:
                    any_vis = True
            card.setVisible(any_vis)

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
        self.name_in = QLineEdit()
        self.name_in.setPlaceholderText("Site name (e.g. github)")
        self.url_in = QLineEdit()
        self.url_in.setPlaceholderText("URL (e.g. https://github.com)")
        self.url_in.returnPressed.connect(self._add_site)
        add_btn = QPushButton("+ Add Site")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._add_site)
        fl.addWidget(self.name_in, stretch=2)
        fl.addWidget(self.url_in, stretch=3)
        fl.addWidget(add_btn)
        self._root.addWidget(form)

        self.search_in = QLineEdit()
        self.search_in.setPlaceholderText("Filter custom & built-in sites...")
        self.search_in.setClearButtonEnabled(True)
        self.search_in.textChanged.connect(self._apply_filter)
        self._root.addWidget(self.search_in)

        self.list_w = QListWidget()
        self.list_w.itemDoubleClicked.connect(lambda _item: self._open_selected())
        self._root.addWidget(self.list_w, stretch=1)

        open_btn = QPushButton("Open Selected")
        open_btn.setObjectName("SoftBtn")
        open_btn.clicked.connect(self._open_selected)
        del_btn = QPushButton("Remove Custom")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self._delete_selected)
        self._add_footer([open_btn, del_btn])
        self._refresh()

    def _refresh(self) -> None:
        self.list_w.clear()
        for name, url in self.store.get_custom_sites().items():
            it = QListWidgetItem(f"★ [Custom]  {name}  →  {url}")
            it.setData(Qt.ItemDataRole.UserRole, ("custom", name, url))
            self.list_w.addItem(it)
        for name, (url, _clip) in sorted(WEB_APPS.items()):
            it = QListWidgetItem(f"[Built-in]  {name}  →  {url}")
            it.setData(Qt.ItemDataRole.UserRole, ("builtin", name, url))
            self.list_w.addItem(it)
        self._apply_filter(self.search_in.text())

    def _apply_filter(self, raw_q: str) -> None:
        q = raw_q.strip().lower()
        for idx in range(self.list_w.count()):
            it = self.list_w.item(idx)
            it.setHidden(bool(q) and (q not in it.text().lower()))

    def _add_site(self) -> None:
        name = self.name_in.text().strip().lower()
        url = self.url_in.text().strip()
        if not name or not url:
            self.toast.show_message("Enter both a site name and URL", kind="warn")
            return
        self.store.save_custom_site(name, url)
        self.name_in.clear()
        self.url_in.clear()
        self._refresh()
        self.toast.show_message(f"✓ Saved '{name}'")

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
            self.toast.show_message("Built-in sites cannot be removed", kind="warn")
            return
        self.store.delete_custom_site(name)
        self._refresh()
        self.toast.show_message(f"Removed '{name}'", kind="info")


class AppNamesDialog(_BaseMenuDialog):
    """Manage custom Windows app aliases ('open <app name>') + inspect built-in app names."""

    def __init__(self, store: LocalStore, parent=None) -> None:
        super().__init__(
            "App Names",
            "App Names & Aliases",
            "Create custom spoken app names (e.g. 'open my editor') or browse built-in Windows app shortcuts.",
            width=640,
            height=520,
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
        self.target_in.returnPressed.connect(self._add_app)
        browse_btn = QPushButton("Browse...")
        browse_btn.setObjectName("SoftBtn")
        browse_btn.clicked.connect(self._browse_exe)
        add_btn = QPushButton("+ Add App")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._add_app)
        fl.addWidget(self.alias_in, stretch=2)
        fl.addWidget(self.target_in, stretch=3)
        fl.addWidget(browse_btn)
        fl.addWidget(add_btn)
        self._root.addWidget(form)

        self.search_in = QLineEdit()
        self.search_in.setPlaceholderText("Filter custom & built-in apps...")
        self.search_in.setClearButtonEnabled(True)
        self.search_in.textChanged.connect(self._apply_filter)
        self._root.addWidget(self.search_in)

        self.list_w = QListWidget()
        self.list_w.itemDoubleClicked.connect(lambda _item: self._launch_selected())
        self._root.addWidget(self.list_w, stretch=1)

        launch_btn = QPushButton("Launch Selected")
        launch_btn.setObjectName("SoftBtn")
        launch_btn.clicked.connect(self._launch_selected)
        del_btn = QPushButton("Remove Custom")
        del_btn.setObjectName("DangerBtn")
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
            it = QListWidgetItem(f"★ [Custom]  {name}  →  {target}")
            it.setData(Qt.ItemDataRole.UserRole, ("custom", name, target))
            self.list_w.addItem(it)
        for name, (target, _clip) in sorted(APP_MAP.items()):
            it = QListWidgetItem(f"[Built-in]  {name}  →  {target}")
            it.setData(Qt.ItemDataRole.UserRole, ("builtin", name, target))
            self.list_w.addItem(it)
        self._apply_filter(self.search_in.text())

    def _apply_filter(self, raw_q: str) -> None:
        q = raw_q.strip().lower()
        for idx in range(self.list_w.count()):
            it = self.list_w.item(idx)
            it.setHidden(bool(q) and (q not in it.text().lower()))

    def _add_app(self) -> None:
        alias = self.alias_in.text().strip().lower()
        target = self.target_in.text().strip()
        if not alias or not target:
            self.toast.show_message("Enter both a nickname and target path", kind="warn")
            return
        self.store.save_custom_app(alias, target)
        self.alias_in.clear()
        self.target_in.clear()
        self._refresh()
        self.toast.show_message(f"✓ Saved '{alias}'")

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
            self.toast.show_message("Built-in shortcuts cannot be removed", kind="warn")
            return
        self.store.delete_custom_app(name)
        self._refresh()
        self.toast.show_message(f"Removed '{name}'", kind="info")


class GuideDialog(_BaseMenuDialog):
    """Interactive guide for HeyNova shortcuts, notch controls, and welcome tour."""

    def __init__(self, on_run_setup: Callable[[], None], parent=None) -> None:
        super().__init__(
            "HeyNova Guide",
            "HeyNova Quick Guide",
            "Master voice commands, notch gestures, hotkeys, and Look customization in seconds.",
            width=630,
            height=520,
            parent=parent,
        )
        self._on_run_setup = on_run_setup

        hk_card, hk_l = make_card("Global Hotkeys (Work in Any App)")
        for keys, desc in (
            ("Ctrl + Alt + Space", "Ask / Voice Command"),
            ("Ctrl + Alt + D", "Voice Dictate cleanly into active app"),
            ("Ctrl + Alt + W", "AI Write / Rewrite selected text"),
            ("Ctrl + Alt + K", "Open Spotlight Type Bar inside the Notch"),
            ("Ctrl + Alt + V", "Open Clipboard Studio & AI Magic Paste"),
        ):
            r = QHBoxLayout()
            r.setSpacing(10)
            k = QLabel(keys)
            k.setObjectName("BadgeChip")
            k.setMinimumWidth(145)
            k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            d = QLabel(desc)
            d.setObjectName("BodyText")
            r.addWidget(k)
            r.addWidget(d, stretch=1)
            hk_l.addLayout(r)
        self._root.addWidget(hk_card)

        g_card, g_l = make_card("Notch Gestures & Customization")
        for line in (
            "• Hover the top notch to expand Chameleon quick-action chips, live status & controls",
            "• Drag any file, PDF, image, or URL onto the Notch to open the Drop Shelf",
            "• Double-click the notch to open the Spotlight Type Bar; middle-click to Pin open",
            "• Right-click the notch anytime to open the 16-tile Menu & Look customizer",
            "• Drag downward to detach as a floating Island; drag to top edge to dock back",
        ):
            lbl = QLabel(line)
            lbl.setWordWrap(True)
            lbl.setObjectName("BodyText")
            g_l.addWidget(lbl)
        self._root.addWidget(g_card)

        m_card, m_l = make_card("Multilingual & Live Word Writing")
        for line in (
            "• Speak naturally in English, हिन्दी Hindi, 日本語 Japanese, or 16+ languages",
            "• End any request with '...and write these lines in Word' to sync live word-by-word",
        ):
            lbl = QLabel(line)
            lbl.setWordWrap(True)
            lbl.setObjectName("BodyText")
            m_l.addWidget(lbl)
        self._root.addWidget(m_card)

        self._root.addStretch()
        tour_btn = QPushButton("Open Welcome Setup Tour")
        tour_btn.setObjectName("SoftBtn")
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
            width=620,
            height=490,
            parent=parent,
        )
        self.store = store
        self._on_cleared = on_cleared

        summary_card, sl = make_card("Local Storage Overview")
        self.stat_grid = QGridLayout()
        self.stat_grid.setSpacing(8)
        self._stat_labels: dict[str, QLabel] = {}
        for idx, (key, title) in enumerate(
            (
                ("memories", "Memories"),
                ("history", "Chat Turns"),
                ("tasks", "Tasks"),
                ("notes", "Notes"),
                ("clipboard", "Clipboard"),
                ("shortcuts", "Sites & Apps"),
            )
        ):
            tile = QFrame()
            tile.setObjectName("SubCard")
            tl = QVBoxLayout(tile)
            tl.setContentsMargins(10, 8, 10, 8)
            tl.setSpacing(2)
            val_lbl = QLabel("0")
            val_lbl.setObjectName("HeaderTitle")
            name_lbl = QLabel(title)
            name_lbl.setObjectName("MutedLabel")
            tl.addWidget(val_lbl)
            tl.addWidget(name_lbl)
            self._stat_labels[key] = val_lbl
            self.stat_grid.addWidget(tile, idx // 3, idx % 3)
        sl.addLayout(self.stat_grid)

        note = QLabel(
            "Your tasks, notes, memories, chat history, API key, and Look preferences never auto-sync to external "
            "servers and remain intact across HeyNova updates."
        )
        note.setWordWrap(True)
        note.setObjectName("MutedLabel")
        sl.addWidget(note)
        self._root.addWidget(summary_card)

        actions_card, ac_l = make_card("Data & Cleanup Actions")
        al = QGridLayout()
        al.setSpacing(8)
        open_dir_btn = QPushButton("Open Data Folder")
        open_dir_btn.setObjectName("SoftBtn")
        open_dir_btn.clicked.connect(lambda: os.startfile(str(get_data_dir())))  # noqa: S606
        exp_btn = QPushButton("Export JSON Backup...")
        exp_btn.setObjectName("SoftBtn")
        exp_btn.clicked.connect(self._export_all)
        clr_hist_btn = QPushButton("Clear Chat History")
        clr_hist_btn.setObjectName("DangerBtn")
        clr_hist_btn.clicked.connect(self._clear_history)
        clr_clip_btn = QPushButton("Clear Clipboard Log")
        clr_clip_btn.setObjectName("DangerBtn")
        clr_clip_btn.clicked.connect(self._clear_clipboard)
        for idx_b, b in enumerate((open_dir_btn, exp_btn, clr_hist_btn, clr_clip_btn)):
            al.addWidget(b, idx_b // 2, idx_b % 2)
        ac_l.addLayout(al)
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
        shortcuts = len(self.store.get_custom_sites()) + len(self.store.get_custom_apps())
        for k, v in (
            ("memories", mems),
            ("history", hist),
            ("tasks", tasks),
            ("notes", notes),
            ("clipboard", clips),
            ("shortcuts", shortcuts),
        ):
            self._stat_labels[k].setText(str(v))

    def _export_all(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Privacy Backup", str(Path.home() / "Desktop" / "heynova_backup.json"), "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(json.dumps(self.store.export_all_json(), indent=2), encoding="utf-8")
                self.toast.show_message("✓ Backup exported")
            except OSError as exc:
                QMessageBox.warning(self, "Export Failed", f"Could not save backup:\n{exc}")

    def _clear_history(self) -> None:
        ans = QMessageBox.question(self, "Clear Chat History", "Delete saved conversation history from local storage?")
        if ans == QMessageBox.StandardButton.Yes:
            self.store.clear_history()
            if self._on_cleared:
                self._on_cleared()
            self._refresh_stats()
            self.toast.show_message("Chat history cleared", kind="info")

    def _clear_clipboard(self) -> None:
        ans = QMessageBox.question(self, "Clear Clipboard Log", "Delete saved clipboard history entries?")
        if ans == QMessageBox.StandardButton.Yes:
            self.store.clear_clipboard()
            self._refresh_stats()
            self.toast.show_message("Clipboard log cleared", kind="info")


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
            width=640,
            height=540,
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
            f"Wake Word: {cfg.wake_word_enabled} | Shape: {cfg.notch_shape} | Theme: {cfg.ui_theme}",
            f"DB Path: {store.db_path} (exists={store.db_path.exists()})",
        ]
        self.diag_text = "\n".join(diag_lines)

        diag_box = QTextEdit()
        diag_box.setReadOnly(True)
        diag_box.setPlainText(self.diag_text)
        self._root.addWidget(diag_box, stretch=1)

        self.copy_btn = QPushButton("Copy Report")
        self.copy_btn.setObjectName("SoftBtn")
        self.copy_btn.clicked.connect(self._copy_report)
        save_btn = QPushButton("Save (.txt)...")
        save_btn.clicked.connect(self._save_report)
        bundle_btn = QPushButton("Bundle (.zip)...")
        bundle_btn.clicked.connect(self._save_support_bundle)
        chk_btn = QPushButton("System Check")
        chk_btn.setObjectName("SoftBtn")
        chk_btn.clicked.connect(self._run_check)
        self._add_footer([self.copy_btn, save_btn, bundle_btn, chk_btn])

    def _save_support_bundle(self) -> None:
        import zipfile

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Support Bundle",
            str(Path.home() / "Desktop" / "heynova_support_bundle.zip"),
            "ZIP Archive (*.zip)",
        )
        if not path:
            return
        try:
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("report.txt", self._full_report())
                zf.writestr(
                    "metadata.json",
                    json.dumps(
                        {
                            "app": "HeyNova",
                            "version": APP_VERSION,
                            "os": platform.platform(),
                            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
                        },
                        indent=2,
                    ),
                )
            self.toast.show_message("✓ Support bundle saved")
        except OSError as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not write bundle:\n{exc}")

    def _full_report(self) -> str:
        user_note = self.desc_edit.toPlainText().strip() or "(No description provided)"
        return f"Issue Description:\n{user_note}\n\nDiagnostics:\n{self.diag_text}\n"

    def _copy_report(self) -> None:
        QApplication.clipboard().setText(self._full_report())
        flash_button(self.copy_btn, "Copied ✓", "Copy Report")
        self.toast.show_message("✓ Report copied to clipboard")

    def _save_report(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Problem Report", str(Path.home() / "Desktop" / "heynova_report.txt"), "Text (*.txt)"
        )
        if path:
            try:
                Path(path).write_text(self._full_report(), encoding="utf-8")
                self.toast.show_message("✓ Saved report")
            except OSError as exc:
                QMessageBox.warning(self, "Save Failed", f"Could not write report:\n{exc}")

    def _run_check(self) -> None:
        self.accept()
        self._on_system_check()
