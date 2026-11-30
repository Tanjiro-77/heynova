"""HeyNova Hub Dashboard: Tasks, Notes, Habits, Routines, Snippets, Memories & History."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from heynova.setup_wizard import NovaMascotPill
from heynova.storage import LocalStore
from heynova.theme import enable_dark_titlebar


class DashboardDialog(QDialog):
    """Apple-clean tabbed productivity and data manager matching onboarding."""

    def __init__(self, store: LocalStore, parent=None, initial_tab: int = 0) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("HeyNova Hub")
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            w = min(700, max(540, avail.width() - 40))
            h = min(520, int(avail.height() * 0.80))
            self.resize(w, h)
            self.move(
                avail.x() + (avail.width() - w) // 2,
                avail.y() + max(12, (avail.height() - h) // 2),
            )
        else:
            self.resize(700, 520)
        enable_dark_titlebar(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 18)
        root.setSpacing(12)

        top = QHBoxLayout()
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        h_col = QVBoxLayout()
        header = QLabel("HeyNova Hub")
        header.setStyleSheet("font-size: 20px; font-weight: 800; color: #0F172A;")
        sub = QLabel(f"Tasks, notes, habits, routines & memories stored locally • {store.db_path}")
        sub.setStyleSheet("font-size: 11px; color: #64748B;")
        h_col.addWidget(header)
        h_col.addWidget(sub)
        top.addLayout(h_col, stretch=1)
        root.addLayout(top)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs)

        # 1. Tasks Tab
        tasks_tab = QWidget()
        tl = QVBoxLayout(tasks_tab)
        self.tasks_list = QListWidget()
        tl.addWidget(self.tasks_list)
        t_btns = QHBoxLayout()
        add_t = QPushButton("+ Add Task")
        add_t.setObjectName("PrimaryBtn")
        done_t = QPushButton("✓ Complete Selected")
        add_t.clicked.connect(self._add_task)
        done_t.clicked.connect(self._complete_task)
        t_btns.addWidget(add_t)
        t_btns.addWidget(done_t)
        t_btns.addStretch()
        tl.addLayout(t_btns)
        self.tabs.addTab(tasks_tab, "Tasks")

        # 2. Notes Tab
        notes_tab = QWidget()
        nl = QVBoxLayout(notes_tab)
        self.notes_list = QListWidget()
        nl.addWidget(self.notes_list)
        add_n = QPushButton("+ Add Note")
        add_n.clicked.connect(self._add_note)
        nl.addWidget(add_n)
        self.tabs.addTab(notes_tab, "Notes")

        # 3. Habits & Routines Tab
        hr_tab = QWidget()
        hl = QVBoxLayout(hr_tab)
        hl.addWidget(QLabel("<b>Habits</b>"))
        self.habits_list = QListWidget()
        hl.addWidget(self.habits_list)
        h_btns = QHBoxLayout()
        add_h = QPushButton("+ Add Habit")
        chk_h = QPushButton("✓ Check In Today")
        add_h.clicked.connect(self._add_habit)
        chk_h.clicked.connect(self._checkin_habit)
        h_btns.addWidget(add_h)
        h_btns.addWidget(chk_h)
        h_btns.addStretch()
        hl.addLayout(h_btns)
        hl.addWidget(QLabel("<b>Voice Routines</b>"))
        self.routines_list = QListWidget()
        hl.addWidget(self.routines_list)
        self.tabs.addTab(hr_tab, "Habits & Routines")

        # 4. Snippets & Dictionary Tab
        sd_tab = QWidget()
        sl = QVBoxLayout(sd_tab)
        sl.addWidget(QLabel("<b>Voice Snippets & Personal Dictionary</b>"))
        self.snippets_list = QListWidget()
        sl.addWidget(self.snippets_list)
        self.tabs.addTab(sd_tab, "Snippets & Dict")

        # 5. Memory & History Tab
        mh_tab = QWidget()
        ml = QVBoxLayout(mh_tab)
        ml.addWidget(QLabel("<b>Saved Memories</b>"))
        self.mem_list = QListWidget()
        ml.addWidget(self.mem_list)
        ml.addWidget(QLabel("<b>Recent Conversation History</b>"))
        self.hist_list = QListWidget()
        ml.addWidget(self.hist_list)
        self.tabs.addTab(mh_tab, "Memory & History")

        # 6. Clipboard History Tab
        clip_tab = QWidget()
        cl = QVBoxLayout(clip_tab)
        cl.addWidget(QLabel("<b>Recent Clipboard History (Saved Locally)</b>"))
        self.clip_list = QListWidget()
        cl.addWidget(self.clip_list)
        copy_clip = QPushButton("Copy Selected Item")
        copy_clip.clicked.connect(self._copy_selected_clip)
        cl.addWidget(copy_clip)
        self.tabs.addTab(clip_tab, "Clipboard")

        # Bottom bar
        bottom = QHBoxLayout()
        export_btn = QPushButton("Export All Data (JSON)...")
        export_btn.clicked.connect(self._export_json)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        close_btn = QPushButton("Done")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(export_btn)
        bottom.addWidget(refresh_btn)
        bottom.addStretch()
        bottom.addWidget(close_btn)
        root.addLayout(bottom)

        self.refresh()
        if 0 <= initial_tab < self.tabs.count():
            self.tabs.setCurrentIndex(initial_tab)

    def refresh(self) -> None:
        self.tasks_list.clear()
        for t in self.store.list_tasks(include_done=True):
            mark = "✓" if t.done else "○"
            item = QListWidgetItem(f"{mark} [#{t.id}] {t.title}")
            item.setData(256, t.id)
            self.tasks_list.addItem(item)

        self.notes_list.clear()
        for n in self.store.list_notes():
            self.notes_list.addItem(f"[#{n.id}] {n.content}")

        self.habits_list.clear()
        for h in self.store.list_habits():
            item = QListWidgetItem(f"{h['name']}  —  Streak: {h['streak']} day(s)")
            item.setData(256, h["name"])
            self.habits_list.addItem(item)

        self.routines_list.clear()
        for r in self.store.list_routines():
            self.routines_list.addItem(f"'{r['name']}' → {r['steps_text']}")

        self.snippets_list.clear()
        for trig, exp in self.store.get_snippets().items():
            self.snippets_list.addItem(f"[Snippet] '{trig}' → {exp}")
        for w, c in self.store.get_dictionary().items():
            self.snippets_list.addItem(f"[Dict] '{w}' → {c}")

        self.mem_list.clear()
        for m in self.store.list_memories():
            self.mem_list.addItem(f"• {m.fact}")

        self.hist_list.clear()
        for h in self.store.recent_history(30):
            self.hist_list.addItem(f"[{h['mode']}] You: {h['user_text']}  |  Nova: {h['reply_text']}")

        self.clip_list.clear()
        for c in self.store.list_clipboard_history(20):
            preview = str(c["text"]).replace("\n", " ")[:110]
            item = QListWidgetItem(preview)
            item.setData(256, c["text"])
            self.clip_list.addItem(item)

    def _copy_selected_clip(self) -> None:
        item = self.clip_list.currentItem()
        if item is not None:
            QApplication.clipboard().setText(str(item.data(256) or ""))

    def _add_task(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Task", "Task title:")
        if ok and text.strip():
            self.store.add_task(text.strip())
            self.refresh()

    def _complete_task(self) -> None:
        item = self.tasks_list.currentItem()
        if item is not None:
            tid = item.data(256)
            if tid:
                self.store.complete_task(int(tid))
                self.refresh()

    def _add_note(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Note", "Note content:")
        if ok and text.strip():
            self.store.add_note(text.strip())
            self.refresh()

    def _add_habit(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Habit", "Habit name:")
        if ok and text.strip():
            self.store.add_habit(text.strip())
            self.refresh()

    def _checkin_habit(self) -> None:
        item = self.habits_list.currentItem()
        if item is not None:
            name = str(item.data(256) or "")
            if name:
                self.store.check_in_habit(name, dt.date.today().isoformat())
                self.refresh()

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)

    def _export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export HeyNova Data", str(Path.home() / "Desktop" / "heynova_export.json"), "JSON (*.json)"
        )
        if path:
            Path(path).write_text(json.dumps(self.store.export_all_json(), indent=2), encoding="utf-8")
