"""HeyNova Hub Dashboard: modern sidebar workspace for Tasks, Notes, Habits, Routines, Snippets, Memories & Clipboard."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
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
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from heynova.canvas_studio import CanvasStudioDialog
from heynova.deep_research import ResearchSessionControl, run_deep_research
from heynova.rag_brain import get_semantic_brain
from heynova.setup_wizard import NovaLogoBadge
from heynova.storage import LocalStore
from heynova.theme import InlineToast, apply_dialog_theme, flash_button, get_theme_tokens, make_card


class DashboardDialog(QDialog):
    """Modern Apple/Linear-inspired searchable productivity & memory hub."""

    _NAV_ITEMS = (
        ("Tasks", "✓"),
        ("Notes", "✎"),
        ("Habits & Routines", "🔥"),
        ("Snippets & Dict", "⌘"),
        ("Memory & History", "◈"),
        ("Clipboard", "⧉"),
        ("Automations", "⚡"),
        ("Second Brain", "✦"),
        ("Projects & Gems", "❖"),
        ("Research & Audit", "🔭"),
    )

    def __init__(
        self,
        store: LocalStore,
        parent=None,
        initial_tab: int = 0,
        cfg=None,
        llm=None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.cfg = cfg
        self.llm = llm
        self.setWindowTitle("HeyNova Hub")
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            w = min(1040, max(720, avail.width() - 40))
            h = min(710, int(avail.height() * 0.88))
            self.resize(w, h)
            self.move(
                avail.x() + (avail.width() - w) // 2,
                avail.y() + max(12, (avail.height() - h) // 2),
            )
        else:
            self.resize(980, 680)
        apply_dialog_theme(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # Header
        top = QHBoxLayout()
        top.setSpacing(12)
        self._mascot = NovaLogoBadge(size=54)
        top.addWidget(self._mascot)

        h_col = QVBoxLayout()
        h_col.setSpacing(2)
        header = QLabel("HeyNova Hub")
        header.setObjectName("HeaderTitle")
        self.stats_bar = QLabel("")
        self.stats_bar.setObjectName("HeaderSub")
        h_col.addWidget(header)
        h_col.addWidget(self.stats_bar)
        top.addLayout(h_col, stretch=1)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search everything... (Ctrl+F)")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(260)
        self.search_edit.textChanged.connect(self._apply_filter)
        top.addWidget(self.search_edit)
        root.addLayout(top)

        # Main workspace: Left Sidebar + Right Stacked Content
        body = QHBoxLayout()
        body.setSpacing(14)

        sidebar = QFrame()
        sidebar.setObjectName("SidebarRail")
        sidebar.setFixedWidth(200)
        sb_l = QVBoxLayout(sidebar)
        sb_l.setContentsMargins(10, 12, 10, 12)
        sb_l.setSpacing(4)

        sec_lbl = QLabel("WORKSPACE")
        sec_lbl.setObjectName("SectionTitle")
        sec_lbl.setContentsMargins(6, 0, 6, 4)
        sb_l.addWidget(sec_lbl)

        self._nav_btns: list[QPushButton] = []
        for idx, (label, icon_ch) in enumerate(self._NAV_ITEMS):
            btn = QPushButton(f"{icon_ch}  {label}")
            btn.setObjectName("NavBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self._nav_btns.append(btn)
            sb_l.addWidget(btn)

        sb_l.addStretch(1)

        tip_card = QFrame()
        tip_card.setObjectName("SubCard")
        tc_l = QVBoxLayout(tip_card)
        tc_l.setContentsMargins(10, 9, 10, 9)
        tc_l.setSpacing(3)
        tc_t = QLabel("Quick Shortcuts")
        tc_t.setObjectName("SectionTitle")
        tc_b = QLabel("Ctrl+F  Search all\nEnter   Quick add\nDel     Remove item")
        tc_b.setObjectName("MutedLabel")
        tc_l.addWidget(tc_t)
        tc_l.addWidget(tc_b)
        sb_l.addWidget(tip_card)
        body.addWidget(sidebar)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, stretch=1)
        root.addLayout(body, stretch=1)

        self._build_tasks_page()
        self._build_notes_page()
        self._build_habits_page()
        self._build_snippets_page()
        self._build_memory_page()
        self._build_clipboard_page()
        self._build_automations_page()
        self._build_second_brain_page()
        self._build_projects_gems_page()
        self._build_research_audit_page()

        # Footer
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        export_btn = QPushButton("Export Backup (JSON)...")
        export_btn.clicked.connect(self._export_json)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        self.toast = InlineToast()
        close_btn = QPushButton("Done")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(export_btn)
        bottom.addWidget(refresh_btn)
        bottom.addStretch(1)
        bottom.addWidget(self.toast)
        bottom.addWidget(close_btn)
        root.addLayout(bottom)

        # Keyboard shortcuts
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, activated=self._delete_current_on_page)

        self.refresh()
        target_idx = initial_tab if 0 <= initial_tab < self.stack.count() else 0
        self._switch_page(target_idx)

    # ── Page Builders ──────────────────────────────────────────────────────────

    def _build_tasks_page(self) -> None:
        page, lay = make_card("Tasks", "Track action items created by voice or typed right here.")

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.task_input = QLineEdit()
        self.task_input.setPlaceholderText("Add a task and press Enter...")
        self.task_input.returnPressed.connect(self._add_task_inline)
        add_t = QPushButton("+ Add Task")
        add_t.setObjectName("PrimaryBtn")
        add_t.clicked.connect(self._add_task_inline)
        add_row.addWidget(self.task_input, stretch=1)
        add_row.addWidget(add_t)
        lay.addLayout(add_row)

        self.tasks_list = QListWidget()
        self.tasks_list.itemDoubleClicked.connect(lambda _it: self._toggle_task())
        lay.addWidget(self.tasks_list, stretch=1)

        self.tasks_empty = QLabel("No tasks match right now. Type above or say 'Add task review slides'.")
        self.tasks_empty.setObjectName("EmptyState")
        self.tasks_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tasks_empty.setVisible(False)
        lay.addWidget(self.tasks_empty)

        btns = QHBoxLayout()
        done_t = QPushButton("✓ Toggle Done")
        done_t.setObjectName("SoftBtn")
        done_t.clicked.connect(self._toggle_task)
        del_t = QPushButton("Delete")
        del_t.setObjectName("DangerBtn")
        del_t.clicked.connect(self._delete_task)
        hint = QLabel("Double-click any task to mark done")
        hint.setObjectName("MutedLabel")
        btns.addWidget(done_t)
        btns.addWidget(del_t)
        btns.addStretch(1)
        btns.addWidget(hint)
        lay.addLayout(btns)

        self.stack.addWidget(page)

    def _build_notes_page(self) -> None:
        page, lay = make_card("Notes", "Quick thoughts and voice notes stored privately on your PC.")

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("Write a quick note and press Enter...")
        self.note_input.returnPressed.connect(self._add_note_inline)
        add_n = QPushButton("+ Save Note")
        add_n.setObjectName("PrimaryBtn")
        add_n.clicked.connect(self._add_note_inline)
        add_row.addWidget(self.note_input, stretch=1)
        add_row.addWidget(add_n)
        lay.addLayout(add_row)

        self.notes_list = QListWidget()
        self.notes_list.currentItemChanged.connect(self._on_note_selected)
        self.notes_list.itemDoubleClicked.connect(lambda _it: self._copy_note())
        lay.addWidget(self.notes_list, stretch=2)

        self.notes_empty = QLabel("No notes yet. Jot something down above or say 'Take a note...'.")
        self.notes_empty.setObjectName("EmptyState")
        self.notes_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.notes_empty.setVisible(False)
        lay.addWidget(self.notes_empty)

        self.note_preview = QTextEdit()
        self.note_preview.setReadOnly(True)
        self.note_preview.setPlaceholderText("Select a note to read its full text...")
        self.note_preview.setMaximumHeight(110)
        lay.addWidget(self.note_preview, stretch=1)

        btns = QHBoxLayout()
        self.copy_note_btn = QPushButton("Copy Note")
        self.copy_note_btn.setObjectName("SoftBtn")
        self.copy_note_btn.clicked.connect(self._copy_note)
        del_n = QPushButton("Delete")
        del_n.setObjectName("DangerBtn")
        del_n.clicked.connect(self._delete_note)
        btns.addWidget(self.copy_note_btn)
        btns.addWidget(del_n)
        btns.addStretch(1)
        lay.addLayout(btns)

        self.stack.addWidget(page)

    def _build_habits_page(self) -> None:
        container = QWidget()
        col = QVBoxLayout(container)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)

        h_card, hl = make_card("Daily Habits", "Build consistency with daily check-ins and streaks.")
        h_add = QHBoxLayout()
        h_add.setSpacing(8)
        self.habit_input = QLineEdit()
        self.habit_input.setPlaceholderText("New daily habit (e.g. Drink 2L water)...")
        self.habit_input.returnPressed.connect(self._add_habit_inline)
        add_h = QPushButton("+ Add Habit")
        add_h.setObjectName("PrimaryBtn")
        add_h.clicked.connect(self._add_habit_inline)
        h_add.addWidget(self.habit_input, stretch=1)
        h_add.addWidget(add_h)
        hl.addLayout(h_add)

        self.habits_list = QListWidget()
        self.habits_list.itemDoubleClicked.connect(lambda _it: self._checkin_habit())
        hl.addWidget(self.habits_list, stretch=1)

        h_btns = QHBoxLayout()
        chk_h = QPushButton("✓ Check In Today")
        chk_h.setObjectName("SoftBtn")
        chk_h.clicked.connect(self._checkin_habit)
        del_h = QPushButton("Delete Habit")
        del_h.setObjectName("DangerBtn")
        del_h.clicked.connect(self._delete_habit)
        h_btns.addWidget(chk_h)
        h_btns.addWidget(del_h)
        h_btns.addStretch(1)
        hl.addLayout(h_btns)
        col.addWidget(h_card, stretch=1)

        r_card, rl = make_card("Voice Routines", "Trigger multi-step actions with a single spoken phrase.")
        r_add = QHBoxLayout()
        r_add.setSpacing(8)
        self.routine_name_in = QLineEdit()
        self.routine_name_in.setPlaceholderText("Phrase (e.g. morning routine)")
        self.routine_steps_in = QLineEdit()
        self.routine_steps_in.setPlaceholderText("Commands (e.g. daily briefing then play rain sounds)")
        self.routine_steps_in.returnPressed.connect(self._add_routine_inline)
        add_r = QPushButton("+ Save Routine")
        add_r.setObjectName("SoftBtn")
        add_r.clicked.connect(self._add_routine_inline)
        r_add.addWidget(self.routine_name_in, stretch=2)
        r_add.addWidget(self.routine_steps_in, stretch=3)
        r_add.addWidget(add_r)
        rl.addLayout(r_add)

        self.routines_list = QListWidget()
        rl.addWidget(self.routines_list, stretch=1)
        col.addWidget(r_card, stretch=1)

        self.stack.addWidget(container)

    def _build_snippets_page(self) -> None:
        page, lay = make_card(
            "Snippets & Personal Dictionary",
            "Expand spoken triggers during dictation and teach HeyNova custom spellings.",
        )

        # Inline Snippet Composer
        sn_row = QHBoxLayout()
        sn_row.setSpacing(8)
        self.snip_trig_in = QLineEdit()
        self.snip_trig_in.setPlaceholderText("Snippet trigger (e.g. my email)")
        self.snip_exp_in = QLineEdit()
        self.snip_exp_in.setPlaceholderText("Expands to...")
        self.snip_exp_in.returnPressed.connect(self._add_snippet_inline)
        add_sn = QPushButton("+ Save Snippet")
        add_sn.setObjectName("PrimaryBtn")
        add_sn.clicked.connect(self._add_snippet_inline)
        sn_row.addWidget(self.snip_trig_in, stretch=2)
        sn_row.addWidget(self.snip_exp_in, stretch=3)
        sn_row.addWidget(add_sn)
        lay.addLayout(sn_row)

        # Inline Dictionary Composer
        dc_row = QHBoxLayout()
        dc_row.setSpacing(8)
        self.dict_wrong_in = QLineEdit()
        self.dict_wrong_in.setPlaceholderText("Misheard word (e.g. hay nova)")
        self.dict_right_in = QLineEdit()
        self.dict_right_in.setPlaceholderText("Replace with (e.g. HeyNova)")
        self.dict_right_in.returnPressed.connect(self._add_dict_inline)
        add_dc = QPushButton("+ Add Dict Fix")
        add_dc.setObjectName("SoftBtn")
        add_dc.clicked.connect(self._add_dict_inline)
        dc_row.addWidget(self.dict_wrong_in, stretch=2)
        dc_row.addWidget(self.dict_right_in, stretch=3)
        dc_row.addWidget(add_dc)
        lay.addLayout(dc_row)

        self.snippets_list = QListWidget()
        lay.addWidget(self.snippets_list, stretch=1)

        self.snippets_empty = QLabel("No snippets or dictionary rules yet. Add one above!")
        self.snippets_empty.setObjectName("EmptyState")
        self.snippets_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.snippets_empty.setVisible(False)
        lay.addWidget(self.snippets_empty)

        self.stack.addWidget(page)

    def _build_memory_page(self) -> None:
        container = QWidget()
        col = QVBoxLayout(container)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)

        m_card, ml = make_card("Saved Memories", "Facts HeyNova remembers locally across conversations.")
        m_add = QHBoxLayout()
        m_add.setSpacing(8)
        self.mem_input = QLineEdit()
        self.mem_input.setPlaceholderText("Fact to remember (e.g. My preferred IDE is VS Code)...")
        self.mem_input.returnPressed.connect(self._add_memory_inline)
        add_m = QPushButton("+ Remember")
        add_m.setObjectName("PrimaryBtn")
        add_m.clicked.connect(self._add_memory_inline)
        del_m = QPushButton("Forget Selected")
        del_m.setObjectName("DangerBtn")
        del_m.clicked.connect(self._delete_memory)
        m_add.addWidget(self.mem_input, stretch=1)
        m_add.addWidget(add_m)
        m_add.addWidget(del_m)
        ml.addLayout(m_add)

        self.mem_list = QListWidget()
        ml.addWidget(self.mem_list, stretch=1)
        col.addWidget(m_card, stretch=1)

        h_card, hl = make_card("Recent Conversation History")
        self.hist_list = QListWidget()
        self.hist_list.currentItemChanged.connect(self._on_history_selected)
        hl.addWidget(self.hist_list, stretch=2)

        self.hist_preview = QTextEdit()
        self.hist_preview.setReadOnly(True)
        self.hist_preview.setPlaceholderText("Select any conversation turn to read full prompt & reply...")
        self.hist_preview.setMaximumHeight(95)
        hl.addWidget(self.hist_preview, stretch=1)

        h_btns = QHBoxLayout()
        self.copy_hist_btn = QPushButton("Copy Reply")
        self.copy_hist_btn.setObjectName("SoftBtn")
        self.copy_hist_btn.clicked.connect(self._copy_history_reply)
        h_btns.addWidget(self.copy_hist_btn)
        h_btns.addStretch(1)
        hl.addLayout(h_btns)
        col.addWidget(h_card, stretch=2)

        self.stack.addWidget(container)

    def _build_clipboard_page(self) -> None:
        page, lay = make_card("Clipboard History", "Recent text copied on Windows. Double-click any item to copy it again.")

        self.clip_list = QListWidget()
        self.clip_list.currentItemChanged.connect(self._on_clip_selected)
        self.clip_list.itemDoubleClicked.connect(lambda _it: self._copy_selected_clip())
        lay.addWidget(self.clip_list, stretch=2)

        self.clip_empty = QLabel("Clipboard history is empty. Copy any text in Windows to capture it here.")
        self.clip_empty.setObjectName("EmptyState")
        self.clip_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clip_empty.setVisible(False)
        lay.addWidget(self.clip_empty)

        self.clip_preview = QTextEdit()
        self.clip_preview.setReadOnly(True)
        self.clip_preview.setPlaceholderText("Select an item to preview full clipboard contents...")
        self.clip_preview.setMaximumHeight(120)
        lay.addWidget(self.clip_preview, stretch=1)

        c_btns = QHBoxLayout()
        self.copy_clip_btn = QPushButton("Copy Selected")
        self.copy_clip_btn.setObjectName("PrimaryBtn")
        self.copy_clip_btn.clicked.connect(self._copy_selected_clip)
        pin_clip = QPushButton("★ Pin / Unpin")
        pin_clip.setObjectName("SoftBtn")
        pin_clip.clicked.connect(self._toggle_pin_clip)
        clr_clip = QPushButton("Clear Clipboard Log")
        clr_clip.setObjectName("DangerBtn")
        clr_clip.clicked.connect(self._clear_clipboard)
        c_btns.addWidget(self.copy_clip_btn)
        c_btns.addWidget(pin_clip)
        c_btns.addWidget(clr_clip)
        c_btns.addStretch(1)
        lay.addLayout(c_btns)

        self.stack.addWidget(page)

    def _build_automations_page(self) -> None:
        page, lay = make_card(
            "Event-Driven Automations",
            "Create 'If This, Then Nova' triggers for schedules, new files in Downloads, app launches, battery level, or URL changes.",
        )
        form = QHBoxLayout()
        form.setSpacing(6)
        self.auto_name_in = QLineEdit()
        self.auto_name_in.setPlaceholderText("Rule name (e.g. Morning Briefing)")
        self.auto_type_combo = QComboBox()
        for tid, tlbl in (
            ("schedule", "Schedule (HH:MM / every 30m)"),
            ("folder_watch", "Folder Watch (downloads|pdf)"),
            ("app_launch", "App Opened (e.g. zoom)"),
            ("battery_low", "Battery Low (e.g. 20%)"),
            ("url_watch", "Website Status (https://...)"),
        ):
            self.auto_type_combo.addItem(tlbl, tid)
        self.auto_val_in = QLineEdit()
        self.auto_val_in.setPlaceholderText("Trigger value")
        self.auto_cmd_in = QLineEdit()
        self.auto_cmd_in.setPlaceholderText("Nova command (e.g. daily briefing)")
        self.auto_cmd_in.returnPressed.connect(self._add_automation_inline)
        add_btn = QPushButton("+ Add Rule")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.clicked.connect(self._add_automation_inline)
        form.addWidget(self.auto_name_in, stretch=2)
        form.addWidget(self.auto_type_combo, stretch=2)
        form.addWidget(self.auto_val_in, stretch=2)
        form.addWidget(self.auto_cmd_in, stretch=3)
        form.addWidget(add_btn)
        lay.addLayout(form)

        self.auto_list = QListWidget()
        self.auto_list.itemDoubleClicked.connect(lambda _it: self._toggle_automation())
        lay.addWidget(self.auto_list, stretch=1)

        btns = QHBoxLayout()
        tog_b = QPushButton("Enable / Pause")
        tog_b.setObjectName("SoftBtn")
        tog_b.clicked.connect(self._toggle_automation)
        del_b = QPushButton("Delete Rule")
        del_b.setObjectName("DangerBtn")
        del_b.clicked.connect(self._delete_automation)
        btns.addWidget(tog_b)
        btns.addWidget(del_b)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.stack.addWidget(page)

    def _build_second_brain_page(self) -> None:
        page, lay = make_card(
            "Second Brain (Local Semantic RAG)",
            "Index local folders (PDFs, Word, Excel, PowerPoint, Code, Notes & Memories) for instant private search.",
        )
        idx_row = QHBoxLayout()
        idx_row.setSpacing(8)
        default_folders = ", ".join(getattr(self.cfg, "rag_folders", None) or ["documents", "desktop"])
        self.rag_folders_in = QLineEdit(default_folders)
        self.rag_folders_in.setPlaceholderText("Folders to index (e.g. documents, desktop, downloads)")
        self.rag_stats_lbl = QLabel("0 chunks")
        self.rag_stats_lbl.setObjectName("BadgeChip")
        idx_btn = QPushButton("Index Now")
        idx_btn.setObjectName("SoftBtn")
        idx_btn.clicked.connect(self._index_second_brain)
        idx_row.addWidget(self.rag_folders_in, stretch=1)
        idx_row.addWidget(self.rag_stats_lbl)
        idx_row.addWidget(idx_btn)
        lay.addLayout(idx_row)

        q_row = QHBoxLayout()
        q_row.setSpacing(8)
        self.rag_query_in = QLineEdit()
        self.rag_query_in.setPlaceholderText("Ask your files, PDFs, notes & memories (e.g. 'invoice total' or 'regex snippet')...")
        self.rag_query_in.returnPressed.connect(self._search_second_brain)
        q_btn = QPushButton("Search Brain")
        q_btn.setObjectName("PrimaryBtn")
        q_btn.clicked.connect(self._search_second_brain)
        q_row.addWidget(self.rag_query_in, stretch=1)
        q_row.addWidget(q_btn)
        lay.addLayout(q_row)

        self.rag_results = QTextEdit()
        self.rag_results.setReadOnly(True)
        self.rag_results.setPlaceholderText("Index folders above and ask a question to get cited local results...")
        lay.addWidget(self.rag_results, stretch=1)
        self.stack.addWidget(page)

    def _build_projects_gems_page(self) -> None:
        page, lay = make_card(
            "Projects, Scoped Memory & Persona Gems",
            "Create isolated workspaces with folder links & custom instructions, plus switch AI Gems (Personas) and Workspace Mode.",
        )
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        top_row.addWidget(QLabel("<b>Active Gem:</b>"))
        self.gem_combo = QComboBox()
        self.gem_combo.currentIndexChanged.connect(self._on_gem_changed)
        top_row.addWidget(self.gem_combo, stretch=1)

        top_row.addWidget(QLabel("<b>Work Mode:</b>"))
        self.hub_mode_combo = QComboBox()
        for lbl, mid in (("Assistant", "assistant"), ("Work", "work"), ("Code", "code"), ("Autopilot", "autopilot")):
            self.hub_mode_combo.addItem(lbl, mid)
        if self.cfg is not None:
            idx_m = self.hub_mode_combo.findData(getattr(self.cfg, "active_work_mode", "assistant"))
            if idx_m >= 0:
                self.hub_mode_combo.setCurrentIndex(idx_m)
        self.hub_mode_combo.currentIndexChanged.connect(self._on_work_mode_changed)
        top_row.addWidget(self.hub_mode_combo)
        lay.addLayout(top_row)

        add_p = QHBoxLayout()
        add_p.setSpacing(6)
        self.proj_name_in = QLineEdit()
        self.proj_name_in.setPlaceholderText("Project name (e.g. HeyNova Launch)...")
        self.proj_instr_in = QLineEdit()
        self.proj_instr_in.setPlaceholderText("Project system instructions / repo folder...")
        new_p_btn = QPushButton("+ Create Project")
        new_p_btn.setObjectName("PrimaryBtn")
        new_p_btn.clicked.connect(self._add_project_inline)
        add_p.addWidget(self.proj_name_in, stretch=2)
        add_p.addWidget(self.proj_instr_in, stretch=3)
        add_p.addWidget(new_p_btn)
        lay.addLayout(add_p)

        split = QHBoxLayout()
        split.setSpacing(10)
        self.projects_list = QListWidget()
        self.projects_list.currentItemChanged.connect(self._on_project_selected)
        split.addWidget(self.projects_list, stretch=1)

        pm_col = QVBoxLayout()
        pm_col.addWidget(QLabel("<b>Scoped Project Memory</b>"))
        pm_row = QHBoxLayout()
        self.proj_mem_in = QLineEdit()
        self.proj_mem_in.setPlaceholderText("Save a memory scoped only to selected project...")
        self.proj_mem_in.returnPressed.connect(self._add_project_mem_inline)
        pm_add = QPushButton("+ Save")
        pm_add.setObjectName("SoftBtn")
        pm_add.clicked.connect(self._add_project_mem_inline)
        pm_row.addWidget(self.proj_mem_in, stretch=1)
        pm_row.addWidget(pm_add)
        pm_col.addLayout(pm_row)

        self.proj_mem_list = QListWidget()
        pm_col.addWidget(self.proj_mem_list, stretch=1)
        split.addLayout(pm_col, stretch=1)
        lay.addLayout(split, stretch=1)

        btns = QHBoxLayout()
        act_p = QPushButton("✓ Set Active Project")
        act_p.setObjectName("SoftBtn")
        act_p.clicked.connect(self._activate_selected_project)
        clr_p = QPushButton("Clear Active Project")
        clr_p.setObjectName("SoftBtn")
        clr_p.clicked.connect(self._clear_active_project)
        del_p = QPushButton("Delete Project")
        del_p.setObjectName("DangerBtn")
        del_p.clicked.connect(self._delete_selected_project)
        btns.addWidget(act_p)
        btns.addWidget(clr_p)
        btns.addWidget(del_p)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.stack.addWidget(page)

    def _build_research_audit_page(self) -> None:
        page, lay = make_card(
            "Deep Research, Canvas & Enterprise Audit Log",
            "Run autonomous multi-step cited Deep Research with mid-run steering, open Canvas & Artifacts Studio, or inspect recent AI action audit logs.",
        )
        dr_row = QHBoxLayout()
        dr_row.setSpacing(6)
        self.dr_query_in = QLineEdit()
        self.dr_query_in.setPlaceholderText("Topic for Deep Research (e.g. 'Edge AI hardware benchmarks 2026')...")
        self.dr_steer_in = QLineEdit()
        self.dr_steer_in.setPlaceholderText("Optional live steering focus...")
        steer_btn = QPushButton("Steer")
        steer_btn.setObjectName("SoftBtn")
        steer_btn.clicked.connect(self._steer_research)
        run_dr_btn = QPushButton("🔭 Run Deep Research")
        run_dr_btn.setObjectName("PrimaryBtn")
        run_dr_btn.clicked.connect(self._start_deep_research)
        canvas_btn = QPushButton("🎨 Canvas Studio")
        canvas_btn.setObjectName("SoftBtn")
        canvas_btn.clicked.connect(self._open_canvas_studio)
        dr_row.addWidget(self.dr_query_in, stretch=3)
        dr_row.addWidget(self.dr_steer_in, stretch=2)
        dr_row.addWidget(steer_btn)
        dr_row.addWidget(run_dr_btn)
        dr_row.addWidget(canvas_btn)
        lay.addLayout(dr_row)

        self.dr_status_lbl = QLabel("Idle")
        self.dr_status_lbl.setObjectName("MutedLabel")
        lay.addWidget(self.dr_status_lbl)

        self.dr_report_box = QTextEdit()
        self.dr_report_box.setReadOnly(True)
        self.dr_report_box.setPlaceholderText("Deep Research reports and source citations appear here...")
        lay.addWidget(self.dr_report_box, stretch=3)

        lay.addWidget(QLabel("<b>Action & Safety Audit Log</b>"))
        self.audit_list = QListWidget()
        lay.addWidget(self.audit_list, stretch=2)
        self._research_ctrl: ResearchSessionControl | None = None
        self.stack.addWidget(page)

    # ── Navigation & Filtering ─────────────────────────────────────────────────

    def _switch_page(self, idx: int) -> None:
        idx = max(0, min(self.stack.count() - 1, idx))
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self._nav_btns):
            btn.setProperty("active", "true" if i == idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _focus_search(self) -> None:
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def _delete_current_on_page(self) -> None:
        idx = self.stack.currentIndex()
        if idx == 0 and self.tasks_list.hasFocus():
            self._delete_task()
        elif idx == 1 and self.notes_list.hasFocus():
            self._delete_note()
        elif idx == 2 and self.habits_list.hasFocus():
            self._delete_habit()
        elif idx == 4 and self.mem_list.hasFocus():
            self._delete_memory()

    def refresh(self) -> None:
        t = get_theme_tokens()
        tasks = self.store.list_tasks(include_done=True)
        open_tasks = sum(1 for tk in tasks if not tk.done)
        self.tasks_list.clear()
        for tk in tasks:
            mark = "✓" if tk.done else "○"
            item = QListWidgetItem(f"{mark}  {tk.title}")
            item.setData(Qt.ItemDataRole.UserRole, tk.id)
            if tk.done:
                item.setForeground(Qt.GlobalColor.gray)
            self.tasks_list.addItem(item)

        notes = self.store.list_notes()
        self.notes_list.clear()
        for n in notes:
            preview = n.content.replace("\n", " ")[:110]
            item = QListWidgetItem(f"✎  {preview}")
            item.setData(Qt.ItemDataRole.UserRole, (n.id, n.content))
            self.notes_list.addItem(item)
        if notes:
            self.notes_list.setCurrentRow(0)
        else:
            self.note_preview.clear()

        habits = self.store.list_habits()
        self.habits_list.clear()
        for h in habits:
            item = QListWidgetItem(f"🔥  {h['name']}   •   Streak: {h['streak']} day(s)")
            item.setData(Qt.ItemDataRole.UserRole, h["name"])
            self.habits_list.addItem(item)

        self.routines_list.clear()
        for r in self.store.list_routines():
            self.routines_list.addItem(f"▶  '{r['name']}'  →  {r['steps_text']}")

        self.snippets_list.clear()
        for trig, exp in self.store.get_snippets().items():
            self.snippets_list.addItem(f"[Snippet]  '{trig}'  →  {exp}")
        for w, c in self.store.get_dictionary().items():
            self.snippets_list.addItem(f"[Dict]  '{w}'  →  {c}")

        mems = self.store.list_memories()
        self.mem_list.clear()
        for m in mems:
            item = QListWidgetItem(f"◈  {m.fact}")
            item.setData(Qt.ItemDataRole.UserRole, m.id)
            self.mem_list.addItem(item)

        self.hist_list.clear()
        hist_rows = self.store.recent_history(40)
        for h in hist_rows:
            u_short = str(h["user_text"]).replace("\n", " ")[:55]
            r_short = str(h["reply_text"]).replace("\n", " ")[:75]
            item = QListWidgetItem(f"[{h['mode']}]  You: {u_short}  →  Nova: {r_short}")
            item.setData(Qt.ItemDataRole.UserRole, h)
            self.hist_list.addItem(item)
        if hist_rows:
            self.hist_list.setCurrentRow(0)
        else:
            self.hist_preview.clear()

        self.clip_list.clear()
        clips = self.store.list_clipboard_history(25)
        for c in clips:
            star = "★ " if c.get("pinned") else ""
            preview = str(c["text"]).replace("\n", " ")[:115]
            item = QListWidgetItem(f"{star}⧉  {preview}")
            item.setData(Qt.ItemDataRole.UserRole, (c["id"], c["text"]))
            self.clip_list.addItem(item)
        if clips:
            self.clip_list.setCurrentRow(0)
        else:
            self.clip_preview.clear()

        self.auto_list.clear()
        autos = self.store.list_automations()
        for a in autos:
            st = "● ON" if a["enabled"] else "○ PAUSED"
            item = QListWidgetItem(
                f"[{st}]  {a['name']}  •  {a['trigger_type']} ({a['trigger_value']})  →  {a['action_command']}"
            )
            item.setData(Qt.ItemDataRole.UserRole, a["id"])
            self.auto_list.addItem(item)

        rag_st = get_semantic_brain().stats()
        self.rag_stats_lbl.setText(f"{rag_st['chunks']} chunks • {rag_st['sources']} sources")

        # Gems, Projects & Audit Log
        self.gem_combo.blockSignals(True)
        self.gem_combo.clear()
        gems = self.store.list_gems()
        for g in gems:
            self.gem_combo.addItem(f"{g['icon']} {g['name']}", g["id"])
        if self.cfg is not None:
            g_idx = self.gem_combo.findData(getattr(self.cfg, "active_gem_id", "general"))
            if g_idx >= 0:
                self.gem_combo.setCurrentIndex(g_idx)
        self.gem_combo.blockSignals(False)

        self.projects_list.clear()
        projects = self.store.list_projects()
        active_pid = getattr(self.cfg, "active_project_id", None) if self.cfg is not None else None
        for p in projects:
            mark = "● ACTIVE  " if active_pid == p["id"] else ""
            it = QListWidgetItem(f"{mark}❖ {p['name']} — {str(p.get('instructions') or '')[:48]}")
            it.setData(Qt.ItemDataRole.UserRole, p["id"])
            self.projects_list.addItem(it)
        if projects:
            self.projects_list.setCurrentRow(0)
        else:
            self.proj_mem_list.clear()

        self.audit_list.clear()
        audits = self.store.list_audit_logs(40)
        for au in audits:
            rev = " ↺" if au.get("reversible") else ""
            self.audit_list.addItem(f"[{au['category']}] {au['action']}{rev} — {au['detail']}")

        # Update sidebar counts
        counts = [
            f"{open_tasks}" if open_tasks else "",
            f"{len(notes)}" if notes else "",
            f"{len(habits)}" if habits else "",
            f"{self.snippets_list.count()}" if self.snippets_list.count() else "",
            f"{len(mems)}" if mems else "",
            f"{len(clips)}" if clips else "",
            f"{len(autos)}" if autos else "",
            f"{rag_st['sources']}" if rag_st["sources"] else "",
            f"{len(projects)}" if projects else "",
            f"{len(audits)}" if audits else "",
        ]
        for btn, (label, icon_ch), cnt in zip(self._nav_btns, self._NAV_ITEMS, counts):
            btn.setText(f"{icon_ch}  {label} ({cnt})" if cnt else f"{icon_ch}  {label}")

        gem_name = getattr(self.cfg, "active_gem_id", "general") or "general"
        work_m = getattr(self.cfg, "active_work_mode", "assistant") or "assistant"
        self.stats_bar.setText(
            f"{open_tasks} open task(s)  •  {len(notes)} note(s)  •  "
            f"{len(habits)} habit(s)  •  {len(mems)} memories  •  Gem: {gem_name.title()} ({work_m.title()})  •  {t['mode'].title()}"
        )
        self._apply_filter(self.search_edit.text())

    def _apply_filter(self, raw_query: str) -> None:
        q = raw_query.strip().lower()
        pairs = (
            (self.tasks_list, self.tasks_empty),
            (self.notes_list, self.notes_empty),
            (self.habits_list, None),
            (self.routines_list, None),
            (self.snippets_list, self.snippets_empty),
            (self.mem_list, None),
            (self.hist_list, None),
            (self.clip_list, self.clip_empty),
        )
        for lw, empty_lbl in pairs:
            visible_count = 0
            for idx in range(lw.count()):
                it = lw.item(idx)
                hide = bool(q) and (q not in it.text().lower())
                it.setHidden(hide)
                if not hide:
                    visible_count += 1
            if empty_lbl is not None:
                empty_lbl.setVisible(visible_count == 0)
                lw.setVisible(visible_count > 0)

    # ── Selection Previews & CRUD ──────────────────────────────────────────────

    def _on_note_selected(self, item: QListWidgetItem | None, _prev=None) -> None:
        if item is None:
            self.note_preview.clear()
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, tuple) and len(data) == 2:
            self.note_preview.setPlainText(str(data[1]))

    def _on_history_selected(self, item: QListWidgetItem | None, _prev=None) -> None:
        if item is None:
            self.hist_preview.clear()
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict):
            self.hist_preview.setPlainText(
                f"You: {data.get('user_text', '')}\n\nNova: {data.get('reply_text', '')}"
            )

    def _on_clip_selected(self, item: QListWidgetItem | None, _prev=None) -> None:
        if item is None:
            self.clip_preview.clear()
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        txt = data[1] if isinstance(data, tuple) and len(data) == 2 else data
        self.clip_preview.setPlainText(str(txt or ""))

    def _copy_history_reply(self) -> None:
        item = self.hist_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, dict):
                QApplication.clipboard().setText(str(data.get("reply_text") or ""))
                flash_button(self.copy_hist_btn, "Copied ✓", "Copy Reply")
                self.toast.show_message("✓ Copied Nova reply")

    def _copy_selected_clip(self) -> None:
        item = self.clip_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            txt = data[1] if isinstance(data, tuple) and len(data) == 2 else data
            QApplication.clipboard().setText(str(txt or ""))
            flash_button(self.copy_clip_btn, "Copied ✓", "Copy Selected")
            self.toast.show_message("✓ Copied clipboard item")

    def _toggle_pin_clip(self) -> None:
        item = self.clip_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and data[0]:
                pinned = self.store.toggle_clipboard_pin(int(data[0]))
                self.refresh()
                self.toast.show_message("★ Pinned" if pinned else "Unpinned", kind="info")

    def _add_automation_inline(self) -> None:
        name = self.auto_name_in.text().strip() or "Automation"
        t_type = str(self.auto_type_combo.currentData() or "schedule")
        t_val = self.auto_val_in.text().strip()
        cmd = self.auto_cmd_in.text().strip()
        if not t_val or not cmd:
            self.toast.show_message("Enter both a trigger value and action command", kind="warn")
            return
        self.store.add_automation(name, t_type, t_val, cmd)
        self.auto_name_in.clear()
        self.auto_val_in.clear()
        self.auto_cmd_in.clear()
        self.refresh()
        self.toast.show_message("⚡ Automation rule created")

    def _toggle_automation(self) -> None:
        item = self.auto_list.currentItem()
        if item is not None:
            aid = item.data(Qt.ItemDataRole.UserRole)
            if aid:
                on = self.store.toggle_automation(int(aid))
                self.refresh()
                self.toast.show_message("Automation enabled" if on else "Automation paused", kind="info")

    def _delete_automation(self) -> None:
        item = self.auto_list.currentItem()
        if item is not None:
            aid = item.data(Qt.ItemDataRole.UserRole)
            if aid:
                self.store.delete_automation(int(aid))
                self.refresh()
                self.toast.show_message("Automation removed", kind="info")

    def _index_second_brain(self) -> None:
        raw = self.rag_folders_in.text().strip()
        folders = [f.strip() for f in raw.split(",") if f.strip()] or ["documents", "desktop"]
        if self.cfg is not None:
            self.cfg.rag_folders = folders
            self.cfg.save()
        brain = get_semantic_brain()
        res = brain.index_folders(folders)
        brain.sync_store(self.store)
        self.refresh()
        self.toast.show_message(f"✦ Indexed {res.get('indexed_files', 0)} new file(s)")

    def _search_second_brain(self) -> None:
        q = self.rag_query_in.text().strip()
        if not q:
            return
        brain = get_semantic_brain()
        brain.sync_store(self.store)
        hits = brain.search(q, top_k=6)
        if not hits:
            self.rag_results.setPlainText("No matching documents, notes, or memories found.")
            return
        lines = []
        if self.llm is not None:
            ans = brain.ask(self.llm, q, store=None, top_k=5)
            if ans.get("answer"):
                lines.append(f"AI Synthesis:\n{ans['answer']}\n\n--- Cited Sources ---")
        for i, h in enumerate(hits, start=1):
            lines.append(f"[{i}] ({h['kind']} • {h['title']} | score {h['score']})\nSource: {h['source']}\n{h['excerpt']}\n")
        self.rag_results.setPlainText("\n".join(lines))

    def _clear_clipboard(self) -> None:
        ans = QMessageBox.question(self, "Clear Clipboard Log", "Delete all saved clipboard history entries?")
        if ans == QMessageBox.StandardButton.Yes:
            self.store.clear_clipboard()
            self.refresh()
            self.toast.show_message("Clipboard log cleared", kind="info")

    def _add_task_inline(self) -> None:
        text = self.task_input.text().strip()
        if not text:
            return
        self.store.add_task(text)
        self.task_input.clear()
        self.refresh()
        self.toast.show_message("✓ Task added")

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
                self.toast.show_message("Task deleted", kind="info")

    def _add_note_inline(self) -> None:
        text = self.note_input.text().strip()
        if not text:
            return
        self.store.add_note(text)
        self.note_input.clear()
        self.refresh()
        self.toast.show_message("✓ Note saved")

    def _copy_note(self) -> None:
        item = self.notes_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and len(data) == 2:
                QApplication.clipboard().setText(str(data[1]))
                flash_button(self.copy_note_btn, "Copied ✓", "Copy Note")
                self.toast.show_message("✓ Note copied")

    def _delete_note(self) -> None:
        item = self.notes_list.currentItem()
        if item is not None:
            data = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(data, tuple) and data[0]:
                self.store.delete_note(int(data[0]))
                self.refresh()
                self.toast.show_message("Note deleted", kind="info")

    def _add_habit_inline(self) -> None:
        text = self.habit_input.text().strip()
        if not text:
            return
        self.store.add_habit(text)
        self.habit_input.clear()
        self.refresh()
        self.toast.show_message("✓ Habit added")

    def _checkin_habit(self) -> None:
        item = self.habits_list.currentItem()
        if item is not None:
            name = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if name:
                self.store.check_in_habit(name, dt.date.today().isoformat())
                self.refresh()
                self.toast.show_message(f"🔥 Checked in '{name}'!")

    def _delete_habit(self) -> None:
        item = self.habits_list.currentItem()
        if item is not None:
            name = str(item.data(Qt.ItemDataRole.UserRole) or "")
            if name:
                self.store.delete_habit(name)
                self.refresh()
                self.toast.show_message("Habit removed", kind="info")

    def _add_routine_inline(self) -> None:
        name = self.routine_name_in.text().strip()
        steps = self.routine_steps_in.text().strip()
        if not name or not steps:
            self.toast.show_message("Enter both a phrase and commands", kind="warn")
            return
        self.store.save_routine(name, steps)
        self.routine_name_in.clear()
        self.routine_steps_in.clear()
        self.refresh()
        self.toast.show_message("✓ Routine saved")

    def _add_snippet_inline(self) -> None:
        trig = self.snip_trig_in.text().strip()
        exp = self.snip_exp_in.text().strip()
        if not trig or not exp:
            self.toast.show_message("Enter both a trigger and expansion", kind="warn")
            return
        self.store.save_snippet(trig, exp)
        self.snip_trig_in.clear()
        self.snip_exp_in.clear()
        self.refresh()
        self.toast.show_message("✓ Snippet saved")

    def _add_dict_inline(self) -> None:
        wrong = self.dict_wrong_in.text().strip()
        right = self.dict_right_in.text().strip()
        if not wrong or not right:
            self.toast.show_message("Enter both misheard & replacement text", kind="warn")
            return
        self.store.add_dictionary_word(wrong, right)
        self.dict_wrong_in.clear()
        self.dict_right_in.clear()
        self.refresh()
        self.toast.show_message("✓ Dictionary rule saved")

    def _add_memory_inline(self) -> None:
        fact = self.mem_input.text().strip()
        if not fact:
            return
        self.store.add_memory(fact)
        self.mem_input.clear()
        self.refresh()
        self.toast.show_message("✓ Memory saved")

    def _delete_memory(self) -> None:
        item = self.mem_list.currentItem()
        if item is not None:
            mid = item.data(Qt.ItemDataRole.UserRole)
            if mid:
                self.store.delete_memory_by_id(int(mid))
                self.refresh()
                self.toast.show_message("Memory forgotten", kind="info")

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)

    def _on_gem_changed(self) -> None:
        if self.cfg is None:
            return
        gid = str(self.gem_combo.currentData() or "general")
        self.cfg.active_gem_id = gid
        self.cfg.save()
        self.toast.show_message(f"Active Gem switched: {self.gem_combo.currentText()}", kind="info")

    def _on_work_mode_changed(self) -> None:
        if self.cfg is None:
            return
        wm = str(self.hub_mode_combo.currentData() or "assistant")
        self.cfg.active_work_mode = wm
        self.cfg.save()
        self.toast.show_message(f"Workspace mode: {wm.title()}", kind="info")

    def _add_project_inline(self) -> None:
        name = self.proj_name_in.text().strip()
        instr = self.proj_instr_in.text().strip()
        if not name:
            return
        pid = self.store.upsert_project(name, instructions=instr)
        if self.cfg is not None:
            self.cfg.active_project_id = pid
            self.cfg.save()
        self.proj_name_in.clear()
        self.proj_instr_in.clear()
        self.refresh()
        self.toast.show_message(f"✓ Project '{name}' created & activated")

    def _on_project_selected(self, item: QListWidgetItem | None, _prev=None) -> None:
        self.proj_mem_list.clear()
        if item is None:
            return
        pid = item.data(Qt.ItemDataRole.UserRole)
        if pid is None:
            return
        for m in self.store.list_project_memories(int(pid)):
            self.proj_mem_list.addItem(f"◈ {m['fact']}")

    def _add_project_mem_inline(self) -> None:
        fact = self.proj_mem_in.text().strip()
        item = self.projects_list.currentItem()
        if not fact or item is None:
            return
        pid = item.data(Qt.ItemDataRole.UserRole)
        if pid is not None:
            self.store.add_project_memory(int(pid), fact)
            self.proj_mem_in.clear()
            self._on_project_selected(item)
            self.toast.show_message("✓ Saved scoped project memory")

    def _activate_selected_project(self) -> None:
        item = self.projects_list.currentItem()
        if item is not None and self.cfg is not None:
            self.cfg.active_project_id = int(item.data(Qt.ItemDataRole.UserRole))
            self.cfg.save()
            self.refresh()
            self.toast.show_message("✓ Project activated")

    def _clear_active_project(self) -> None:
        if self.cfg is not None:
            self.cfg.active_project_id = None
            self.cfg.save()
            self.refresh()
            self.toast.show_message("Cleared active project", kind="info")

    def _delete_selected_project(self) -> None:
        item = self.projects_list.currentItem()
        if item is not None:
            pid = int(item.data(Qt.ItemDataRole.UserRole))
            self.store.delete_project(pid)
            if self.cfg is not None and self.cfg.active_project_id == pid:
                self.cfg.active_project_id = None
                self.cfg.save()
            self.refresh()
            self.toast.show_message("Project deleted", kind="info")

    def _steer_research(self) -> None:
        note = self.dr_steer_in.text().strip()
        if note and self._research_ctrl is not None:
            self._research_ctrl.steer(note)
            self.dr_steer_in.clear()
            self.toast.show_message("Steering queued for live research!", kind="info")

    def _start_deep_research(self) -> None:
        import threading
        from PySide6.QtCore import QTimer

        topic = self.dr_query_in.text().strip()
        if not topic:
            self.toast.show_message("Enter a research topic first.", kind="warn")
            return
        self._research_ctrl = ResearchSessionControl()
        ctrl = self._research_ctrl
        self.dr_status_lbl.setText(f"Researching '{topic}'...")
        result_box: dict[str, object] = {}

        def _worker() -> None:
            res = run_deep_research(self.llm, topic, depth="deep", store=self.store, control=ctrl)
            result_box.update(res)

        t = threading.Thread(target=_worker, daemon=True)
        t.start()

        def _poll() -> None:
            if t.is_alive():
                QTimer.singleShot(250, self, _poll)
                return
            if result_box.get("ok"):
                self.dr_status_lbl.setText(f"Completed — saved to {result_box.get('file_path')}")
                self.dr_report_box.setMarkdown(str(result_box.get("report_md", "")))
                self.refresh()
                self.toast.show_message("✓ Deep Research complete")
            else:
                self.dr_status_lbl.setText(str(result_box.get("error") or "Research failed"))
                self.toast.show_message("Research error", kind="warn")

        QTimer.singleShot(250, self, _poll)

    def _open_canvas_studio(self) -> None:
        pid = getattr(self.cfg, "active_project_id", None) if self.cfg is not None else None
        dlg = CanvasStudioDialog(
            self.store,
            llm=self.llm,
            initial_title=self.dr_query_in.text().strip() or "New Canvas",
            initial_content=self.dr_report_box.toPlainText() or "",
            project_id=pid,
            parent=self,
        )
        dlg.exec()
        self.refresh()

    def _export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export HeyNova Data", str(Path.home() / "Desktop" / "heynova_export.json"), "JSON (*.json)"
        )
        if path:
            try:
                Path(path).write_text(json.dumps(self.store.export_all_json(), indent=2), encoding="utf-8")
                self.toast.show_message("✓ Backup exported")
            except OSError as exc:
                QMessageBox.warning(self, "Export Failed", f"Could not write backup file:\n{exc}")
