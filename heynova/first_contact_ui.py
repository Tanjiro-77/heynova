"""Stonic-matched 9-step 'First Contact' cinema onboarding experience for HeyNova."""

from __future__ import annotations

import ctypes
import datetime as dt
import os
import platform
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from heynova.audio import list_input_devices
from heynova.cockpit_theme import (
    COCKPIT_THEMES,
    ChamferButton,
    ChamferFrame,
    CockpitPalette,
    HairstyleCarouselWidget,
    HologramAvatarCanvas,
    PhoneRemoteMockupWidget,
    StonicBracketButton,
    VoiceNotePillWidget,
    build_cockpit_qss,
    get_cockpit_palette,
)
from heynova.config import SUPPORTED_LANGUAGES, HeyNovaConfig
from heynova.llm import parse_api_keys
from heynova.setup_wizard import IOSToggle, LiveMicMeter, LocalAIBrainHelper, _load_agreement_text
from heynova.show_me_overlay import ShowMeDemoOverlay
from heynova.startup import is_startup_enabled, register_start_menu_shortcut, set_startup_enabled
from heynova.storage import LocalStore
from heynova.theme import apply_app_theme


def _detect_machine_summary() -> str:
    """Detect RAM (GB) and CPU label locally without external dependencies."""
    ram_gb = 0
    if os.name == "nt":
        try:
            class _MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_uint64),
                    ("ullAvailPhys", ctypes.c_uint64),
                    ("ullTotalPageFile", ctypes.c_uint64),
                    ("ullAvailPageFile", ctypes.c_uint64),
                    ("ullTotalVirtual", ctypes.c_uint64),
                    ("ullAvailVirtual", ctypes.c_uint64),
                    ("ullAvailExtendedVirtual", ctypes.c_uint64),
                ]

            st = _MEMSTAT()
            st.dwLength = ctypes.sizeof(_MEMSTAT)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                ram_gb = max(1, round(st.ullTotalPhys / (1024 ** 3)))
        except Exception:
            pass

    cpu = ""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                raw_cpu, _ = winreg.QueryValueEx(k, "ProcessorNameString")
                cpu = str(raw_cpu or "")
        except Exception:
            pass
    if not cpu:
        cpu = platform.processor() or "Desktop CPU"
    for tok in ("Core(TM) ", "Core ", "Ryzen "):
        if tok in cpu:
            idx = cpu.find(tok)
            short = cpu[idx:].replace("(TM)", "").replace("(R)", "").split("@")[0].strip()
            cpu = " ".join(short.split()[:2])
            break
    else:
        cpu = " ".join(cpu.split()[:3]) or "Desktop CPU"

    if ram_gb:
        return f"A good machine. {ram_gb} GB, {cpu}."
    return f"Ready on {cpu}."


def _detect_operator_name() -> str:
    raw = os.environ.get("USERNAME") or os.environ.get("USER") or "Operator"
    clean = "".join(ch for ch in raw if ch.isalnum() or ch in (" ", "_", "-")).replace("_", " ").strip()
    return clean.split()[0].title() if clean else "Operator"


class FirstContactDialog(QDialog):
    """9-step Stonic 'First Contact' dark sci-fi onboarding dialog."""

    _FEMALE_PERSONAS = (
        ("nova", "Nova", "Warm, sharp & playfully attentive"),
        ("girlfriend", "Aria", "Affectionate, teasing & deeply personal"),
        ("assistant", "Clara", "Crisp, organized & effortlessly calm"),
        ("bestie", "Maya", "Energetic, candid & always in your corner"),
    )
    _MALE_PERSONAS = (
        ("jarvis", "Jarvis", "Composed AI butler with dry wit"),
        ("mentor", "Atlas", "Calm, grounded & strategic"),
        ("bro", "Leo", "Direct, loyal & zero fluff"),
    )

    def __init__(self, cfg: HeyNovaConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._drag_offset = None
        self._step_idx = 0  # 0..8 -> STEP 1 OF 9 .. STEP 9 OF 9
        self._theme_id = (cfg.cockpit_theme or "cyan").lower()
        if self._theme_id not in COCKPIT_THEMES:
            self._theme_id = "cyan"
        self._palette: CockpitPalette = get_cockpit_palette(self._theme_id)

        self._operator_name = cfg.operator_name or _detect_operator_name()
        self._assistant_name = cfg.assistant_name if cfg.assistant_name and cfg.assistant_name != "HeyNova" else "Nova"
        self._gender = cfg.avatar_gender if cfg.avatar_gender in ("female", "male") else "female"
        self._hair = cfg.avatar_hair if cfg.avatar_hair in ("straight", "bob", "wavy") else "bob"
        self._persona = cfg.avatar_persona or ("nova" if self._gender == "female" else "jarvis")
        self._age = cfg.assistant_age or "24"
        self._selected_title = cfg.user_title or ""
        self._selected_ai_mode = cfg.ai_provider or "auto"
        self._detected_local_url = cfg.llm_base_url or "http://127.0.0.1:11434/v1"
        self._music_on = True
        self._char_carousel_open = False
        self._naming_sub = 0  # 0=name, 1=age, 2=nickname
        self._calib_sub = 0   # 0..2=questions, 3=summary
        self._calib_answers: list[str] = []
        self._first_photo_path: str = ""
        self._showme_done = False
        self._showme_overlay: ShowMeDemoOverlay | None = None

        self.setObjectName("FirstContactRoot")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        scr = QApplication.primaryScreen()
        target_w, target_h = 1140, 680
        if scr is not None:
            avail = scr.availableGeometry()
            target_w = min(1140, max(860, avail.width() - 40))
            target_h = min(680, max(580, avail.height() - 40))
        self.setFixedSize(target_w, target_h)
        if scr is not None:
            avail = scr.availableGeometry()
            self.move(avail.x() + (avail.width() - target_w) // 2, avail.y() + (avail.height() - target_h) // 2)

        self._ai_helper = LocalAIBrainHelper(self)
        self._ai_helper.specs_ready.connect(self._on_specs_ready)
        self._ai_helper.test_done.connect(self._on_test_done)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._root_frame = QFrame(self)
        self._root_frame.setObjectName("FirstContactVoid")
        outer.addWidget(self._root_frame)

        root_l = QVBoxLayout(self._root_frame)
        root_l.setContentsMargins(36, 16, 28, 22)
        root_l.setSpacing(0)

        # ── Minimal Top Chrome (`HEYNOVA | ARNAV`  ...  `— □ ✕`) ────────────
        top = QHBoxLayout()
        top.setSpacing(10)
        self._top_dot = QLabel("✦")
        self._top_dot.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        top.addWidget(self._top_dot)

        self._brand_lbl = QLabel(f"HEYNOVA   |   {self._operator_name.upper()}")
        f_br = QFont("Bahnschrift SemiCondensed", 10.5, QFont.Weight.DemiBold)
        f_br.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3.6)
        self._brand_lbl.setFont(f_br)
        top.addWidget(self._brand_lbl)
        top.addStretch(1)

        for sym, slot in (("—", self.showMinimized), ("✕", self.reject)):
            b = QPushButton(sym)
            b.setFixedSize(30, 26)
            b.setStyleSheet("QPushButton { background: transparent; border: none; color: #7C94A2; font-size: 13px; } QPushButton:hover { color: #F2FAFD; }")
            b.clicked.connect(slot)
            top.addWidget(b)
        root_l.addLayout(top)

        # ── Main Stage Area (normal 2-col vs full-width Carousel) ───────────
        self._center_stack = QStackedWidget()

        # Page 0: Dynamic 2-column stage (swaps Hero left/right cleanly!)
        self._two_col_page = QWidget()
        self._two_col_layout = QHBoxLayout(self._two_col_page)
        self._two_col_layout.setContentsMargins(16, 12, 16, 12)
        self._two_col_layout.setSpacing(28)

        self._form_wrap = QWidget()
        self._form_wrap.setFixedWidth(440)
        fw_l = QVBoxLayout(self._form_wrap)
        fw_l.setContentsMargins(0, 0, 0, 0)
        fw_l.setSpacing(8)
        fw_l.addStretch(1)

        self._kicker_lbl = QLabel("■  STEP 1 OF 9")
        f_kick = QFont("Cascadia Mono", 9, QFont.Weight.DemiBold)
        f_kick.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.2)
        self._kicker_lbl.setFont(f_kick)
        fw_l.addWidget(self._kicker_lbl)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_step1_scan())
        self.stack.addWidget(self._build_step2_language())
        self.stack.addWidget(self._build_step3_engine())
        self.stack.addWidget(self._build_step4_character())
        self.stack.addWidget(self._build_step5_naming())
        self.stack.addWidget(self._build_step6_calibration())
        self.stack.addWidget(self._build_step7_memory())
        self.stack.addWidget(self._build_step8_voicenote())
        self.stack.addWidget(self._build_step9_showme())
        fw_l.addWidget(self.stack)
        fw_l.addStretch(1)

        self._hero_wrap = QWidget()
        hw_l = QHBoxLayout(self._hero_wrap)
        hw_l.setContentsMargins(0, 0, 0, 0)
        hw_l.setSpacing(12)
        self.hero_canvas = HologramAvatarCanvas(self._palette)
        hw_l.addWidget(self.hero_canvas, stretch=1)
        self.phone_mockup = PhoneRemoteMockupWidget(self._palette)
        self.phone_mockup.setVisible(False)
        hw_l.addWidget(self.phone_mockup, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._two_col_layout.addWidget(self._form_wrap)
        self._two_col_layout.addWidget(self._hero_wrap, stretch=1)
        self._hero_on_left = False
        self._center_stack.addWidget(self._two_col_page)

        # Page 1: Full-width Female Hairstyle Carousel (Screenshot 32)
        self._center_stack.addWidget(self._build_hairstyle_page())
        root_l.addWidget(self._center_stack, stretch=1)

        # ── Bottom Bar (9 dashes + Sign-in/Engine link + Theme + Music) ──────
        bot = QHBoxLayout()
        bot.setSpacing(6)
        self._dash_btns: list[QPushButton] = []
        for i in range(9):
            d = QPushButton("")
            d.setCursor(Qt.CursorShape.PointingHandCursor)
            d.setFixedSize(24, 14)
            d.clicked.connect(lambda _c=False, idx=i: self._jump_to_stage(idx))
            self._dash_btns.append(d)
            bot.addWidget(d)

        bot.addStretch(1)

        self._already_btn = QPushButton("Already have a key? Configure Engine")
        self._already_btn.setObjectName("HudActionBtn")
        self._already_btn.setStyleSheet("border: none; background: transparent; text-decoration: underline;")
        self._already_btn.clicked.connect(lambda: self._jump_to_stage(2))
        bot.addWidget(self._already_btn)

        self._theme_btn = QPushButton(f"🎨  Theme: {self._palette.label}")
        self._theme_btn.setObjectName("HudActionBtn")
        self._theme_btn.clicked.connect(self._cycle_theme)
        bot.addWidget(self._theme_btn)

        self._music_btn = QPushButton("🔊  Music on")
        self._music_btn.setObjectName("HudActionBtn")
        self._music_btn.clicked.connect(self._toggle_music)
        bot.addWidget(self._music_btn)
        root_l.addLayout(bot)

        self._apply_palette()
        self._refresh_stage()
        QTimer.singleShot(200, lambda: self._ai_helper.check_specs_async(self._detected_local_url))

    # ── Step 1: Greeting, Hardware, Name Confirm (Screenshot 29) ─────────────

    def _build_step1_scan(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hr = dt.datetime.now().hour
        part = "morning" if hr < 12 else ("afternoon" if hr < 17 else "evening")
        t_str = dt.datetime.now().strftime("%I:%M").lstrip("0")
        g1 = QLabel(f"Good {part}. It's {t_str}.")
        g1.setFont(QFont("Segoe UI", 12))
        g1.setObjectName("DimSub")
        lay.addWidget(g1)

        hw = QLabel(_detect_machine_summary())
        hw.setFont(QFont("Segoe UI", 12))
        hw.setObjectName("DimSub")
        lay.addWidget(hw)
        lay.addSpacing(4)

        self._s1_question = QLabel(f"Is your name {self._operator_name}?")
        self._s1_question.setFont(QFont("Bahnschrift SemiCondensed", 26, QFont.Weight.Normal))
        lay.addWidget(self._s1_question)

        self._s1_edit = QLineEdit(self._operator_name)
        self._s1_edit.setObjectName("StonicLineInput")
        self._s1_edit.setPlaceholderText("TYPE YOUR NAME")
        self._s1_edit.setVisible(False)
        self._s1_edit.returnPressed.connect(self._confirm_custom_name)
        lay.addWidget(self._s1_edit)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        self._s1_yes_btn = StonicBracketButton(f"YES, I'M {self._operator_name.upper()}", palette=self._palette, primary=True)
        self._s1_yes_btn.setFixedSize(205, 42)
        self._s1_yes_btn.clicked.connect(self._confirm_operator_yes)
        btn_row.addWidget(self._s1_yes_btn)

        self._s1_no_btn = StonicBracketButton("NO", palette=self._palette, quiet=True)
        self._s1_no_btn.setFixedSize(82, 42)
        self._s1_no_btn.clicked.connect(self._toggle_custom_name_input)
        btn_row.addWidget(self._s1_no_btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)
        lay.addSpacing(8)

        priv = QLabel("■  Nothing here leaves this computer.")
        priv.setObjectName("GreenMeta")
        priv.setFont(QFont("Segoe UI", 9.5))
        lay.addWidget(priv)
        return w

    def _confirm_operator_yes(self) -> None:
        if self._s1_edit.isVisible():
            self._confirm_custom_name()
            return
        self._jump_to_stage(1)

    def _toggle_custom_name_input(self) -> None:
        if not self._s1_edit.isVisible():
            self._s1_edit.setVisible(True)
            self._s1_edit.selectAll()
            self._s1_edit.setFocus()
            self._s1_yes_btn.setText("CONFIRM NAME")
            self._s1_no_btn.setText("CANCEL")
        else:
            self._s1_edit.setVisible(False)
            self._s1_yes_btn.setText(f"YES, I'M {self._operator_name.upper()}")
            self._s1_no_btn.setText("NO")

    def _confirm_custom_name(self) -> None:
        typed = self._s1_edit.text().strip()
        if typed:
            self._operator_name = typed
            self._brand_lbl.setText(f"HEYNOVA   |   {self._operator_name.upper()}")
            self._s1_question.setText(f"Is your name {self._operator_name}?")
            self._s1_yes_btn.setText(f"YES, I'M {self._operator_name.upper()}")
        self._s1_edit.setVisible(False)
        self._s1_no_btn.setText("NO")
        self._jump_to_stage(1)

    # ── Step 2: Language & Privacy Agreement ─────────────────────────────────

    def _build_step2_language(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        ttl = QLabel("Language & Privacy.")
        ttl.setFont(QFont("Bahnschrift SemiCondensed", 25, QFont.Weight.Normal))
        lay.addWidget(ttl)

        sub = QLabel("Choose your spoken language and confirm local-first safety.")
        sub.setObjectName("DimSub")
        lay.addWidget(sub)

        self.lang_combo = QComboBox()
        for code, name in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(name, code)
        idx = self.lang_combo.findData(self.cfg.language or "auto")
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        lay.addWidget(self.lang_combo)

        eula = QTextEdit()
        eula.setReadOnly(True)
        eula.setPlainText(_load_agreement_text())
        eula.setFixedHeight(92)
        lay.addWidget(eula)

        arow = QHBoxLayout()
        albl = QLabel("Accept Local-First Privacy & Safety Terms")
        albl.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        self.agree_toggle = IOSToggle(self.cfg.accepted_eula or True)
        arow.addWidget(albl, stretch=1)
        arow.addWidget(self.agree_toggle)
        lay.addLayout(arow)

        nav = QHBoxLayout()
        cont = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        cont.setFixedSize(184, 42)
        cont.clicked.connect(lambda: self._jump_to_stage(2) if self.agree_toggle.isChecked() else None)
        back = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        back.setFixedSize(88, 42)
        back.clicked.connect(lambda: self._jump_to_stage(0))
        nav.addWidget(cont)
        nav.addWidget(back)
        nav.addStretch(1)
        lay.addLayout(nav)
        return w

    # ── Step 3: Cognitive Engine, Keys & Mic ─────────────────────────────────

    def _build_step3_engine(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        ttl = QLabel("Brain & Microphone.")
        ttl.setFont(QFont("Segoe UI", 21, QFont.Weight.DemiBold))
        lay.addWidget(ttl)

        self.specs_lbl = QLabel("Scanning local Ollama & hardware...")
        self.specs_lbl.setObjectName("DimSub")
        self.specs_lbl.setFont(QFont("Consolas", 9))
        lay.addWidget(self.specs_lbl)

        mrow = QHBoxLayout()
        mrow.setSpacing(6)
        self._ai_btns: dict[str, ChamferButton] = {}
        for mid, mlbl in (("auto", "Auto"), ("gemini", "Gemini"), ("openai", "OpenAI"), ("local", "Local")):
            b = ChamferButton(mlbl.upper(), palette=self._palette, cut=6.0)
            b.setFixedHeight(32)
            b.clicked.connect(lambda _c=False, m=mid: self._select_ai_mode(m))
            self._ai_btns[mid] = b
            mrow.addWidget(b)
        lay.addLayout(mrow)

        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Gemini API Key(s) (DPAPI-encrypted) — optional for Local")
        keys = [self.cfg.gemini_api_key] + list(self.cfg.gemini_fallback_keys or [])
        self.key_edit.setText(", ".join([k for k in keys if k]))
        lay.addWidget(self.key_edit)

        combos = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gpt-4o-mini"):
            self.model_combo.addItem(m)
        self.model_combo.setCurrentText(self.cfg.gemini_model or "gemini-3.5-flash-lite")

        self.wiz_local_model = QComboBox()
        self.wiz_local_model.setEditable(True)
        for m in ("qwen2.5:7b", "qwen2.5:3b", "llama3.2:3b"):
            self.wiz_local_model.addItem(m)
        self.wiz_local_model.setCurrentText(self.cfg.llm_model or "qwen2.5:7b")
        combos.addWidget(self.model_combo)
        combos.addWidget(self.wiz_local_model)
        lay.addLayout(combos)

        trow = QHBoxLayout()
        self.test_ai_btn = ChamferButton("TEST ENGINE", palette=self._palette, cut=6.0)
        self.test_ai_btn.setFixedSize(140, 32)
        self.test_ai_btn.clicked.connect(self._run_test_connection)
        self.test_lbl = QLabel("")
        self.test_lbl.setFont(QFont("Consolas", 9))
        trow.addWidget(self.test_ai_btn)
        trow.addWidget(self.test_lbl, stretch=1)
        lay.addLayout(trow)

        self.mic_combo = QComboBox()
        self.mic_combo.addItem("System Default Microphone", None)
        try:
            for dev_id, dev_name in list_input_devices():
                self.mic_combo.addItem(dev_name, dev_id)
        except Exception:
            pass
        if self.cfg.mic_device is not None:
            idx = self.mic_combo.findData(self.cfg.mic_device)
            if idx >= 0:
                self.mic_combo.setCurrentIndex(idx)
        self.mic_combo.currentIndexChanged.connect(lambda _i: self._restart_mic())
        lay.addWidget(self.mic_combo)

        self.mic_meter = LiveMicMeter(dark_hud=True)
        lay.addWidget(self.mic_meter)

        toggles = QHBoxLayout()
        self.voice_toggle = IOSToggle(self.cfg.voice_enabled)
        self.wake_toggle = IOSToggle(self.cfg.wake_word_enabled)
        self.startup_toggle = IOSToggle(is_startup_enabled())
        for txt, tg in (("Voice", self.voice_toggle), ("Wake Word", self.wake_toggle), ("Startup", self.startup_toggle)):
            lb = QLabel(txt)
            lb.setFont(QFont("Segoe UI", 9))
            toggles.addWidget(lb)
            toggles.addWidget(tg)
        toggles.addStretch(1)
        lay.addLayout(toggles)

        nav = QHBoxLayout()
        cont = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        cont.setFixedSize(184, 42)
        cont.clicked.connect(lambda: self._jump_to_stage(3))
        back = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        back.setFixedSize(88, 42)
        back.clicked.connect(lambda: self._jump_to_stage(1))
        nav.addWidget(cont)
        nav.addWidget(back)
        nav.addStretch(1)
        lay.addLayout(nav)
        return w

    # ── Step 4: Choose Character + Hairstyle Carousel (Screenshots 30-32) ──────

    def _build_step4_character(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        ttl = QLabel("Choose your character.")
        ttl.setFont(QFont("Bahnschrift SemiCondensed", 25, QFont.Weight.Normal))
        lay.addWidget(ttl)

        g_row = QHBoxLayout()
        g_row.setSpacing(10)
        self._btn_female = ChamferButton("FEMALE", palette=self._palette, cut=2.0)
        self._btn_female.setFixedHeight(38)
        self._btn_female.clicked.connect(lambda: self._select_gender("female"))
        self._btn_male = ChamferButton("MALE", palette=self._palette, cut=2.0)
        self._btn_male.setFixedHeight(38)
        self._btn_male.clicked.connect(lambda: self._select_gender("male"))
        g_row.addWidget(self._btn_female)
        g_row.addWidget(self._btn_male)
        lay.addLayout(g_row)

        hint = QLabel("Click a persona to preview:")
        hint.setObjectName("DimSub")
        hint.setFont(QFont("Segoe UI", 9))
        lay.addWidget(hint)

        self._persona_list_lay = QVBoxLayout()
        self._persona_list_lay.setSpacing(8)
        lay.addLayout(self._persona_list_lay)
        self._persona_btns: list[ChamferButton] = []
        self._rebuild_persona_buttons()

        nav = QHBoxLayout()
        self._char_cont_btn = StonicBracketButton("CONTINUE WITH NOVA", palette=self._palette, primary=True)
        self._char_cont_btn.setFixedSize(250, 42)
        self._char_cont_btn.clicked.connect(self._on_character_continue)
        back = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        back.setFixedSize(88, 42)
        back.clicked.connect(lambda: self._jump_to_stage(2))
        nav.addWidget(self._char_cont_btn)
        nav.addWidget(back)
        nav.addStretch(1)
        lay.addLayout(nav)
        return w

    def _rebuild_persona_buttons(self) -> None:
        while self._persona_list_lay.count():
            item = self._persona_list_lay.takeAt(0)
            if item and item.widget():
                w = item.widget()
                w.setParent(None)
                w.deleteLater()
        self._persona_btns.clear()

        specs = self._FEMALE_PERSONAS if self._gender == "female" else self._MALE_PERSONAS
        for pid, pname, pdesc in specs:
            b = ChamferButton(f"{pname}   ·   {pdesc}", palette=self._palette, cut=2.0)
            b.setFixedHeight(42)
            b.set_active(pid == self._persona)
            b.clicked.connect(lambda _c=False, p=pid, n=pname: self._select_persona(p, n))
            self._persona_btns.append(b)
            self._persona_list_lay.addWidget(b)

    def _select_gender(self, gender: str) -> None:
        self._gender = gender
        specs = self._FEMALE_PERSONAS if gender == "female" else self._MALE_PERSONAS
        self._persona = specs[0][0]
        self._assistant_name = specs[0][1]
        self._btn_female.set_active(gender == "female")
        self._btn_male.set_active(gender == "male")
        self._rebuild_persona_buttons()
        self._char_cont_btn.setText(f"CONTINUE WITH {self._assistant_name.upper()}")
        self.hero_canvas.set_avatar(self._gender, self._hair)

    def _select_persona(self, pid: str, pname: str) -> None:
        self._persona = pid
        self._assistant_name = pname
        specs = self._FEMALE_PERSONAS if self._gender == "female" else self._MALE_PERSONAS
        for (spid, _, _), btn in zip(specs, self._persona_btns):
            btn.set_active(spid == pid)
        self._char_cont_btn.setText(f"CONTINUE WITH {pname.upper()}")

    def _on_character_continue(self) -> None:
        if self._gender == "female":
            self._char_carousel_open = True
            self._hair_carousel.set_hair(self._hair)
            self._update_carousel_caption()
            self._center_stack.setCurrentIndex(1)
        else:
            self._jump_to_stage(4)

    def _build_hairstyle_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(12, 6, 12, 6)
        lay.setSpacing(6)

        kicker = QLabel("STEP 4 OF 9")
        kicker.setAlignment(Qt.AlignmentFlag.AlignCenter)
        kicker.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
        kicker.setStyleSheet(f"color: {self._palette.accent};")
        lay.addWidget(kicker)

        sub = QLabel("Same voice, same personality. Only her hair changes.")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setFont(QFont("Segoe UI", 12))
        lay.addWidget(sub)

        mid = QHBoxLayout()
        left_arr = QPushButton("‹")
        left_arr.setObjectName("HudActionBtn")
        left_arr.setFixedSize(38, 38)
        left_arr.setFont(QFont("Segoe UI", 16))
        left_arr.clicked.connect(lambda: self._step_carousel(-1))

        self._hair_carousel = HairstyleCarouselWidget(self._palette)
        self._hair_carousel.hair_changed.connect(lambda _h: self._update_carousel_caption())

        right_arr = QPushButton("›")
        right_arr.setObjectName("HudActionBtn")
        right_arr.setFixedSize(38, 38)
        right_arr.setFont(QFont("Segoe UI", 16))
        right_arr.clicked.connect(lambda: self._step_carousel(1))

        mid.addWidget(left_arr)
        mid.addWidget(self._hair_carousel, stretch=1)
        mid.addWidget(right_arr)
        lay.addLayout(mid, stretch=1)

        self._hair_title_lbl = QLabel("Short bob")
        self._hair_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hair_title_lbl.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        lay.addWidget(self._hair_title_lbl)

        self._hair_desc_lbl = QLabel("Short, soft chin-length bob")
        self._hair_desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hair_desc_lbl.setObjectName("DimSub")
        lay.addWidget(self._hair_desc_lbl)

        btns = QHBoxLayout()
        btns.addStretch(1)
        back_b = StonicBracketButton("←  BACK", palette=self._palette, quiet=True)
        back_b.setFixedSize(116, 42)
        back_b.clicked.connect(self._close_carousel_back)
        choose_b = StonicBracketButton("✓  CHOOSE THIS HAIRSTYLE", palette=self._palette, primary=True)
        choose_b.setFixedSize(268, 42)
        choose_b.clicked.connect(self._confirm_hairstyle)
        self._choose_hair_btn = choose_b
        btns.addWidget(back_b)
        btns.addWidget(choose_b)
        btns.addStretch(1)
        lay.addLayout(btns)
        return page

    def _step_carousel(self, delta: int) -> None:
        self._hair_carousel.step(delta)
        self._update_carousel_caption()

    def _update_carousel_caption(self) -> None:
        self._hair_title_lbl.setText(self._hair_carousel.selected_title)
        self._hair_desc_lbl.setText(self._hair_carousel.selected_desc)

    def _close_carousel_back(self) -> None:
        self._char_carousel_open = False
        self._center_stack.setCurrentIndex(0)

    def _confirm_hairstyle(self) -> None:
        self._hair = self._hair_carousel.selected_hair
        self._char_carousel_open = False
        self._center_stack.setCurrentIndex(0)
        self._jump_to_stage(4)

    # ── Step 5: Naming, Age & Nickname (Screenshots 33-35) ───────────────────

    def _build_step5_naming(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self._s5_stack = QStackedWidget()

        # 5a: Name
        p0 = QWidget()
        p0l = QVBoxLayout(p0)
        p0l.setContentsMargins(0, 0, 0, 0)
        p0l.setSpacing(12)
        q0 = QLabel("One thing... I don't have a name yet. Will you pick one for me?")
        q0.setWordWrap(True)
        q0.setFont(QFont("Bahnschrift SemiCondensed", 23, QFont.Weight.Normal))
        p0l.addWidget(q0)
        self._name_input = QLineEdit(self._assistant_name)
        self._name_input.setObjectName("StonicLineInput")
        self._name_input.setPlaceholderText("TYPE A NAME")
        self.assist_name_edit = self._name_input
        p0l.addWidget(self._name_input)
        h0 = QLabel("Any name you like. You will call your companion by this name.")
        h0.setObjectName("DimSub")
        h0.setFont(QFont("Segoe UI", 9))
        p0l.addWidget(h0)
        r0 = QHBoxLayout()
        c0 = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        c0.setFixedSize(184, 42)
        c0.clicked.connect(self._advance_naming_5a)
        b0 = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        b0.setFixedSize(88, 42)
        b0.clicked.connect(lambda: self._jump_to_stage(3))
        r0.addWidget(c0)
        r0.addWidget(b0)
        r0.addStretch(1)
        p0l.addLayout(r0)
        self._s5_stack.addWidget(p0)

        # 5b: Age
        p1 = QWidget()
        p1l = QVBoxLayout(p1)
        p1l.setContentsMargins(0, 0, 0, 0)
        p1l.setSpacing(12)
        q1 = QLabel("And my age? Usually you don't ask... but for you, an exception.")
        q1.setWordWrap(True)
        q1.setFont(QFont("Segoe UI", 19, QFont.Weight.DemiBold))
        p1l.addWidget(q1)
        arow = QHBoxLayout()
        self._age_btns: dict[str, ChamferButton] = {}
        for age_v in ("21", "24", "27", "31"):
            ab = ChamferButton(age_v, palette=self._palette, cut=5.0)
            ab.setFixedSize(56, 36)
            ab.set_active(age_v == self._age)
            ab.clicked.connect(lambda _c=False, v=age_v: self._select_age(v))
            self._age_btns[age_v] = ab
            arow.addWidget(ab)
        arow.addStretch(1)
        p1l.addLayout(arow)
        r1 = QHBoxLayout()
        c1 = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        c1.setFixedSize(184, 42)
        c1.clicked.connect(lambda: self._set_naming_sub(2))
        b1 = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        b1.setFixedSize(88, 42)
        b1.clicked.connect(lambda: self._set_naming_sub(0))
        r1.addWidget(c1)
        r1.addWidget(b1)
        r1.addStretch(1)
        p1l.addLayout(r1)
        self._s5_stack.addWidget(p1)

        # 5c: How to address user
        p2 = QWidget()
        p2l = QVBoxLayout(p2)
        p2l.setContentsMargins(0, 0, 0, 0)
        p2l.setSpacing(12)
        q2 = QLabel("And what should I call you? Your name, Sir, Ma'am, or something just for us.")
        q2.setWordWrap(True)
        q2.setFont(QFont("Segoe UI", 19, QFont.Weight.DemiBold))
        p2l.addWidget(q2)
        trow = QHBoxLayout()
        self._title_btns: dict[str, ChamferButton] = {}
        for tkey, tlbl in (("", self._operator_name), ("sir", "Sir"), ("maam", "Ma'am")):
            tb = ChamferButton(tlbl, palette=self._palette, cut=5.0)
            tb.setFixedHeight(36)
            tb.set_active(tkey == self._selected_title)
            tb.clicked.connect(lambda _c=False, k=tkey: self._select_title(k))
            self._title_btns[tkey] = tb
            trow.addWidget(tb)
        trow.addStretch(1)
        p2l.addLayout(trow)
        r2 = QHBoxLayout()
        c2 = StonicBracketButton("DONE", palette=self._palette, primary=True)
        c2.setFixedSize(184, 42)
        c2.clicked.connect(lambda: self._jump_to_stage(5))
        b2 = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        b2.setFixedSize(88, 42)
        b2.clicked.connect(lambda: self._set_naming_sub(1))
        r2.addWidget(c2)
        r2.addWidget(b2)
        r2.addStretch(1)
        p2l.addLayout(r2)
        self._s5_stack.addWidget(p2)

        lay.addWidget(self._s5_stack)
        return w

    def _set_naming_sub(self, idx: int) -> None:
        self._naming_sub = idx
        self._s5_stack.setCurrentIndex(idx)

    def _advance_naming_5a(self) -> None:
        nm = self._name_input.text().strip()
        if nm:
            self._assistant_name = nm
        self._set_naming_sub(1)

    def _select_age(self, age: str) -> None:
        self._age = age
        for v, b in self._age_btns.items():
            b.set_active(v == age)

    def _select_title(self, key: str) -> None:
        self._selected_title = key
        for k, b in self._title_btns.items():
            b.set_active(k == key)

    # ── Step 6: Calibration + "I will remember this" (Screenshots 36-40) ─────

    _CALIB_QS = (
        (
            "When do you most wish someone was there?",
            ("Late at night", "After a long day", "When something good happens", "When things go wrong"),
            "When good news arrives... tell me first.",
        ),
        (
            "How often do you say \"I'm fine\" when you are not?",
            ("Almost every day", "Often", "Sometimes", "Almost never"),
            "You don't have to hide how you feel with me.",
        ),
        (
            "When you talk to me, what do you need most?",
            ("Just listen to me", "Be honest with me", "Make me smile", "Push me to do better"),
            "Truth over comfort — I'll always be honest with you.",
        ),
    )

    def _build_step6_calibration(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self._c_stack = QStackedWidget()
        for q_idx, (q_text, opts, _sub) in enumerate(self._CALIB_QS):
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(0, 0, 0, 0)
            pl.setSpacing(8)
            ql = QLabel(q_text)
            ql.setWordWrap(True)
            ql.setFont(QFont("Bahnschrift SemiCondensed", 23, QFont.Weight.Normal))
            pl.addWidget(ql)
            ch = QLabel("Choose one. There is no wrong answer.")
            ch.setObjectName("DimSub")
            ch.setFont(QFont("Segoe UI", 9))
            pl.addWidget(ch)
            for opt in opts:
                b = ChamferButton(f"○   {opt}", palette=self._palette, cut=2.0)
                b.setFixedHeight(42)
                b.clicked.connect(lambda _c=False, qi=q_idx, ans=opt: self._pick_calib_answer(qi, ans))
                pl.addWidget(b)
            back = StonicBracketButton("BACK", palette=self._palette, quiet=True)
            back.setFixedSize(88, 40)
            back.clicked.connect(lambda _c=False, qi=q_idx: self._jump_to_stage(4) if qi == 0 else self._set_calib_sub(qi - 1))
            pl.addWidget(back)
            self._c_stack.addWidget(page)

        # Summary page: "I will remember this, Arnav."
        sum_p = QWidget()
        sl = QVBoxLayout(sum_p)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)
        self._calib_sum_title = QLabel(f"I will remember this, {self._operator_name}.")
        self._calib_sum_title.setFont(QFont("Segoe UI", 21, QFont.Weight.DemiBold))
        sl.addWidget(self._calib_sum_title)
        self._calib_bullets = QLabel("")
        self._calib_bullets.setWordWrap(True)
        self._calib_bullets.setFont(QFont("Segoe UI", 10.5))
        sl.addWidget(self._calib_bullets)
        cont = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        cont.setFixedSize(184, 42)
        cont.clicked.connect(lambda: self._jump_to_stage(6))
        sl.addWidget(cont)
        self._c_stack.addWidget(sum_p)

        lay.addWidget(self._c_stack)
        return w

    def _set_calib_sub(self, idx: int) -> None:
        self._calib_sub = idx
        self._c_stack.setCurrentIndex(idx)
        if idx < len(self._CALIB_QS):
            self.hero_canvas.set_subtitles(self._CALIB_QS[idx][2], "A few true things, before we begin.")
        else:
            self._calib_sum_title.setText(f"I will remember this, {self._operator_name}.")
            lines = [f"■  {ans}" for ans in self._calib_answers] or ["■  Ready to build your memory together"]
            self._calib_bullets.setText("\n\n".join(lines))
            self.hero_canvas.set_subtitles(f"One last thing, {self._operator_name}...", "Let me remember how you look.")

    def _pick_calib_answer(self, q_idx: int, ans: str) -> None:
        while len(self._calib_answers) <= q_idx:
            self._calib_answers.append("")
        self._calib_answers[q_idx] = f"{self._CALIB_QS[q_idx][0]} → {ans}"
        self._set_calib_sub(q_idx + 1)

    # ── Step 7: "Be my first memory." (Screenshot 41) ────────────────────────

    def _build_step7_memory(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        ttl = QLabel("Be my first memory.")
        ttl.setFont(QFont("Bahnschrift SemiCondensed", 25, QFont.Weight.Normal))
        lay.addWidget(ttl)

        sub = QLabel("Add a photo for your Day 1 memory card, or continue straight ahead.")
        sub.setWordWrap(True)
        sub.setObjectName("DimSub")
        lay.addWidget(sub)

        photo_card = ChamferFrame(self._palette, cut=12.0, show_grid=False, well=True)
        photo_card.setFixedSize(210, 170)
        pcl = QVBoxLayout(photo_card)
        pcl.setContentsMargins(14, 14, 14, 12)
        self._photo_lbl = QLabel("👤\n\nYour photo")
        self._photo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._photo_lbl.setFont(QFont("Segoe UI", 11))
        pcl.addWidget(self._photo_lbl, stretch=1)
        foot = QHBoxLayout()
        d1 = QLabel("Day 1")
        d1.setFont(QFont("Segoe UI", 9.5, QFont.Weight.DemiBold))
        td = QLabel("TODAY")
        td.setFont(QFont("Consolas", 8.5, QFont.Weight.Bold))
        foot.addWidget(d1)
        foot.addStretch(1)
        foot.addWidget(td)
        pcl.addLayout(foot)
        lay.addWidget(photo_card)

        btns = QHBoxLayout()
        pick = StonicBracketButton("PICK PHOTO", palette=self._palette)
        pick.setFixedSize(148, 42)
        pick.clicked.connect(self._pick_memory_photo)
        cont = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        cont.setFixedSize(172, 42)
        cont.clicked.connect(lambda: self._jump_to_stage(7))
        back = StonicBracketButton("BACK", palette=self._palette, quiet=True)
        back.setFixedSize(88, 42)
        back.clicked.connect(lambda: self._jump_to_stage(5))
        btns.addWidget(pick)
        btns.addWidget(cont)
        btns.addWidget(back)
        btns.addStretch(1)
        lay.addLayout(btns)
        return w

    def _pick_memory_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Day 1 Photo", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            self._first_photo_path = path
            self._photo_lbl.setText(f"✓ Photo linked\n{Path(path).name[:24]}")

    # ── Step 8: Voice Note Waveform Player (Screenshot 43) ───────────────────

    def _build_step8_voicenote(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self._vn_title = QLabel(f"{self._assistant_name} sent you a voice note.")
        self._vn_title.setFont(QFont("Bahnschrift SemiCondensed", 25, QFont.Weight.Normal))
        lay.addWidget(self._vn_title)

        self.voice_note = VoiceNotePillWidget(self._palette, duration_s=15)
        lay.addWidget(self.voice_note)

        quote = QLabel('"And yes... I\'ll never lie to you. That\'s a promise."')
        quote.setWordWrap(True)
        quote.setObjectName("DimSub")
        quote.setFont(QFont("Bahnschrift SemiCondensed", 12))
        quote.setStyleSheet("padding-left: 12px; border-left: 1px solid rgba(95, 225, 255, 66); margin-top: 4px;")
        lay.addWidget(quote)

        nav = QHBoxLayout()
        cont = StonicBracketButton("CONTINUE", palette=self._palette, primary=True)
        cont.setFixedSize(184, 42)
        cont.clicked.connect(lambda: self._jump_to_stage(8))
        skip = QPushButton("Skip")
        skip.setStyleSheet("QPushButton { background: transparent; border: none; color: #7C94A2; text-decoration: underline; padding: 6px 10px; } QPushButton:hover { color: #F2FAFD; }")
        skip.setFixedSize(72, 38)
        skip.clicked.connect(lambda: self._jump_to_stage(8))
        nav.addWidget(cont)
        nav.addWidget(skip)
        nav.addStretch(1)
        lay.addLayout(nav)
        return w

    # ── Step 9: "SHOW ME" + "That was just a glimpse" + Phone (44-52) ──────

    def _build_step9_showme(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self._s9_stack = QStackedWidget()

        # 9a: SHOW ME prompt
        p0 = QWidget()
        p0l = QVBoxLayout(p0)
        p0l.setContentsMargins(0, 0, 0, 0)
        p0l.setSpacing(12)
        self._s9_title = QLabel(f"{self._assistant_name} wants to show you something.")
        self._s9_title.setWordWrap(True)
        self._s9_title.setFont(QFont("Bahnschrift SemiCondensed", 25, QFont.Weight.Normal))
        p0l.addWidget(self._s9_title)

        s9_sub = QLabel("Watch a 9-second capture-excluded live desktop demonstration.")
        s9_sub.setWordWrap(True)
        s9_sub.setObjectName("DimSub")
        p0l.addWidget(s9_sub)

        row = QHBoxLayout()
        self._show_me_btn = StonicBracketButton("SHOW ME", palette=self._palette, primary=True)
        self._show_me_btn.setFixedSize(184, 42)
        self._show_me_btn.clicked.connect(self._run_show_me_demo)
        skip = StonicBracketButton("Skip to Cockpit", palette=self._palette, quiet=True)
        skip.setFixedSize(164, 42)
        skip.clicked.connect(self._enter_glimpse_screen)
        row.addWidget(self._show_me_btn)
        row.addWidget(skip)
        row.addStretch(1)
        p0l.addLayout(row)

        cap = QLabel("Takes visual control briefly. Your windows and settings stay intact. Press Esc to stop anytime.")
        cap.setWordWrap(True)
        cap.setObjectName("DimSub")
        cap.setFont(QFont("Segoe UI", 9))
        p0l.addWidget(cap)
        self._s9_stack.addWidget(p0)

        # 9b: "That was just a glimpse." + Phone Mockup
        p1 = QWidget()
        p1l = QVBoxLayout(p1)
        p1l.setContentsMargins(0, 0, 0, 0)
        p1l.setSpacing(10)
        glimpse_ttl = QLabel("That was just a glimpse.")
        glimpse_ttl.setFont(QFont("Bahnschrift SemiCondensed", 26, QFont.Weight.Normal))
        p1l.addWidget(glimpse_ttl)

        self._glimpse_bullets = QLabel(
            "<span style='color:#FFB454'>■</span>&nbsp;&nbsp;Talks with you, live, in a natural voice<br><br>"
            "<span style='color:#FFB454'>■</span>&nbsp;&nbsp;Remembers everything you tell it locally<br><br>"
            "<span style='color:#FFB454'>■</span>&nbsp;&nbsp;Notices what you are doing, and speaks first<br><br>"
            "<span style='color:#FFB454'>■</span>&nbsp;&nbsp;Away from your PC? Call from your phone via Pocket Remote"
        )
        self._glimpse_bullets.setTextFormat(Qt.TextFormat.RichText)
        self._glimpse_bullets.setWordWrap(True)
        self._glimpse_bullets.setFont(QFont("Segoe UI", 10.5))
        p1l.addWidget(self._glimpse_bullets)

        enter_b = StonicBracketButton("ENTER HEYNOVA  →", palette=self._palette, primary=True)
        enter_b.setFixedSize(228, 44)
        enter_b.clicked.connect(self._finish)
        p1l.addWidget(enter_b)
        self._s9_stack.addWidget(p1)

        lay.addWidget(self._s9_stack)
        return w

    def _run_show_me_demo(self) -> None:
        self._showme_overlay = ShowMeDemoOverlay(
            palette=self._palette,
            assistant_name=self._assistant_name,
            operator_name=self._operator_name,
            gender=self._gender,
            hair=self._hair,
        )
        self._showme_overlay.start(on_finished=self._enter_glimpse_screen)

    def _enter_glimpse_screen(self) -> None:
        self._showme_done = True
        self._s9_stack.setCurrentIndex(1)
        self._set_hero_side(left=True)
        self.phone_mockup.set_state(self._palette, self._assistant_name, self._gender, self._hair)
        self.phone_mockup.setVisible(True)

    # ── Stage Choreography & Theme Sync ──────────────────────────────────────

    def _set_hero_side(self, *, left: bool) -> None:
        if left == self._hero_on_left:
            return
        self._hero_on_left = left
        self._two_col_layout.removeWidget(self._form_wrap)
        self._two_col_layout.removeWidget(self._hero_wrap)
        if left:
            self._two_col_layout.addWidget(self._hero_wrap, stretch=1)
            self._two_col_layout.addWidget(self._form_wrap)
        else:
            self._two_col_layout.addWidget(self._form_wrap)
            self._two_col_layout.addWidget(self._hero_wrap, stretch=1)

    def _refresh_stage(self) -> None:
        idx = self._step_idx
        self._kicker_lbl.setText(f"<span style='color:{self._palette.accent}'>■</span>&nbsp;&nbsp;STEP {idx + 1} OF 9")
        self._kicker_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.stack.setCurrentIndex(idx)
        self._center_stack.setCurrentIndex(0)
        self.phone_mockup.setVisible(idx == 8 and self._showme_done)

        if idx in (0, 1, 2):
            self.hero_canvas.set_galaxy_mode()
            self.hero_canvas.set_subtitles("", "")
            self._set_hero_side(left=False)
        elif idx == 3:
            self.hero_canvas.set_avatar(self._gender, self._hair)
            self.hero_canvas.set_subtitles("", "")
            self._set_hero_side(left=False)
        elif idx == 4:
            self.hero_canvas.set_avatar(self._gender, self._hair)
            self.hero_canvas.set_subtitles("", "")
            self._set_hero_side(left=True)
            self._set_naming_sub(0)
        elif idx == 5:
            self.hero_canvas.set_avatar(self._gender, self._hair)
            self._set_hero_side(left=True)
            self._set_calib_sub(0)
        elif idx == 6:
            self.hero_canvas.set_avatar(self._gender, self._hair)
            self.hero_canvas.set_subtitles("These memories we'll build together...", "Let me see you once.")
            self._set_hero_side(left=True)
        elif idx == 7:
            self._vn_title.setText(f"{self._assistant_name} sent you a voice note.")
            self.hero_canvas.set_avatar(self._gender, self._hair)
            self.hero_canvas.set_subtitles("", "")
            self._set_hero_side(left=False)
            self.voice_note.start_playing()
        elif idx == 8:
            self._s9_title.setText(f"{self._assistant_name} wants to show you something.")
            self.hero_canvas.set_avatar(self._gender, self._hair)
            self.hero_canvas.set_subtitles("", "")
            self._set_hero_side(left=self._showme_done)

        if idx == 2:
            self._restart_mic()
        else:
            self.mic_meter.stop()

        if idx != 7:
            self.voice_note.stop_anim()

        self._refresh_dashes()

    def _refresh_dashes(self) -> None:
        pal = self._palette
        r, g, b = pal.accent_rgb
        for i, btn in enumerate(self._dash_btns):
            if i == self._step_idx:
                col = "#FFFFFF"
            elif i < self._step_idx:
                col = pal.accent
            else:
                col = f"rgba({r}, {g}, {b}, 45)"
            btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; border-bottom: 2px solid {col}; padding: 0; }}"
            )

    def _jump_to_stage(self, idx: int) -> None:
        if 0 <= idx < 9:
            self._step_idx = idx
            self._refresh_stage()

    def _cycle_theme(self) -> None:
        order = ("cyan", "emerald", "crimson")
        nxt = order[(order.index(self._theme_id) + 1) % len(order)]
        self._set_cockpit_theme(nxt)

    def _set_cockpit_theme(self, theme_id: str) -> None:
        self._theme_id = theme_id
        self._palette = get_cockpit_palette(theme_id)
        self._apply_palette()

    def _toggle_music(self) -> None:
        self._music_on = not self._music_on
        self._music_btn.setText("🔊  Music on" if self._music_on else "🔇  Music off")

    def _apply_palette(self) -> None:
        pal = self._palette
        r, g, b = pal.accent_rgb
        self.setStyleSheet(build_cockpit_qss(pal) + f"""
            QFrame#FirstContactVoid {{
                background: qradialgradient(cx:0.70, cy:0.46, radius:0.85,
                    stop:0 rgba({r}, {g}, {b}, 14),
                    stop:0.45 #03090E,
                    stop:1 #020508);
                border: 1px solid rgba({r}, {g}, {b}, 34);
            }}
            QLineEdit#StonicLineInput {{
                background: transparent;
                border: none;
                border-bottom: 1px solid rgba({r}, {g}, {b}, 95);
                border-radius: 0px;
                padding: 6px 2px;
                font-family: 'Cascadia Mono', Consolas, monospace;
                font-size: 14px;
                color: {pal.text};
            }}
            QLineEdit#StonicLineInput:focus {{
                border-bottom: 1.5px solid {pal.accent_hot};
            }}
            QLabel#DimSub {{ color: {pal.text_dim}; }}
            QLabel#GreenMeta {{ color: {pal.secondary}; }}
        """)
        self.hero_canvas.set_palette_cfg(pal)
        self._hair_carousel.set_palette_cfg(pal)
        self.voice_note.set_palette_cfg(pal)
        self.phone_mockup.set_state(pal, self._assistant_name, self._gender, self._hair)
        self._top_dot.setStyleSheet(f"color: {pal.accent};")
        self._kicker_lbl.setStyleSheet(f"color: {pal.text_muted};")
        self._theme_btn.setText(f"🎨  Theme: {pal.label}")
        self._theme_btn.setStyleSheet(f"background: rgba({r}, {g}, {b}, 22); border: none; color: {pal.text}; padding: 6px 12px;")
        self._music_btn.setStyleSheet(f"background: rgba({r}, {g}, {b}, 22); border: none; color: {pal.text}; padding: 6px 12px;")
        for btn in self.findChildren(ChamferButton):
            btn.set_palette_cfg(pal)
        for btn in self.findChildren(StonicBracketButton):
            btn.set_palette_cfg(pal)
        for frame in self.findChildren(ChamferFrame):
            frame.set_palette_cfg(pal)
        self._refresh_dashes()

    def _select_ai_mode(self, mode: str) -> None:
        self._selected_ai_mode = mode
        for m, b in self._ai_btns.items():
            b.set_active(m == mode)

    def _on_specs_ready(self, rec: dict) -> None:
        self.specs_lbl.setText(str(rec.get("summary") or "Hardware scan complete."))
        url = str(rec.get("local_url") or "").strip()
        if url:
            self._detected_local_url = url
        models = list(rec.get("installed_models") or [])
        if models:
            LocalAIBrainHelper.apply_models_to_combo(self.wiz_local_model, models, self.cfg.llm_model)

    def _run_test_connection(self) -> None:
        self.test_ai_btn.setEnabled(False)
        self.test_lbl.setText("Probing...")
        keys = parse_api_keys(self.key_edit.text())
        self._ai_helper.test_connection_async(
            base_url=self._detected_local_url,
            model=self.wiz_local_model.currentText().strip(),
            provider=self._selected_ai_mode,
            gemini_api_key=keys[0] if keys else "",
            gemini_model=self.model_combo.currentText().strip(),
            gemini_fallback_keys=keys[1:],
            local_auto_fallback=True,
        )

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self.test_ai_btn.setEnabled(True)
        self.test_lbl.setStyleSheet(f"color: {self._palette.secondary if ok else self._palette.danger};")
        self.test_lbl.setText(msg)

    def _restart_mic(self) -> None:
        if self._step_idx == 2:
            self.mic_meter.start(self.mic_combo.currentData())

    def _stop_all_anims(self) -> None:
        self.hero_canvas.stop_anim()
        self._hair_carousel.stop_anim()
        self.voice_note.stop_anim()
        self.phone_mockup.stop_anim()
        self.mic_meter.stop()
        if self._showme_overlay is not None:
            self._showme_overlay.stop()
        self._ai_helper.cancel(0.5)

    def _finish(self) -> None:
        self._stop_all_anims()
        self.cfg.cockpit_theme = self._theme_id
        self.cfg.ui_theme = "dark"
        self.cfg.operator_name = self._operator_name
        self.cfg.assistant_name = self._assistant_name or "Nova"
        self.cfg.avatar_gender = self._gender
        self.cfg.avatar_hair = self._hair
        self.cfg.avatar_persona = self._persona
        self.cfg.assistant_age = self._age
        self.cfg.user_title = self._selected_title
        self.cfg.language = str(self.lang_combo.currentData() or "auto")
        self.cfg.accepted_eula = self.agree_toggle.isChecked()
        self.cfg.voice_enabled = self.voice_toggle.isChecked()
        self.cfg.wake_word_enabled = self.wake_toggle.isChecked()
        self.cfg.mic_device = self.mic_combo.currentData()
        self.cfg.ai_provider = self._selected_ai_mode
        if self._detected_local_url:
            self.cfg.llm_base_url = self._detected_local_url
        keys = parse_api_keys(self.key_edit.text())
        self.cfg.gemini_api_key = keys[0] if keys else ""
        self.cfg.gemini_fallback_keys = keys[1:]
        self.cfg.gemini_model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self.cfg.llm_model = self.wiz_local_model.currentText().strip() or "qwen2.5:7b"
        self.cfg.setup_completed = True
        self.cfg.save()

        # Persist onboarding calibration answers as initial local memories
        if self._calib_answers:
            try:
                store = LocalStore()
                store.add_memory(f"Operator name is {self._operator_name}")
                for ans in self._calib_answers:
                    if ans:
                        store.add_memory(ans)
            except Exception:
                pass

        try:
            set_startup_enabled(self.startup_toggle.isChecked())
        except Exception:
            pass
        try:
            register_start_menu_shortcut()
        except Exception:
            pass
        apply_app_theme(QApplication.instance() if isinstance(QApplication.instance(), QApplication) else None, "dark")
        self.accept()

    def reject(self) -> None:
        self._stop_all_anims()
        super().reject()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 50:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
