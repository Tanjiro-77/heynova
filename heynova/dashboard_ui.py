"""HeyNova Hub Dashboard: searchable, interactive Tasks, Notes, Habits, Routines, Snippets, Memories & Clipboard."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from heynova.setup_wizard import NovaMascotPill
from heynova.storage import LocalStore
from heynova.theme import enable_dark_titlebar


class DashboardDialog(QDialog):
    """Apple-clean searchable productivity and memory hub."""

    def __init__(self, store: LocalStore, parent=None, initial_tab: int = 0) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("HeyNova Hub")
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            w = min(760, max(580, avail.width() - 40))
            h = min(580, int(avail.height() * 0.82))
            self.resize(w, h)
            self.move(
                avail.x() + (avail.width() - w) // 2,
                avail.y() + max(12, (avail.height() - h) // 2),
            )
        else:
            self.resize(760, 580)
        enable_dark_titlebar(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 18)
        root.setSpacing(10)

        top = QHBoxLayout()
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        h_col = QVBoxLayout()
        h_col.setSpacing(2)
        header = QLabel("HeyNova Hub")
        header.setStyleSheet("font-size: 20px; font-weight: 800; color: #0F172A;")
        self.stats_bar = QLabel("")
        self.stats_bar.setStyleSheet("font-size: 11.5px; color: #475569; font-weight: 500;")
        h_col.addWidget(header)
        h_col.addWidget(self.stats_bar)
        top.addLayout(h_col, stretch=1)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("🔍 Search across tasks, notes, memories...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(235)
        self.search_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.search_edit)
        root.addLayout(top)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, stretch=1)

        # 1. Tasks Tab
        tasks_tab = QWidget()
        tl = QVBoxLayout(tasks_tab)
        self.tasks_list = QListWidget()
        self.tasks_list.itemDoubleClicked.connect(lambda _it: self._toggle_task())
        tl.addWidget(self.tasks_list)
        t_btns = QHBoxLayout()
        add_t = QPushButton("+ Add Task")
        add_t.setObjectName("PrimaryBtn")
        done_t = QPushButton("✓ Toggle Done")
        done_t.setObjectName("SoftBtn")
        del_t = QPushButton("Delete")
        del_t.setObjectName("DangerBtn")
        add_t.clicked.connect(self._add_task)
        done_t.clicked.connect(self._toggle_task)
        del_t.clicked.connect(self._delete_task)
        t_btns.addWidget(add_t)
        t_btns.addWidget(done_t)
        t_btns.addWidget(del_t)
        t_btns.addStretch()
        t_hint = QLabel("Double-click any task to toggle done")
        t_hint.setStyleSheet("color: #64748B; font-size: 11px;")
        t_btns.addWidget(t_hint)
        tl.addLayout(t_btns)
        self.tabs.addTab(tasks_tab, "Tasks")

        # 2. Notes Tab
        notes_tab = QWidget()
        nl = QVBoxLayout(notes_tab)
        self.notes_list = QListWidget()
        self.notes_list.itemDoubleClicked.connect(lambda _it: self._copy_note())
        nl.addWidget(self.notes_list)
        n_btns = QHBoxLayout()
        add_n = QPushButton("+ Add Note")
        add_n.setObjectName("PrimaryBtn")
        self.copy_note_btn = QPushButton("Copy")
        self.copy_note_btn.setObjectName("SoftBtn")
        del_n = QPushButton("Delete")
        del_n.setObjectName("DangerBtn")
        add_n.clicked.connect(self._add_note)
        self.copy_note_btn.clicked.connect(self._copy_note)
        del_n.clicked.connect(self._delete_note)
        n_btns.addWidget(add_n)
        n_btns.addWidget(self.copy_note_btn)
        n_btns.addWidget(del_n)
        n_btns.addStretch()
        nl.addLayout(n_btns)
        self.tabs.addTab(notes_tab, "Notes")

        # 3. Habits & Routines Tab
        hr_tab = QWidget()
        hl = QVBoxLayout(hr_tab)
        hl.addWidget(QLabel("<b>Habits</b>"))
        self.habits_list = QListWidget()
        self.habits_list.itemDoubleClicked.connect(lambda _it: self._checkin_habit())
        hl.addWidget(self.habits_list)
        h_btns = QHBoxLayout()
        add_h = QPushButton("+ Add Habit")
        add_h.setObjectName("PrimaryBtn")
        chk_h = QPushButton("✓ Check In Today")
        chk_h.setObjectName("SoftBtn")
        del_h = QPushButton("Delete Habit")
        del_h.setObjectName("DangerBtn")
        add_h.clicked.connect(self._add_habit)
        chk_h.clicked.connect(self._checkin_habit)
        del_h.clicked.connect(self._delete_habit)
        h_btns.addWidget(add_h)
        h_btns.addWidget(chk_h)
        h_btns.addWidget(del_h)
        h_btns.addStretch()
        hl.addLayout(h_btns)

        hl.addWidget(QLabel("<b>Voice Routines</b>"))
        self.routines_list = QListWidget()
        hl.addWidget(self.routines_list)
        r_btns = QHBoxLayout()
        add_r = QPushButton("+ Add Routine")
        add_r.setObjectName("SoftBtn")
        add_r.clicked.connect(self._add_routine)
        r_btns.addWidget(add_r)
        r_btns.addStretch()
        hl.addLayout(r_btns)
        self.tabs.addTab(hr_tab, "Habits & Routines")

        # 4. Snippets & Dictionary Tab
        sd_tab = QWidget()
        sl = QVBoxLayout(sd_tab)
        sl.addWidget(QLabel("<b>Voice Snippets & Personal Dictionary</b>"))
        self.snippets_list = QListWidget()
        sl.addWidget(self.snippets_list)
        sd_btns = QHBoxLayout()
        add_sn = QPushButton("+ Add Snippet")
        add_sn.setObjectName("PrimaryBtn")
        add_dc = QPushButton("+ Add Dict Fix")
        add_dc.setObjectName("SoftBtn")
        add_sn.clicked.connect(self._add_snippet)
        add_dc.clicked.connect(self._add_dict_word)
        sd_btns.addWidget(add_sn)
        sd_btns.addWidget(add_dc)
        sd_btns.addStretch()
        sl.addLayout(sd_btns)
        self.tabs.addTab(sd_tab, "Snippets & Dict")

        # 5. Memory & History Tab
        mh_tab = QWidget()
        ml = QVBoxLayout(mh_tab)
        ml.addWidget(QLabel("<b>Saved Memories</b>"))
        self.mem_list = QListWidget()
        ml.addWidget(self.mem_list)
        m_btns = QHBoxLayout()
        add_m = QPushButton("+ Add Memory")
        add_m.setObjectName("SoftBtn")
        del_m = QPushButton("Forget Selected")
        del_m.setObjectName("DangerBtn")
        add_m.clicked.connect(self._add_memory)
        del_m.clicked.connect(self._delete_memory)
        m_btns.addWidget(add_m)
        m_btns.addWidget(del_m)
        m_btns.addStretch()
        ml.addLayout(m_btns)

        ml.addWidget(QLabel("<b>Recent Conversation History</b>"))
        self.hist_list = QListWidget()
        ml.addWidget(self.hist_list)
        self.tabs.addTab(mh_tab, "Memory & History")

        # 6. Clipboard History Tab
        clip_tab = QWidget()
        cl = QVBoxLayout(clip_tab)
        cl.addWidget(QLabel("<b>Recent Clipboard History (Double-click to copy)</b>"))
        self.clip_list = QListWidget()
        self.clip_list.itemDoubleClicked.connect(lambda _it: self._copy_selected_clip())
        cl.addWidget(self.clip_list)
        c_btns = QHBoxLayout()
        self.copy_clip_btn = QPushButton("Copy Selected Item")
        self.copy_clip_btn.setObjectName("SoftBtn")
        self.copy_clip_btn.clicked.connect(self._copy_selected_clip)
        c_btns.addWidget(self.copy_clip_btn)
        c_btns.addStretch()
        cl.addLayout(c_btns)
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
        tasks = self.store.list_tasks(include_done=True)
        open_tasks = sum(1 for t in tasks if not t.done)
        self.tasks_list.clear()
        for t in tasks:
            mark = "✓" if t.done else "○"
            item = QListWidgetItem(f"{mark} [#{t.id}] {t.title}")
            item.setData(Qt.ItemDataRole.UserRole, t.id)
            if t.done:
                item.setForeground(Qt.GlobalColor.gray)
            self.tasks_list.addItem(item)

        notes = self.store.list_notes()
        self.notes_list.clear()
        for n in notes:
            item = QListWidgetItem(f"[#{n.id}] {n.content}")
            item.setData(Qt.ItemDataRole.UserRole, (n.id, n.content))
            self.notes_list.addItem(item)

        habits = self.store.list_habits()
        self.habits_list.clear()
        for h in habits:
            item = QListWidgetItem(f"🔥 {h['name']}  —  Streak: {h['streak']} day(s)")
            item.setData(Qt.ItemDataRole.UserRole, h["name"])
            self.habits_list.addItem(item)

        self.routines_list.clear()
        for r in self.store.list_routines():
            self.routines_list.addItem(f"▶ '{r['name']}' → {r['steps_text']}")

        self.snippets_list.clear()
        for trig, exp in self.store.get_snippets().items():
            self.snippets_list.addItem(f"[Snippet] '{trig}' → {exp}")
        for w, c in self.store.get_dictionary().items():
            self.snippets_list.addItem(f"[Dict] '{w}' → {c}")

        mems = self.store.list_memories()
        self.mem_list.clear()
        for m in mems:
            item = QListWidgetItem(f"• {m.fact}")
            item.setData(Qt.ItemDataRole.UserRole, m.id)
            self.mem_list.addItem(item)

        self.hist_list.clear()
        for h in self.store.recent_history(40):
            self.hist_list.addItem(f"[{h['mode']}] You: {h['user_text']}  |  Nova: {h['reply_text']}")

        self.clip_list.clear()
        for c in self.store.list_clipboard_history(25):
            preview = str(c["text"]).replace("\n", " ")[:120]
            item = QListWidgetItem(preview)
            item.setData(Qt.ItemDataRole.UserRole, c["text"])
            self.clip_list.addItem(item)

        self.stats_bar.setText(
            f"{open_tasks} open task(s)  •  {len(notes)} note(s)  •  "
            f"{len(habits)} habit(s)  •  {len(mems)} saved memories"
        )
        self._apply_filter(self.search_edit.text())

    def _apply_filter(self, raw_query: str) -> None:
        q = raw_query.strip().lower()
        for lw in (
            self.tasks_list,
            self.notes_list,
            self.habits_list,
            self.routines_list,
            self.snippets_list,
            self.mem_list,
            self.hist_list,
            self.clip_list,
        ):
            for idx in range(lw.count()):
                it = lw.item(idx)
                it.setHidden(bool(q) and (q not in it.text().lower()))

    def _flash_copied(self, btn: QPushButton, default_label: str) -> None:
        btn.setText("Copied ✓")
        QTimer.singleShot(1400, btn, lambda: btn.setText(default_label))

    def _copy_selected_clip(self) -> None:
        item = self.clip_list.currentItem()
        if item is not None:
            QApplication.clipboard().setText(str(item.data(Qt.ItemDataRole.UserRole) or ""))
            self._flash_copied(self.copy_clip_btn, "Copy Selected Item")

    def _add_task(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Task", "Task title:")
        if ok and text.strip():
            self.store.add_task(text.strip())
            self.refresh()

    def _toggle_task(self) -> None:
        item = self.tasks_list.currentItem()
        if item is not None:
            tid = item.data(Qt.ItemDataRole.UserRole)
            if tid:
                self.store.toggle_task(int(tid))
                self.refresh()

    def _delete_task(self) -> None:
        item = self.tasks_list.currentItem()
        if item is not None:
            tid = item.data(Qt.ItemDataRole.UserRole)
            if tid:
                self.store.delete_task(int(tid))
                self.refresh()

    def _add_note(self) -> None:
        text, ok = QInputDialog.getMultiLineText(self, "Add Note", "Note content:")
        if ok and text.strip():
            self.store.add_note(text.strip())
            self.refresh()

    def _copy_note(self) -> None:
        item = self.notes_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and len(data) == 2:
                QApplication.clipboard().setText(str(data[1]))
                self._flash_copied(self.copy_note_btn, "Copy")

    def _delete_note(self) -> None:
        item = self.notes_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and data[0]:
                self.store.delete_note(int(data[0]))
                self.refresh()

    def _add_habit(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Habit", "Habit name:")
        if ok and text.strip():
            self.store.add_habit(text.strip())
            self.refresh()

    def _checkin_habit(self) -> None:
        item = self.habits_list.currentItem()
        if item is not None:
            name = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if name:
                self.store.check_in_habit(name, dt.date.today().isoformat())
                self.refresh()

    def _delete_habit(self) -> None:
        item = self.habits_list.currentItem()
        if item is not None:
            name = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if name:
                self.store.delete_habit(name)
                self.refresh()

    def _add_routine(self) -> None:
        name, ok = QInputDialog.getText(self, "Add Voice Routine", "Trigger phrase (e.g. 'morning routine'):")
        if not ok or not name.strip():
            return
        steps, ok2 = QInputDialog.getText(self, "Add Voice Routine", "Comma/then-separated commands:")
        if ok2 and steps.strip():
            self.store.save_routine(name.strip(), steps.strip())
            self.refresh()

    def _add_snippet(self) -> None:
        trig, ok = QInputDialog.getText(self, "Add Voice Snippet", "Spoken trigger phrase (e.g. 'my email'):")
        if not ok or not trig.strip():
            return
        exp, ok2 = QInputDialog.getMultiLineText(self, "Add Voice Snippet", "Expanded text:")
        if ok2 and exp.strip():
            self.store.save_snippet(trig.strip(), exp.strip())
            self.refresh()

    def _add_dict_word(self) -> None:
        wrong, ok = QInputDialog.getText(self, "Personal Dictionary", "Misheard word/phrase:")
        if not ok or not wrong.strip():
            return
        right, ok2 = QInputDialog.getText(self, "Personal Dictionary", "Always replace with:")
        if ok2 and right.strip():
            self.store.add_dictionary_word(wrong.strip(), right.strip())
            self.refresh()

    def _add_memory(self) -> None:
        fact, ok = QInputDialog.getText(self, "Add Memory", "Fact for HeyNova to always remember:")
        if ok and fact.strip():
            self.store.add_memory(fact.strip())
            self.refresh()

    def _delete_memory(self) -> None:
        item = self.mem_list.currentItem()
        if item is not None:
            mid = item.data(Qt.ItemDataRole.UserRole)
            if mid:
                self.store.delete_memory_by_id(int(mid))
                self.refresh()

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)

    def _export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export HeyNova Data", str(Path.home() / "Desktop" / "heynova_export.json"), "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(json.dumps(self.store.export_all_json(), indent=2), encoding="utf-8")
                QMessageBox.information(self, "Export Complete", f"Saved backup to {path}")
            except OSError as exc:
                QMessageBox.warning(self, "Export Failed", f"Could not write backup file:\n{exc}")
