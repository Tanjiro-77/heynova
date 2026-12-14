"""Stonic-matched 3-column Sci-Fi Desktop Cockpit main window for HeyNova."""

from __future__ import annotations

import datetime as dt
import html
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from heynova.cockpit_theme import (
    COCKPIT_THEMES,
    AgentTownWidget,
    ChamferButton,
    ChamferFrame,
    CircuitTraceWidget,
    CockpitPalette,
    GlobeCanvasWidget,
    ParticleOrbWidget,
    build_cockpit_qss,
    get_cockpit_palette,
)
from heynova.config import APP_VERSION, HeyNovaConfig
from heynova.storage import LocalStore


class _StreamMessageCard(ChamferFrame):
    """Dark structured stream card for chat, tool INPUT/OUTPUT, and voice logs."""

    def __init__(
        self,
        role: str,
        body: str,
        *,
        palette: CockpitPalette,
        code_block: str = "",
        elapsed: str = "",
    ) -> None:
        super().__init__(palette, cut=10.0, show_grid=False, well=True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 10)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(
            f"color: {palette.secondary if role == 'HEYNOVA' else (palette.warn if role == 'ACTION' else palette.accent)}; font-size: 9px;"
        )
        hdr.addWidget(dot)

        role_lbl = QLabel(role)
        role_lbl.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        role_lbl.setStyleSheet(f"color: {palette.text_dim}; letter-spacing: 1px;")
        hdr.addWidget(role_lbl)
        hdr.addStretch(1)

        ts_txt = elapsed or dt.datetime.now().strftime("%H:%M")
        ts_lbl = QLabel(ts_txt)
        ts_lbl.setFont(QFont("Consolas", 8.5))
        ts_lbl.setStyleSheet(f"color: {palette.text_muted};")
        hdr.addWidget(ts_lbl)
        lay.addLayout(hdr)

        if body:
            txt_lbl = QLabel(body)
            txt_lbl.setWordWrap(True)
            txt_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            txt_lbl.setFont(QFont("Segoe UI", 10))
            txt_lbl.setStyleSheet(f"color: {palette.text};")
            lay.addWidget(txt_lbl)

        if code_block:
            parts = code_block.split("\n---\n", 1) if "\n---\n" in code_block else [code_block]
            r, g, b = palette.accent_rgb
            for b_idx, chunk in enumerate(parts):
                sec_hdr = QLabel("OUTPUT" if (len(parts) > 1 and b_idx == 1) else "INPUT")
                sec_hdr.setFont(QFont("Cascadia Mono", 7.5, QFont.Weight.Bold))
                sec_hdr.setStyleSheet(f"color: {palette.text_muted}; letter-spacing: 1px;")
                lay.addWidget(sec_hdr)
                code_box = QLabel(chunk.strip())
                code_box.setWordWrap(True)
                code_box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                code_box.setFont(QFont("Cascadia Mono", 8.5))
                code_box.setStyleSheet(
                    f"background-color: #020508; color: {palette.text_dim}; "
                    f"border: 1px solid rgba({r}, {g}, {b}, 26); border-radius: 4px; padding: 7px;"
                )
                lay.addWidget(code_box)


class HeyNovaCockpitWindow(QMainWindow):
    """3-column Stonic-matched sci-fi desktop cockpit wired to HeyNova's runtime."""

    command_submitted = Signal(str)
    voice_requested = Signal()
    dictate_requested = Signal()
    write_requested = Signal()
    magic_paste_requested = Signal()
    meeting_requested = Signal()
    pocket_requested = Signal()
    open_memory_requested = Signal()
    open_skills_requested = Signal()
    open_soul_requested = Signal()
    open_settings_requested = Signal()
    open_xray_requested = Signal()
    open_teach_requested = Signal()
    open_canvas_requested = Signal()
    open_dashboard_requested = Signal()
    open_tour_requested = Signal()
    open_feedback_requested = Signal()
    new_chat_requested = Signal()
    overlay_demo_requested = Signal()
    theme_changed = Signal(str)
    thinking_toggled = Signal(bool)

    def __init__(self, cfg: HeyNovaConfig, store: LocalStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.store = store
        self._drag_offset = None
        self._theme_id = (cfg.cockpit_theme or "cyan").lower()
        if self._theme_id not in COCKPIT_THEMES:
            self._theme_id = "cyan"
        self._palette = get_cockpit_palette(self._theme_id)
        self._thinking = (cfg.reasoning_effort or "standard") != "standard"
        self._active_voice = False
        self._stream_card_lbl: QLabel | None = None
        self._stream_buf = ""

        self.setWindowTitle(f"HeyNova v{APP_VERSION}")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            w = min(1480, max(1120, int(avail.width() * 0.90)))
            h = min(880, max(680, int(avail.height() * 0.88)))
            self.resize(w, h)
            self.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)
        else:
            self.resize(1340, 820)

        root = QWidget()
        root.setObjectName("CockpitRoot")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(10, 6, 10, 10)
        outer.setSpacing(8)

        outer.addWidget(self._build_titlebar())

        cols = QHBoxLayout()
        cols.setSpacing(10)
        cols.addWidget(self._build_left_column())
        cols.addWidget(self._build_center_column(), stretch=1)
        cols.addWidget(self._build_right_column())
        outer.addLayout(cols, stretch=1)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._refresh_live_data)
        self._refresh_timer.start(4000)

        self._apply_palette()
        self._refresh_live_data()
        self._append_card(
            "HEYNOVA",
            "Desktop Cockpit online. Press START AI, say \"Hey Nova\", or type an instruction below.",
        )

    # ── Top Titlebar ─────────────────────────────────────────────────────────

    def _build_titlebar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(38)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(8)

        self._tb_dot = QLabel("◈")
        self._tb_dot.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        from heynova.config import ASSETS_DIR, BASE_DIR
        from heynova.tray import _load_tray_icon
        from PySide6.QtGui import QPixmap

        self.setWindowIcon(_load_tray_icon(ASSETS_DIR))
        logo_p = BASE_DIR / "main_logo.png"
        if not logo_p.exists():
            logo_p = ASSETS_DIR / "main_logo.png"
        if logo_p.exists():
            pm = QPixmap(str(logo_p)).scaled(22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            if not pm.isNull():
                self._tb_dot.setPixmap(pm)
                self._tb_dot.setFixedSize(22, 22)
        lay.addWidget(self._tb_dot)

        name = (getattr(self.cfg, "assistant_name", "") or "Nova").strip() or "Nova"
        title_txt = "HeyNova" if name.upper() == "NOVA" else f"HeyNova · {name}"
        self._title_lbl = QLabel(title_txt)
        self._title_lbl.setFont(QFont("Segoe UI", 11.5, QFont.Weight.Bold))
        lay.addWidget(self._title_lbl)
        lay.addSpacing(4)

        tour_btn = QPushButton("▶  First Contact")
        tour_btn.setObjectName("HudActionBtn")
        tour_btn.clicked.connect(self.open_tour_requested.emit)
        lay.addWidget(tour_btn)

        fb_btn = QPushButton("Feedback")
        fb_btn.setObjectName("HudActionBtn")
        fb_btn.clicked.connect(self.open_feedback_requested.emit)
        lay.addWidget(fb_btn)

        lay.addStretch(1)

        self._theme_btns: dict[str, QPushButton] = {}
        for tid in ("cyan", "emerald", "crimson"):
            b = QPushButton(COCKPIT_THEMES[tid].label)
            b.setObjectName("HudActionBtn")
            b.clicked.connect(lambda _c=False, t=tid: self.set_cockpit_theme(t))
            self._theme_btns[tid] = b
            lay.addWidget(b)

        lay.addSpacing(8)
        self._ver_lbl = QLabel(f"● v{APP_VERSION}")
        self._ver_lbl.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
        lay.addWidget(self._ver_lbl)
        lay.addSpacing(6)

        for sym, tip, slot in (
            ("—", "Minimize", self.showMinimized),
            ("□", "Maximize / Restore", self._toggle_maximize),
            ("✕", "Hide to Tray", self.hide),
        ):
            wb = QPushButton(sym)
            wb.setObjectName("HudActionBtn")
            wb.setFixedSize(28, 24)
            wb.setToolTip(tip)
            wb.clicked.connect(slot)
            lay.addWidget(wb)

        return bar

    # ── Left Column: MEDIA LINK, SAT-LINK FEED, TODAY HEADLINES ──────────────

    def _build_left_column(self) -> QWidget:
        col = QWidget()
        col.setFixedWidth(284)
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # 1. MEDIA LINK
        media_card = ChamferFrame(self._palette, cut=16.0)
        media_card.setFixedHeight(176)
        ml = QVBoxLayout(media_card)
        ml.setContentsMargins(14, 12, 14, 12)
        ml.setSpacing(8)

        mh = QHBoxLayout()
        self._media_hdr = QLabel("● MEDIA LINK")
        self._media_hdr.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
        mh.addWidget(self._media_hdr)
        mh.addStretch(1)
        more_lbl = QLabel("•••")
        more_lbl.setStyleSheet(f"color: {self._palette.text_muted};")
        mh.addWidget(more_lbl)
        ml.addLayout(mh)

        media_well = ChamferFrame(self._palette, cut=10.0, show_grid=False, well=True)
        mwl = QVBoxLayout(media_well)
        mwl.setContentsMargins(10, 10, 10, 10)
        mwl.setSpacing(4)
        mwl.addStretch(1)
        self._media_status_lbl = QLabel("SYSTEM OFFLINE")
        self._media_status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._media_status_lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._media_status_lbl.setFont(QFont("Consolas", 9.0, QFont.Weight.Bold))
        mwl.addWidget(self._media_status_lbl, alignment=Qt.AlignmentFlag.AlignHCenter)
        self._media_sub_lbl = QLabel("")
        self._media_sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._media_sub_lbl.setWordWrap(True)
        mwl.addWidget(self._media_sub_lbl)
        mwl.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        xray_b = QPushButton("📷")
        xray_b.setObjectName("HudActionBtn")
        xray_b.setToolTip("X-Ray Vision Screen Scan")
        xray_b.clicked.connect(self.open_xray_requested.emit)
        btn_row.addWidget(xray_b)

        scr_b = QPushButton("🖥")
        scr_b.setObjectName("HudActionBtn")
        scr_b.setToolTip("Teach Me Spotlight Coach")
        scr_b.clicked.connect(self.open_teach_requested.emit)
        btn_row.addWidget(scr_b)
        mwl.addLayout(btn_row)

        ml.addWidget(media_well, stretch=1)
        lay.addWidget(media_card)

        # 2. SAT-LINK FEED
        sat_card = ChamferFrame(self._palette, cut=16.0)
        sl = QVBoxLayout(sat_card)
        sl.setContentsMargins(14, 12, 14, 10)
        sl.setSpacing(8)

        self._sat_hdr = QLabel("● SAT-LINK FEED")
        self._sat_hdr.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
        sl.addWidget(self._sat_hdr)

        sat_well = ChamferFrame(self._palette, cut=12.0, show_grid=False, well=True)
        swl = QVBoxLayout(sat_well)
        swl.setContentsMargins(10, 8, 10, 8)
        swl.setSpacing(6)

        sh = QHBoxLayout()
        self._stream_lbl = QLabel("● SATELLITE STREAM")
        self._stream_lbl.setFont(QFont("Consolas", 8.5, QFont.Weight.Bold))
        sh.addWidget(self._stream_lbl)
        sh.addStretch(1)
        self._btn_2d = QPushButton("2D")
        self._btn_2d.setObjectName("HudActionBtn")
        self._btn_2d.clicked.connect(lambda: self._set_globe_3d(False))
        self._btn_3d = QPushButton("3D")
        self._btn_3d.setObjectName("HudActionBtn")
        self._btn_3d.clicked.connect(lambda: self._set_globe_3d(True))
        sh.addWidget(self._btn_2d)
        sh.addWidget(self._btn_3d)
        swl.addLayout(sh)

        self.sat_stack = QStackedWidget()
        self.globe = GlobeCanvasWidget(self._palette)
        self.globe.setMinimumHeight(180)
        self.sat_stack.addWidget(self.globe)

        self._context_panel = QLabel("Foreground Context: Monitoring desktop...")
        self._context_panel.setWordWrap(True)
        self._context_panel.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._context_panel.setFont(QFont("Consolas", 9.5))
        self.sat_stack.addWidget(self._context_panel)
        swl.addWidget(self.sat_stack, stretch=1)

        sat_tabs = QHBoxLayout()
        sat_tabs.setSpacing(2)
        self._sat_tab_btns: list[QPushButton] = []
        for idx, (ico, lbl) in enumerate(
            (("●", "Today"), ("⌖", "Map"), ("⌕", "Search"), ("△", "Alerts"), ("⋯", "More"))
        ):
            tb = QPushButton(f"{ico}\n{lbl}")
            tb.setObjectName("HudTabBtn")
            tb.setMinimumWidth(0)
            tb.setStyleSheet("padding: 4px 2px; font-size: 9px; letter-spacing: 0px;")
            tb.clicked.connect(lambda _c=False, i=idx: self._switch_sat_tab(i))
            self._sat_tab_btns.append(tb)
            sat_tabs.addWidget(tb)
        swl.addLayout(sat_tabs)
        sl.addWidget(sat_well, stretch=1)
        lay.addWidget(sat_card, stretch=1)

        # 3. TODAY HEADLINES
        hd_card = ChamferFrame(self._palette, cut=16.0)
        hd_card.setFixedHeight(152)
        hl = QVBoxLayout(hd_card)
        hl.setContentsMargins(14, 10, 14, 10)
        hl.setSpacing(6)

        hh = QHBoxLayout()
        self._hd_hdr = QLabel("● TODAY HEADLINES")
        self._hd_hdr.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
        hh.addWidget(self._hd_hdr)
        hh.addStretch(1)
        ref_b = QPushButton("↻")
        ref_b.setObjectName("HudActionBtn")
        ref_b.setFixedSize(26, 22)
        ref_b.clicked.connect(self._refresh_live_data)
        hh.addWidget(ref_b)
        hl.addLayout(hh)

        self._headline_rows: list[QLabel] = []
        for idx in range(3):
            row = QLabel(f"0{idx + 1}  Ready for commands")
            row.setWordWrap(False)
            row.setFont(QFont("Segoe UI", 9.5))
            self._headline_rows.append(row)
            hl.addWidget(row)
        hl.addStretch(1)
        lay.addWidget(hd_card)
        return col

    # ── Center Column: Rail + Traces + Orb Core + AGENT TOWN ─────────────────

    def _build_center_column(self) -> QWidget:
        col = QWidget()
        lay = QVBoxLayout(col)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # Top Hero Row
        hero = QWidget()
        hero.setFixedHeight(262)
        hero_l = QHBoxLayout(hero)
        hero_l.setContentsMargins(0, 0, 0, 0)
        hero_l.setSpacing(0)

        # Left 4 rail buttons
        rail_w = QWidget()
        rail_w.setFixedWidth(182)
        rl = QVBoxLayout(rail_w)
        rl.setContentsMargins(0, 8, 0, 8)
        rl.setSpacing(14)

        self.traces = CircuitTraceWidget()
        self._rail_btns: list[ChamferButton] = []
        rail_specs = (
            ("MEMORY", "#00E5FF", "#00E5FF", "memory", self.open_memory_requested),
            ("SKILLS", "#FF9A3C", "#FF8C2A", "skills", self.open_skills_requested),
            ("SOUL", "#00FFA3", "#00FFA3", "soul", self.open_soul_requested),
            ("SETTING", "#94A3B8", "#64748B", "setting", self.open_settings_requested),
        )
        for idx, (label, dot_col, wash_col, icon_k, sig) in enumerate(rail_specs):
            btn = ChamferButton(
                label,
                dot_color=dot_col,
                wash_color=wash_col,
                icon_kind=icon_k,
                palette=self._palette,
                cut=10.0,
            )
            btn.setFixedHeight(44)
            btn.clicked.connect(sig.emit)
            btn.hovered_changed.connect(
                lambda hovered, i=idx: self.traces.set_active_index(i if hovered else None)
            )
            self._rail_btns.append(btn)
            rl.addWidget(btn)

        hero_l.addWidget(rail_w)
        hero_l.addWidget(self.traces)

        # Central Particle Orb Card
        orb_card = ChamferFrame(self._palette, cut=18.0)
        ol = QVBoxLayout(orb_card)
        ol.setContentsMargins(16, 12, 16, 14)
        ol.setSpacing(6)

        orb_top = QHBoxLayout()
        self.thinking_btn = QPushButton("THINKING: OFF")
        self.thinking_btn.setObjectName("HudActionBtn")
        self.thinking_btn.setCheckable(True)
        self.thinking_btn.setChecked(self._thinking)
        self.thinking_btn.clicked.connect(self._on_thinking_clicked)
        orb_top.addWidget(self.thinking_btn)
        orb_top.addStretch(1)
        self._orb_status_lbl = QLabel("IDLE")
        self._orb_status_lbl.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        orb_top.addWidget(self._orb_status_lbl)
        ol.addLayout(orb_top)

        self.orb = ParticleOrbWidget(self._palette, num_points=820)
        ol.addWidget(self.orb, stretch=1)

        btn_center = QHBoxLayout()
        btn_center.addStretch(1)
        self.start_ai_btn = ChamferButton("START AI", palette=self._palette, cut=10.0, primary=True)
        self.start_ai_btn.setFixedSize(166, 38)
        self.start_ai_btn.clicked.connect(self.voice_requested.emit)
        btn_center.addWidget(self.start_ai_btn)
        btn_center.addStretch(1)
        ol.addLayout(btn_center)

        hero_l.addWidget(orb_card, stretch=1)
        lay.addWidget(hero)

        # Bottom AGENT TOWN / VISUAL HUB / GESTURE card
        town_card = ChamferFrame(self._palette, cut=18.0)
        tl = QVBoxLayout(town_card)
        tl.setContentsMargins(14, 10, 14, 10)
        tl.setSpacing(8)

        th = QHBoxLayout()
        self._town_hdr = QLabel("● AGENT TOWN")
        self._town_hdr.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
        th.addWidget(self._town_hdr)

        self._town_ready_lbl = QLabel("READY")
        self._town_ready_lbl.setFont(QFont("Consolas", 8.5, QFont.Weight.Bold))
        th.addWidget(self._town_ready_lbl)
        th.addStretch(1)

        self._town_tabs: list[QPushButton] = []
        for idx, tlabel in enumerate(("agents", "visual hub", "gesture")):
            tb = QPushButton(tlabel)
            tb.setObjectName("HudTabBtn")
            tb.clicked.connect(lambda _c=False, i=idx: self._switch_town_tab(i))
            self._town_tabs.append(tb)
            th.addWidget(tb)

        th.addStretch(1)
        town_ref = QPushButton("↻")
        town_ref.setObjectName("HudActionBtn")
        town_ref.setFixedSize(26, 22)
        town_ref.clicked.connect(self._refresh_live_data)
        th.addWidget(town_ref)
        tl.addLayout(th)

        self.town_stack = QStackedWidget()
        self.agent_town = AgentTownWidget(self._palette)
        self.town_stack.addWidget(self.agent_town)
        self.town_stack.addWidget(self._build_visual_hub_tab())
        self.town_stack.addWidget(self._build_gesture_tab())
        tl.addWidget(self.town_stack, stretch=1)

        # Bottom Telemetry Strip
        tele = QHBoxLayout()
        tele.setSpacing(10)
        n_badge = QLabel("N")
        n_badge.setFixedSize(22, 22)
        n_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n_badge.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        n_badge.setStyleSheet("background: #061822; color: #F2FAFD; border: 1.5px solid #22E58B; border-radius: 11px;")
        tele.addWidget(n_badge)

        self._tele_online = QLabel("● Online")
        self._tele_online.setFont(QFont("Cascadia Mono", 8.5, QFont.Weight.Bold))
        tele.addWidget(self._tele_online)

        self._tele_model = QLabel("")
        self._tele_model.setFont(QFont("Cascadia Mono", 8.5))
        tele.addWidget(self._tele_model)

        self._tele_ctx = QLabel("CTX  [████░░░░]  LOCAL")
        self._tele_ctx.setFont(QFont("Cascadia Mono", 8))
        tele.addWidget(self._tele_ctx)

        self._tele_counts = QLabel("")
        self._tele_counts.setFont(QFont("Cascadia Mono", 8))
        tele.addWidget(self._tele_counts)
        tele.addStretch(1)

        chat_btn = QPushButton("✉  CHAT")
        chat_btn.setStyleSheet(
            "background-color: rgba(255, 168, 76, 30); color: #FFD7A3; "
            "border: 1px solid rgba(255, 168, 76, 115); border-radius: 4px; "
            "padding: 4px 10px; font-family: 'Cascadia Mono'; font-size: 9px; font-weight: bold;"
        )
        chat_btn.clicked.connect(lambda: self.composer_input.setFocus())
        tele.addWidget(chat_btn)
        tl.addLayout(tele)

        lay.addWidget(town_card, stretch=1)
        return col

    def _build_visual_hub_tab(self) -> QWidget:
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(10)
        actions = [
            ("X-RAY SCREEN", "Scan active window & highlight clickable controls", self.open_xray_requested),
            ("TEACH ME COACH", "Step-by-step interactive spotlight guidance", self.open_teach_requested),
            ("DESKTOP SHELL DEMO", "Preview Win32 Aura, Comet & capture-excluded HUD", self.overlay_demo_requested),
            ("CANVAS STUDIO", "Live Markdown, code & versioned artifact workspace", self.open_canvas_requested),
        ]
        for idx, (title, desc, sig) in enumerate(actions):
            card = ChamferFrame(self._palette, cut=10.0, show_grid=False, well=True)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 10)
            b = ChamferButton(title, palette=self._palette, cut=8.0)
            b.setFixedHeight(34)
            b.clicked.connect(sig.emit)
            d = QLabel(desc)
            d.setWordWrap(True)
            d.setFont(QFont("Segoe UI", 9))
            cl.addWidget(b)
            cl.addWidget(d)
            grid.addWidget(card, idx // 2, idx % 2)
        return w

    def _build_gesture_tab(self) -> QWidget:
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(6, 6, 6, 6)
        grid.setSpacing(10)
        actions = [
            ("DICTATE (CTRL+ALT+D)", self.dictate_requested),
            ("AI WRITE (CTRL+ALT+W)", self.write_requested),
            ("MAGIC PASTE", self.magic_paste_requested),
            ("MEETING COPILOT", self.meeting_requested),
            ("POCKET REMOTE", self.pocket_requested),
            ("FULL HUB", self.open_dashboard_requested),
        ]
        for idx, (lbl, sig) in enumerate(actions):
            btn = ChamferButton(lbl, palette=self._palette, cut=8.0)
            btn.setFixedHeight(44)
            btn.clicked.connect(sig.emit)
            grid.addWidget(btn, idx // 2, idx % 2)
        return w

    # ── Right Column: VOICE | AGENT | NOTES Console & Composer ───────────────

    def _build_right_column(self) -> QWidget:
        panel = ChamferFrame(self._palette, cut=18.0)
        panel.setFixedWidth(404)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        # Header tabs + action icons
        hdr = QHBoxLayout()
        hdr.setSpacing(4)
        self._right_tabs: list[QPushButton] = []
        for idx, tname in enumerate(("VOICE", "AGENT", "NOTES")):
            tb = QPushButton(tname)
            tb.setObjectName("HudTabBtn")
            tb.clicked.connect(lambda _c=False, i=idx: self._switch_right_tab(i))
            self._right_tabs.append(tb)
            hdr.addWidget(tb)
        hdr.addStretch(1)

        for sym, tip, sig in (
            ("+", "New Chat", self.new_chat_requested),
            ("↺", "History", self.open_memory_requested),
            (">_", "Dashboard Hub", self.open_dashboard_requested),
        ):
            ib = QPushButton(sym)
            ib.setObjectName("HudActionBtn")
            ib.setFixedSize(28, 24)
            ib.setToolTip(tip)
            ib.clicked.connect(sig.emit)
            hdr.addWidget(ib)
        lay.addLayout(hdr)

        self.right_stack = QStackedWidget()

        # Stream feed (used by VOICE & AGENT)
        self.stream_scroll = QScrollArea()
        self.stream_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.stream_scroll.setWidgetResizable(True)
        self.stream_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stream_scroll.viewport().setAutoFillBackground(False)
        self.stream_scroll.viewport().setStyleSheet("background: transparent;")
        self._stream_host = QWidget()
        self._stream_host.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._stream_host.setStyleSheet("background: transparent;")
        self._stream_lay = QVBoxLayout(self._stream_host)
        self._stream_lay.setContentsMargins(0, 2, 4, 4)
        self._stream_lay.setSpacing(8)
        self._stream_lay.addStretch(1)
        self.stream_scroll.setWidget(self._stream_host)
        self.right_stack.addWidget(self.stream_scroll)

        # NOTES quick tab
        notes_w = QWidget()
        nl = QVBoxLayout(notes_w)
        nl.setContentsMargins(0, 4, 0, 4)
        nl.setSpacing(8)
        self._notes_list = QLabel("No saved notes yet.")
        self._notes_list.setWordWrap(True)
        self._notes_list.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._notes_list.setFont(QFont("Consolas", 9.5))
        nl.addWidget(self._notes_list, stretch=1)
        add_note_row = QHBoxLayout()
        self._note_edit = QLineEdit()
        self._note_edit.setPlaceholderText("Quick save note to SQLite...")
        self._note_edit.returnPressed.connect(self._save_quick_note)
        add_note_b = QPushButton("Save")
        add_note_b.setObjectName("HudActionBtn")
        add_note_b.clicked.connect(self._save_quick_note)
        add_note_row.addWidget(self._note_edit, stretch=1)
        add_note_row.addWidget(add_note_b)
        nl.addLayout(add_note_row)
        self.right_stack.addWidget(notes_w)

        lay.addWidget(self.right_stack, stretch=1)

        # Composer Bar
        comp = ChamferFrame(self._palette, cut=10.0, show_grid=False, well=True)
        cl = QHBoxLayout(comp)
        cl.setContentsMargins(8, 6, 8, 6)
        cl.setSpacing(6)

        aname = (getattr(self.cfg, "assistant_name", "") or "Nova").strip() or "Nova"
        self.composer_input = QLineEdit()
        self.composer_input.setPlaceholderText(f"Type instruction or / command for {aname}...")
        self.composer_input.setStyleSheet("border: none; background: transparent; padding: 4px;")
        self.composer_input.returnPressed.connect(self._submit_composer)
        cl.addWidget(self.composer_input, stretch=1)

        mic_b = QPushButton("🎙")
        mic_b.setObjectName("HudActionBtn")
        mic_b.setFixedSize(30, 28)
        mic_b.setToolTip("Speak command")
        mic_b.clicked.connect(self.voice_requested.emit)
        cl.addWidget(mic_b)

        att_b = QPushButton("📎")
        att_b.setObjectName("HudActionBtn")
        att_b.setFixedSize(30, 28)
        att_b.setToolTip("Open Canvas Studio")
        att_b.clicked.connect(self.open_canvas_requested.emit)
        cl.addWidget(att_b)

        send_b = QPushButton("↑")
        send_b.setObjectName("HudActionBtn")
        send_b.setFixedSize(30, 28)
        send_b.setToolTip("Send command")
        send_b.clicked.connect(self._submit_composer)
        cl.addWidget(send_b)
        lay.addWidget(comp)

        return panel

    # ── Theme & Tab Switching ────────────────────────────────────────────────

    def sync_from_config(self) -> None:
        """Refresh Cockpit title, theme, composer hint, and telemetry from cfg."""
        aname = (getattr(self.cfg, "assistant_name", "") or "Nova").strip() or "Nova"
        self._title_lbl.setText("HeyNova" if aname.upper() == "NOVA" else f"HeyNova · {aname}")
        self.composer_input.setPlaceholderText(f"Type instruction or / command for {aname}...")
        theme_id = (getattr(self.cfg, "cockpit_theme", "cyan") or "cyan").lower()
        if theme_id != self._theme_id and theme_id in COCKPIT_THEMES:
            self.set_cockpit_theme(theme_id)
        self._refresh_live_data()

    def set_cockpit_theme(self, theme_id: str) -> None:
        tid = (theme_id or "cyan").strip().lower()
        if tid not in COCKPIT_THEMES:
            tid = "cyan"
        self._theme_id = tid
        self._palette = get_cockpit_palette(tid)
        self._apply_palette()
        self.theme_changed.emit(tid)

    def _apply_palette(self) -> None:
        pal = self._palette
        r, g, b = pal.accent_rgb
        self.setStyleSheet(build_cockpit_qss(pal))

        self._tb_dot.setStyleSheet(f"color: {pal.accent};")
        self._ver_lbl.setStyleSheet(f"color: {pal.secondary};")
        for lbl in (self._media_hdr, self._sat_hdr, self._hd_hdr, self._town_hdr):
            lbl.setStyleSheet(f"color: {pal.accent};")
        self._stream_lbl.setStyleSheet(f"color: {pal.secondary};")
        self._town_ready_lbl.setStyleSheet(
            f"background-color: rgba({r}, {g}, {b}, 22); color: {pal.text_dim}; "
            f"border: 1px solid rgba({r}, {g}, {b}, 65); border-radius: 4px; padding: 1px 7px;"
        )
        self._media_status_lbl.setStyleSheet(
            f"background-color: rgba({r}, {g}, {b}, 18); color: {pal.text_muted}; "
            f"border: 1px solid rgba({r}, {g}, {b}, 55); border-radius: 10px; padding: 4px 14px;"
        )
        self._orb_status_lbl.setStyleSheet(f"color: {pal.accent};")
        self._tele_online.setStyleSheet(f"color: {pal.secondary};")
        self._tele_model.setStyleSheet(f"color: {pal.text_dim};")
        self._tele_ctx.setStyleSheet(f"color: {pal.text_muted};")
        self._tele_counts.setStyleSheet(f"color: {pal.text_muted};")

        for tid, btn in self._theme_btns.items():
            if tid == self._theme_id:
                btn.setStyleSheet(
                    f"background-color: rgba({r}, {g}, {b}, 46); color: {pal.text}; "
                    f"border: 1px solid {pal.accent}; border-radius: 5px; padding: 4px 10px; font-size: 11px; font-weight: 700;"
                )
            else:
                btn.setStyleSheet("")

        for frame in self.findChildren(ChamferFrame):
            frame.set_palette_cfg(pal)
        for btn in self._rail_btns:
            btn.set_palette_cfg(pal)
        self.start_ai_btn.set_palette_cfg(pal)
        self.orb.set_palette_cfg(pal)
        self.globe.set_palette_cfg(pal)
        self.agent_town.set_palette_cfg(pal)
        self._switch_sat_tab(0)
        self._switch_town_tab(0)
        self._switch_right_tab(1)

    def _set_globe_3d(self, is_3d: bool) -> None:
        self.globe.set_mode_3d(is_3d)
        self.sat_stack.setCurrentIndex(0)

    def _switch_sat_tab(self, idx: int) -> None:
        for i, btn in enumerate(self._sat_tab_btns):
            btn.setProperty("active", "true" if i == idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.sat_stack.setCurrentIndex(1 if idx in (2, 3, 4) else 0)

    def _switch_town_tab(self, idx: int) -> None:
        for i, btn in enumerate(self._town_tabs):
            btn.setProperty("active", "true" if i == idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.town_stack.setCurrentIndex(idx)

    def _switch_right_tab(self, idx: int) -> None:
        for i, btn in enumerate(self._right_tabs):
            btn.setProperty("active", "true" if i == idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.right_stack.setCurrentIndex(1 if idx == 2 else 0)
        if idx == 2:
            self._refresh_notes_tab()

    def _on_thinking_clicked(self, checked: bool) -> None:
        self._thinking = bool(checked)
        self.thinking_btn.setText("THINKING: ON" if self._thinking else "THINKING: OFF")
        self.orb.set_thinking(self._thinking)
        self.thinking_toggled.emit(self._thinking)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ── Runtime Hooks called by AppController ────────────────────────────────

    def set_status(self, mode: str, text: str, badge_state: str) -> None:
        st = (badge_state or "idle").lower()
        active = st in {"listening", "thinking", "speaking", "acting"}
        self._active_voice = active
        self.orb.set_active(active)
        self.orb.set_thinking(st == "thinking" or self._thinking)
        self._orb_status_lbl.setText((text or st).upper())
        self.agent_town.set_nova_status(st if active else "READY")
        self._town_ready_lbl.setText(st.upper() if active else "READY")
        if st == "listening":
            self.start_ai_btn.setText("LISTENING...")
        elif st == "thinking":
            self.start_ai_btn.setText("THINKING...")
        elif st == "speaking":
            self.start_ai_btn.setText("SPEAKING...")
        else:
            self.start_ai_btn.setText("START AI")

    def set_audio_level(self, level: float) -> None:
        self.orb.set_audio_level(level)

    def append_user_message(self, text: str) -> None:
        if text.strip():
            self._append_card("OPERATOR", text.strip())

    def show_reply(self, text: str) -> None:
        if text.strip():
            self._append_card("HEYNOVA", text.strip())

    def stream_reply_start(self) -> None:
        self._stream_buf = ""
        card = _StreamMessageCard("HEYNOVA", "...", palette=self._palette)
        labels = card.findChildren(QLabel)
        self._stream_card_lbl = labels[3] if len(labels) > 3 else None
        self._insert_stream_widget(card)

    def stream_reply_chunk(self, piece: str) -> None:
        self._stream_buf += piece
        if self._stream_card_lbl is not None:
            self._stream_card_lbl.setText(self._stream_buf)
            self._scroll_stream_to_bottom()

    def stream_reply_finish(self) -> None:
        self._stream_card_lbl = None

    def append_tool_step(self, step: int, total: int, label: str) -> None:
        self._append_card(
            "ACTION",
            f"Step {step}/{total}" if total else f"Step {step}",
            code_block=label,
        )

    def update_media(self, active: bool, title: str, artist: str, lyric: str, progress: float) -> None:
        if active and title:
            self._media_status_lbl.setText(title[:28])
            self._media_sub_lbl.setText(f"{artist}\n{lyric.splitlines()[0][:36] if lyric else ''}".strip())
        else:
            self._media_status_lbl.setText("SYSTEM OFFLINE")
            self._media_sub_lbl.setText("")

    def set_foreground_context(self, category: str, short_label: str) -> None:
        lbl = short_label or "Desktop"
        self._context_panel.setText(
            f"ACTIVE WINDOW\n"
            f"  Category : {category.upper()}\n"
            f"  Target   : {lbl}\n\n"
            f"PRIVACY\n"
            f"  Capture Exclusion : WDA_EXCLUDEFROMCAPTURE\n"
            f"  Local Vault       : SQLite WAL + DPAPI"
        )

    def _insert_stream_widget(self, w: QWidget) -> None:
        idx = max(0, self._stream_lay.count() - 1)
        self._stream_lay.insertWidget(idx, w)
        while self._stream_lay.count() > 48:
            item = self._stream_lay.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        QTimer.singleShot(20, self._scroll_stream_to_bottom)

    def _append_card(self, role: str, body: str, code_block: str = "") -> None:
        self._insert_stream_widget(_StreamMessageCard(role, body, palette=self._palette, code_block=code_block))

    def _scroll_stream_to_bottom(self) -> None:
        sb = self.stream_scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    def focus_command_input(self) -> None:
        self.composer_input.setFocus()

    def _submit_composer(self) -> None:
        txt = self.composer_input.text().strip()
        if not txt:
            return
        self.composer_input.clear()
        self.append_user_message(txt)
        self.command_submitted.emit(txt)

    def _save_quick_note(self) -> None:
        txt = self._note_edit.text().strip()
        if not txt:
            return
        self._note_edit.clear()
        self.store.save_moment_note(txt)
        self.store.add_note(txt)
        self._refresh_notes_tab()
        self._refresh_live_data()

    def _refresh_notes_tab(self) -> None:
        try:
            notes = self.store.list_notes()[:8]
            moments = self.store.list_moment_notes(5)
            lines = ["SAVED NOTES"]
            for n in notes:
                lines.append(f"• {n.content[:80]}")
            if moments:
                lines.append("\nRECENT FLOOR MOMENTS")
                for m in moments:
                    lines.append(f"• {str(m.get('text') or '')[:80]}")
            self._notes_list.setText("\n".join(lines))
        except Exception:
            pass

    def _refresh_live_data(self) -> None:
        try:
            tasks = self.store.list_tasks()
            rems = self.store.list_pending_reminders()
            mems = self.store.list_memories(limit=50)
            model_name = (
                self.cfg.llm_model
                if self.cfg.ai_provider == "local"
                else (self.cfg.gemini_model or self.cfg.openai_model or "auto")
            )
            self._tele_model.setText(f"◈ {model_name}")
            self._tele_counts.setText(f"Tasks: {len(tasks)}  ·  Memories: {len(mems)}")

            entries: list[str] = []
            for r in rems[:2]:
                entries.append(f"Reminder: {r.text}")
            for t in tasks[:3]:
                entries.append(f"Task: {t.title}")
            if not entries:
                entries = [
                    "System online — Say 'Hey Nova' or press START AI",
                    "Capture-excluded Desktop Shell (WDA_EXCLUDEFROMCAPTURE)",
                    "Local-First SQLite + DPAPI Credential Vault active",
                ]
            for idx, lbl in enumerate(self._headline_rows):
                text = entries[idx] if idx < len(entries) else ""
                if text:
                    clipped = text if len(text) <= 36 else text[:35] + "…"
                    lbl.setText(f"0{idx + 1}  {clipped}")
                    lbl.setStyleSheet(f"color: {self._palette.text_dim};")
                else:
                    lbl.setText("")
        except Exception:
            pass

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()

    def shutdown_ui(self) -> None:
        self._refresh_timer.stop()
        self.orb.stop_anim()
        self.traces.stop_anim()
        self.globe.stop_anim()
        self.agent_town.stop_anim()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 46:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton and not self.isMaximized():
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
