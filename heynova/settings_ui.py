"""Apple/Obsidian-clean categorized Preferences and System Check dialogs for HeyNova."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from heynova import browser_cdp
from heynova.audio import list_input_devices
from heynova.config import APP_VERSION, HeyNovaConfig, SUPPORTED_LANGUAGES, get_data_dir
from heynova.hotkeys import HotkeyManager
from heynova.llm import (
    LocalLLM,
    detect_local_ai_summary,
    parse_api_keys,
)
from heynova.mcp_client import McpClientManager
from heynova.setup_wizard import IOSToggle, LiveMicMeter, LocalAIBrainHelper, NovaMascotPill
from heynova.startup import is_startup_enabled, set_startup_enabled
from heynova.stt import LocalSTT
from heynova.theme import (
    InlineToast,
    apply_app_theme,
    apply_dialog_theme,
    get_theme_tokens,
    make_card,
)
from heynova.tray import _load_tray_icon  # noqa: F401
from heynova.updater import UpdateDialog, check_for_updates
from heynova.vad import download_silero_vad, find_silero_vad_path
from heynova.voice import VoicePlayer


def _make_form_card(title: str, subtitle: str = "") -> tuple[QFrame, QFormLayout]:
    card, outer = make_card(title, subtitle)
    form = QFormLayout()
    form.setSpacing(9)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    outer.addLayout(form)
    return card, form


def _make_secret_row(edit: QLineEdit) -> QHBoxLayout:
    """Pair a masked QLineEdit with a clean Show/Hide toggle button."""
    row = QHBoxLayout()
    row.setSpacing(6)
    vis_btn = QPushButton("Show")
    vis_btn.setCheckable(True)
    vis_btn.setObjectName("SoftBtn")
    vis_btn.toggled.connect(
        lambda on: (
            edit.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password),
            vis_btn.setText("Hide" if on else "Show"),
        )
    )
    row.addWidget(edit, stretch=1)
    row.addWidget(vis_btn)
    return row


class SettingsDialog(QDialog):
    """Categorized Preferences Studio matching HeyNova's Light & Dark themes."""

    _CATEGORIES = (
        ("Voice & Audio", "🎙"),
        ("AI Brain", "◈"),
        ("Appearance & Notch", "◐"),
        ("Connectors & Remote", "🔌"),
        ("Shortcuts & Tour", "⌘"),
    )

    def __init__(
        self,
        cfg: HeyNovaConfig,
        on_saved=None,
        parent=None,
        mcp_mgr: McpClientManager | None = None,
        pocket_cb=None,
        pocket_running: bool = False,
        pocket_url: str = "",
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.on_saved = on_saved
        self.mcp_mgr = mcp_mgr or McpClientManager(cfg.mcp_servers)
        self._pocket_cb = pocket_cb
        self._pocket_running = pocket_running
        self._pocket_url = pocket_url
        self._initial_theme = cfg.ui_theme
        self._selected_theme = cfg.ui_theme or "system"
        self._selected_shape = cfg.notch_shape or "notch"
        self._reset_pos_pending = False
        self._mic_testing = False

        self.setWindowTitle("HeyNova Preferences")
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            target_w = min(820, max(620, avail.width() - 48))
            target_h = min(650, int(avail.height() * 0.85))
            self.resize(target_w, target_h)
            self.move(
                avail.x() + (avail.width() - target_w) // 2,
                avail.y() + max(12, (avail.height() - target_h) // 2),
            )
        else:
            self.resize(800, 640)
        apply_dialog_theme(self, self._selected_theme)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(20, 16, 20, 16)
        outer_layout.setSpacing(12)

        # Top header
        top = QHBoxLayout()
        top.setSpacing(12)
        self._mascot = NovaMascotPill(
            notch_color=cfg.notch_color,
            eye_color=cfg.eye_color,
            shape=cfg.notch_shape,
        )
        top.addWidget(self._mascot)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("HeyNova Preferences")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("Customize your voice, AI brain, desktop theme, and Dynamic Notch.")
        subtitle.setObjectName("HeaderSub")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        top.addLayout(title_col, stretch=1)
        outer_layout.addLayout(top)

        # Body: Sidebar + Stacked Pages
        body_row = QHBoxLayout()
        body_row.setSpacing(14)

        sidebar = QFrame()
        sidebar.setObjectName("SidebarRail")
        sidebar.setFixedWidth(196)
        sb_l = QVBoxLayout(sidebar)
        sb_l.setContentsMargins(10, 12, 10, 12)
        sb_l.setSpacing(4)

        sb_hdr = QLabel("PREFERENCES")
        sb_hdr.setObjectName("SectionTitle")
        sb_hdr.setContentsMargins(6, 0, 6, 4)
        sb_l.addWidget(sb_hdr)

        self._nav_btns: list[QPushButton] = []
        for idx, (lbl, ico) in enumerate(self._CATEGORIES):
            b = QPushButton(f"{ico}  {lbl}")
            b.setObjectName("NavBtn")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=idx: self._switch_page(i))
            self._nav_btns.append(b)
            sb_l.addWidget(b)

        sb_l.addStretch(1)

        ver_badge = QLabel(f"HeyNova v{APP_VERSION}")
        ver_badge.setObjectName("BadgeChip")
        ver_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sb_l.addWidget(ver_badge)
        body_row.addWidget(sidebar)

        self.stack = QStackedWidget()
        body_row.addWidget(self.stack, stretch=1)
        outer_layout.addLayout(body_row, stretch=1)

        self._build_voice_page()
        self._build_ai_page()
        self._build_appearance_page()
        self._build_connectors_page()
        self._build_shortcuts_page()

        # Footer
        btns = QHBoxLayout()
        btns.setSpacing(8)
        wizard_btn = QPushButton("Welcome Tour...")
        wizard_btn.clicked.connect(self._run_wizard)
        self.toast = InlineToast()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Changes")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save)

        btns.addWidget(wizard_btn)
        btns.addStretch(1)
        btns.addWidget(self.toast)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        outer_layout.addLayout(btns)

        self._switch_page(0)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        inner.setStyleSheet("background: transparent;")
        scroll.setWidget(inner)
        return scroll

    # ── Page 0: Voice & Audio ──────────────────────────────────────────────────

    def _build_voice_page(self) -> None:
        cfg = self.cfg
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(2, 2, 6, 4)
        col.setSpacing(10)

        audio_card, a_form = _make_form_card("Microphone & Speech", "Configure audio input, dictation cleanup, and language.")

        mic_row = QHBoxLayout()
        mic_row.setSpacing(6)
        self.mic_combo = QComboBox()
        self.mic_combo.addItem("System Default", None)
        for idx, name in list_input_devices():
            self.mic_combo.addItem(name, idx)
        if cfg.mic_device is not None:
            pos = self.mic_combo.findData(cfg.mic_device)
            if pos >= 0:
                self.mic_combo.setCurrentIndex(pos)
        self.mic_test_btn = QPushButton("Test Mic")
        self.mic_test_btn.setObjectName("SoftBtn")
        self.mic_test_btn.clicked.connect(self._toggle_mic_test)
        mic_row.addWidget(self.mic_combo, stretch=1)
        mic_row.addWidget(self.mic_test_btn)
        a_form.addRow("Microphone:", mic_row)

        self.mic_meter = LiveMicMeter()
        self.mic_meter.setVisible(False)
        a_form.addRow("", self.mic_meter)

        self.stt_combo = QComboBox()
        self.stt_combo.addItem("Gemini Audio (Ultra-Lightweight, Fast)", "gemini")
        self.stt_combo.addItem("Local Parakeet 0.6B (Offline, Heavy RAM)", "local")
        pos_stt = self.stt_combo.findData(cfg.stt_mode)
        if pos_stt >= 0:
            self.stt_combo.setCurrentIndex(pos_stt)
        a_form.addRow("Speech Engine:", self.stt_combo)

        self.dict_combo = QComboBox()
        for mode in ("exact", "clean", "polished"):
            self.dict_combo.addItem(mode.title(), mode)
        self.dict_combo.setCurrentIndex(max(0, self.dict_combo.findData(cfg.dictation_mode)))
        a_form.addRow("Dictation Mode:", self.dict_combo)

        self.title_combo = QComboBox()
        self.title_combo.addItem("None", "")
        self.title_combo.addItem("Sir", "sir")
        self.title_combo.addItem("Ma'am", "maam")
        pos_t = self.title_combo.findData(cfg.user_title)
        if pos_t >= 0:
            self.title_combo.setCurrentIndex(pos_t)
        a_form.addRow("Address Me As:", self.title_combo)

        self.lang_combo = QComboBox()
        for code, label in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(label, code)
        pos_lang = self.lang_combo.findData(cfg.language)
        if pos_lang >= 0:
            self.lang_combo.setCurrentIndex(pos_lang)
        a_form.addRow("Language:", self.lang_combo)

        ng_row = QHBoxLayout()
        self.noise_gate_slider = QSlider(Qt.Orientation.Horizontal)
        self.noise_gate_slider.setRange(1, 30)
        self.noise_gate_slider.setValue(min(30, max(1, int(cfg.noise_gate * 1000))))
        self.ng_val_lbl = QLabel(f"{self.noise_gate_slider.value()}")
        self.ng_val_lbl.setMinimumWidth(30)
        self.noise_gate_slider.valueChanged.connect(lambda v: self.ng_val_lbl.setText(str(v)))
        ng_row.addWidget(self.noise_gate_slider, stretch=1)
        ng_row.addWidget(self.ng_val_lbl)
        a_form.addRow("Noise Gate:", ng_row)

        sil_row = QHBoxLayout()
        self.silence_slider = QSlider(Qt.Orientation.Horizontal)
        self.silence_slider.setRange(350, 1500)
        self.silence_slider.setValue(int(cfg.silence_ms))
        self.sil_val_lbl = QLabel(f"{self.silence_slider.value()} ms")
        self.sil_val_lbl.setMinimumWidth(56)
        self.silence_slider.valueChanged.connect(lambda v: self.sil_val_lbl.setText(f"{v} ms"))
        sil_row.addWidget(self.silence_slider, stretch=1)
        sil_row.addWidget(self.sil_val_lbl)
        a_form.addRow("Silence Cutoff:", sil_row)
        col.addWidget(audio_card)

        beh_card, b_form = _make_form_card("Voice & Activation Behavior")
        self.high_pass_tog = IOSToggle(cfg.high_pass_filter)
        self.voice_tog = IOSToggle(cfg.voice_enabled)
        self.wake_tog = IOSToggle(cfg.wake_word_enabled)
        self.followup_tog = IOSToggle(cfg.auto_follow_up)
        self.startup_tog = IOSToggle(is_startup_enabled())

        for label_txt, tog in (
            ("Filter background hum:", self.high_pass_tog),
            ("Speak replies aloud:", self.voice_tog),
            ("Listen for 'Hey Nova':", self.wake_tog),
            ("Auto follow-up conversation:", self.followup_tog),
            ("Start with Windows:", self.startup_tog),
        ):
            r = QHBoxLayout()
            r.addStretch()
            r.addWidget(tog)
            b_form.addRow(label_txt, r)
        col.addWidget(beh_card)
        col.addStretch(1)
        self.stack.addWidget(self._wrap_scroll(inner))

    # ── Page 1: AI Brain ───────────────────────────────────────────────────────

    def _build_ai_page(self) -> None:
        cfg = self.cfg
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(2, 2, 6, 4)
        col.setSpacing(10)

        ai_card, ai_form = _make_form_card("AI Brain (Zero-Limit Hybrid & Local)")

        self.hw_info_lbl = QLabel("Checking PC specs & local AI...")
        self.hw_info_lbl.setWordWrap(True)
        self.hw_info_lbl.setObjectName("BadgeChip")
        ai_form.addRow("PC Specs:", self.hw_info_lbl)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Hybrid Auto Router (Gemini + BYOK + Local Fallback)", "auto")
        self.provider_combo.addItem("Google Gemini API", "gemini")
        self.provider_combo.addItem("OpenAI ChatGPT API", "openai")
        self.provider_combo.addItem("Anthropic Claude API (Extended Thinking)", "claude")
        self.provider_combo.addItem("DeepSeek Thinking API (deepseek-reasoner)", "deepseek")
        self.provider_combo.addItem("xAI Grok API", "grok")
        self.provider_combo.addItem("Mistral Le Chat API", "mistral")
        self.provider_combo.addItem("Perplexity Sonar (Live Cited Web)", "perplexity")
        self.provider_combo.addItem("Local Unlimited (Ollama / llama-server — No Key)", "local")
        pos_prov = self.provider_combo.findData(cfg.ai_provider)
        self.provider_combo.setCurrentIndex(pos_prov if pos_prov >= 0 else 0)
        ai_form.addRow("AI Mode:", self.provider_combo)

        self.effort_combo = QComboBox()
        self.effort_combo.addItem("Standard (Fast Balanced)", "standard")
        self.effort_combo.addItem("High (Adaptive Reasoning)", "high")
        self.effort_combo.addItem("Deep Think (Extended Chain-of-Thought)", "deep")
        pos_eff = self.effort_combo.findData(getattr(cfg, "reasoning_effort", "standard"))
        self.effort_combo.setCurrentIndex(pos_eff if pos_eff >= 0 else 0)
        ai_form.addRow("Reasoning Effort:", self.effort_combo)

        self.work_mode_combo = QComboBox()
        self.work_mode_combo.addItem("Assistant (Everyday Copilot)", "assistant")
        self.work_mode_combo.addItem("Work (Docs, Mail & Office Strategy)", "work")
        self.work_mode_combo.addItem("Code (Cursor/Claude Code Architecture)", "code")
        self.work_mode_combo.addItem("Autopilot (Proactive Multi-Step Agent)", "autopilot")
        pos_wm = self.work_mode_combo.findData(getattr(cfg, "active_work_mode", "assistant"))
        self.work_mode_combo.setCurrentIndex(pos_wm if pos_wm >= 0 else 0)
        ai_form.addRow("Workspace Mode:", self.work_mode_combo)

        self.gemini_key_edit = QLineEdit(cfg.gemini_api_key)
        self.gemini_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.gemini_key_edit.setPlaceholderText("Primary key (AIza... or GEMINI_API_KEY env var)")
        ai_form.addRow("Gemini API Key:", _make_secret_row(self.gemini_key_edit))

        self.backup_keys_edit = QLineEdit(", ".join(cfg.gemini_fallback_keys))
        self.backup_keys_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.backup_keys_edit.setPlaceholderText("Optional comma-separated backup keys (auto-rotated on 429)")
        ai_form.addRow("Backup Keys:", _make_secret_row(self.backup_keys_edit))

        self.gemini_model_combo = QComboBox()
        self.gemini_model_combo.setEditable(True)
        for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash"):
            self.gemini_model_combo.addItem(m)
        self.gemini_model_combo.setCurrentText(cfg.gemini_model or "gemini-3.5-flash-lite")
        ai_form.addRow("Gemini Model:", self.gemini_model_combo)

        local_url_row = QHBoxLayout()
        local_url_row.setSpacing(6)
        self.llm_edit = QLineEdit(cfg.llm_base_url or "http://127.0.0.1:11434/v1")
        self.llm_edit.setPlaceholderText("http://127.0.0.1:11434/v1 (Ollama) or :8080/v1")
        detect_btn = QPushButton("Auto-Detect")
        detect_btn.setObjectName("SoftBtn")
        detect_btn.clicked.connect(self._detect_local_ai)
        local_url_row.addWidget(self.llm_edit, stretch=1)
        local_url_row.addWidget(detect_btn)
        ai_form.addRow("Local AI URL:", local_url_row)

        self.local_model_combo = QComboBox()
        self.local_model_combo.setEditable(True)
        for lm in ("qwen2.5:1.5b", "llama3.2:3b", "qwen2.5:0.5b", "qwen2.5:7b", "llama3.1:8b", "mistral", "local-model"):
            self.local_model_combo.addItem(lm)
        if cfg.llm_model:
            self.local_model_combo.setCurrentText(cfg.llm_model)
        ai_form.addRow("Local Model:", self.local_model_combo)

        self.local_fallback_tog = IOSToggle(cfg.local_auto_fallback)
        self.stt_fallback_tog = IOSToggle(cfg.stt_auto_fallback)
        for label_txt, tog in (
            ("Auto-fallback AI to Local on limit:", self.local_fallback_tog),
            ("Auto-fallback Speech to Local ONNX:", self.stt_fallback_tog),
        ):
            r = QHBoxLayout()
            r.addStretch()
            r.addWidget(tog)
            ai_form.addRow(label_txt, r)

        self.install_progress = QProgressBar()
        self.install_progress.setFixedHeight(7)
        self.install_progress.setTextVisible(False)
        self.install_progress.setRange(0, 100)
        self.install_progress.setVisible(False)
        ai_form.addRow(self.install_progress)

        self.test_result_label = QLabel("")
        self.test_result_label.setWordWrap(True)
        self.test_ai_btn = QPushButton("Test AI")
        self.test_ai_btn.setObjectName("SoftBtn")
        self.test_ai_btn.clicked.connect(self._test_gemini_key)
        self.ollama_install_btn = QPushButton("Install Local AI")
        self.ollama_install_btn.setObjectName("SoftBtn")
        self.ollama_install_btn.clicked.connect(self._install_local_ai)
        test_row = QHBoxLayout()
        test_row.setSpacing(6)
        test_row.addWidget(self.test_ai_btn)
        test_row.addWidget(self.ollama_install_btn)
        test_row.addWidget(self.test_result_label, stretch=1)
        ai_form.addRow("Connection:", test_row)

        col.addWidget(ai_card)

        byok_card, byok_form = _make_form_card(
            "Multi-Model BYOK Keys (Optional)",
            "Plug in your own keys for OpenAI ChatGPT, Anthropic Claude, DeepSeek, xAI Grok, Mistral, or Perplexity Sonar.",
        )
        self.openai_key_edit = QLineEdit(cfg.openai_api_key)
        self.openai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.openai_key_edit.setPlaceholderText("sk-... (OpenAI ChatGPT)")
        byok_form.addRow("OpenAI Key:", _make_secret_row(self.openai_key_edit))

        self.claude_key_edit = QLineEdit(getattr(cfg, "anthropic_api_key", ""))
        self.claude_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.claude_key_edit.setPlaceholderText("sk-ant-... (Anthropic Claude)")
        byok_form.addRow("Claude Key:", _make_secret_row(self.claude_key_edit))

        self.deepseek_key_edit = QLineEdit(getattr(cfg, "deepseek_api_key", ""))
        self.deepseek_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.deepseek_key_edit.setPlaceholderText("sk-... (DeepSeek R1 / V3)")
        byok_form.addRow("DeepSeek Key:", _make_secret_row(self.deepseek_key_edit))

        self.grok_key_edit = QLineEdit(getattr(cfg, "grok_api_key", ""))
        self.grok_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.grok_key_edit.setPlaceholderText("xai-... (xAI Grok)")
        byok_form.addRow("xAI Grok Key:", _make_secret_row(self.grok_key_edit))

        self.mistral_key_edit = QLineEdit(getattr(cfg, "mistral_api_key", ""))
        self.mistral_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.mistral_key_edit.setPlaceholderText("Mistral API key")
        byok_form.addRow("Mistral Key:", _make_secret_row(self.mistral_key_edit))

        self.perplexity_key_edit = QLineEdit(getattr(cfg, "perplexity_api_key", ""))
        self.perplexity_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.perplexity_key_edit.setPlaceholderText("pplx-... (Perplexity Sonar)")
        byok_form.addRow("Perplexity Key:", _make_secret_row(self.perplexity_key_edit))
        col.addWidget(byok_card)
        col.addStretch(1)
        self.stack.addWidget(self._wrap_scroll(inner))

        self._ai_helper = LocalAIBrainHelper(self)
        self._ai_helper.specs_ready.connect(self._on_specs_ready)
        self._ai_helper.install_progress.connect(self._on_install_progress)
        self._ai_helper.install_done.connect(self._on_install_done)
        self._ai_helper.test_done.connect(self._on_ai_test_done)
        self._ai_helper.check_specs_async(cfg.llm_base_url)

    # ── Page 2: Appearance & Notch ─────────────────────────────────────────────

    def _build_appearance_page(self) -> None:
        cfg = self.cfg
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(2, 2, 6, 4)
        col.setSpacing(10)

        theme_card, t_lay = make_card(
            "Desktop Theme",
            "Choose Light, Obsidian Dark, or follow your Windows system theme across all HeyNova windows.",
        )
        theme_row = QHBoxLayout()
        theme_row.setSpacing(8)
        self._theme_btns: dict[str, QPushButton] = {}
        for mode_id, lbl in (("system", "System Auto"), ("light", "Studio Light"), ("dark", "Obsidian Dark")):
            tb = QPushButton(lbl)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.clicked.connect(lambda _=False, m=mode_id: self._select_theme(m))
            self._theme_btns[mode_id] = tb
            theme_row.addWidget(tb, stretch=1)
        t_lay.addLayout(theme_row)
        col.addWidget(theme_card)

        ui_card, ui_form = _make_form_card("Dynamic Notch Appearance", "Right-click the Notch anytime to customize colors, eyes & outfits.")

        shape_row = QHBoxLayout()
        shape_row.setSpacing(8)
        self._shape_btns: dict[str, QPushButton] = {}
        for sid, slbl in (("notch", "Top Notch"), ("island", "Dynamic Island")):
            sb = QPushButton(slbl)
            sb.setCursor(Qt.CursorShape.PointingHandCursor)
            sb.clicked.connect(lambda _=False, s=sid: self._select_shape(s))
            self._shape_btns[sid] = sb
            shape_row.addWidget(sb, stretch=1)
        ui_form.addRow("Notch Shape:", shape_row)

        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(int(cfg.pill_opacity * 100))
        self.op_val_lbl = QLabel(f"{self.opacity_slider.value()}%")
        self.op_val_lbl.setMinimumWidth(40)
        self.opacity_slider.valueChanged.connect(lambda v: self.op_val_lbl.setText(f"{v}%"))
        op_row.addWidget(self.opacity_slider, stretch=1)
        op_row.addWidget(self.op_val_lbl)
        ui_form.addRow("Notch Opacity:", op_row)

        self.idle_tuck_tog = IOSToggle(cfg.idle_tuck_line)
        self.fullscreen_hide_tog = IOSToggle(cfg.hide_in_fullscreen)
        self.streaming_tog = IOSToggle(cfg.streaming_replies)
        self.show_text_replies_tog = IOSToggle(getattr(cfg, "show_text_replies", False))
        self.visual_actions_tog = IOSToggle(cfg.live_visual_actions)
        self.auto_updates_tog = IOSToggle(getattr(cfg, "auto_check_updates", True))
        for label_txt, tog in (
            ("Auto-tuck into slim top line:", self.idle_tuck_tog),
            ("Step aside in fullscreen apps:", self.fullscreen_hide_tog),
            ("Show answer text card in Notch:", self.show_text_replies_tog),
            ("Stream replies live in Notch:", self.streaming_tog),
            ("Live Ghost Cursor & typing preview:", self.visual_actions_tog),
            ("Check for updates automatically:", self.auto_updates_tog),
        ):
            r = QHBoxLayout()
            r.addStretch()
            r.addWidget(tog)
            ui_form.addRow(label_txt, r)

        reset_pos_btn = QPushButton("Reset Notch to Top Center")
        reset_pos_btn.setObjectName("SoftBtn")
        reset_pos_btn.clicked.connect(self._reset_pos)
        ui_form.addRow("Position:", reset_pos_btn)

        col.addWidget(ui_card)
        col.addStretch(1)
        self.stack.addWidget(self._wrap_scroll(inner))
        self._refresh_choice_buttons()

    # ── Page 3: Connectors, MCP & Pocket Remote ────────────────────────────────

    def _build_connectors_page(self) -> None:
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(2, 2, 6, 4)
        col.setSpacing(10)

        mcp_card, m_lay = make_card(
            "External MCP Servers",
            "Connect GitHub, Notion, Google Calendar, Slack, or Playwright MCP servers to expand HeyNova's tools.",
        )
        m_form = QHBoxLayout()
        m_form.setSpacing(6)
        self.mcp_name_in = QLineEdit()
        self.mcp_name_in.setPlaceholderText("Name (e.g. github)")
        self.mcp_target_in = QLineEdit()
        self.mcp_target_in.setPlaceholderText("Command (npx) or http://... URL")
        self.mcp_args_in = QLineEdit()
        self.mcp_args_in.setPlaceholderText("Args (space-separated, optional)")
        add_mcp = QPushButton("+ Add")
        add_mcp.setObjectName("PrimaryBtn")
        add_mcp.clicked.connect(self._add_mcp_server)
        m_form.addWidget(self.mcp_name_in, stretch=1)
        m_form.addWidget(self.mcp_target_in, stretch=2)
        m_form.addWidget(self.mcp_args_in, stretch=2)
        m_form.addWidget(add_mcp)
        m_lay.addLayout(m_form)

        self.mcp_list = QListWidget()
        self.mcp_list.setMaximumHeight(120)
        m_lay.addWidget(self.mcp_list)
        m_btns = QHBoxLayout()
        disc_b = QPushButton("Discover Tools")
        disc_b.setObjectName("SoftBtn")
        disc_b.clicked.connect(self._discover_mcp_tools)
        rem_b = QPushButton("Remove Selected")
        rem_b.setObjectName("DangerBtn")
        rem_b.clicked.connect(self._remove_mcp_server)
        m_btns.addWidget(disc_b)
        m_btns.addWidget(rem_b)
        m_btns.addStretch()
        m_lay.addLayout(m_btns)
        col.addWidget(mcp_card)

        cdp_card, cdp_form = _make_form_card("Browser DOM Copilot (CDP)", "Attach HeyNova directly to Edge or Chrome tabs.")
        cdp_row = QHBoxLayout()
        self.cdp_port_edit = QLineEdit(str(self.cfg.browser_cdp_port or 9222))
        self.cdp_port_edit.setMaximumWidth(100)
        launch_cdp_btn = QPushButton("Launch Edge Copilot")
        launch_cdp_btn.setObjectName("SoftBtn")
        launch_cdp_btn.clicked.connect(self._launch_cdp_browser)
        cdp_row.addWidget(self.cdp_port_edit)
        cdp_row.addWidget(launch_cdp_btn)
        cdp_row.addStretch()
        cdp_form.addRow("CDP Port:", cdp_row)
        col.addWidget(cdp_card)

        pk_card, pk_lay = make_card("Pocket Remote Companion (Phone → PC)", "Pair your phone over Wi-Fi via PIN/QR to send commands, click slides, or beam clipboard.")
        pk_row = QHBoxLayout()
        self.pocket_btn = QPushButton("Stop Pocket Remote" if self._pocket_running else "Start Pocket Remote + QR")
        self.pocket_btn.setObjectName("PrimaryBtn")
        self.pocket_btn.clicked.connect(self._toggle_pocket)
        self.pocket_status_lbl = QLabel(self._pocket_url if self._pocket_running else "Offline")
        self.pocket_status_lbl.setObjectName("MutedLabel")
        self.pocket_status_lbl.setWordWrap(True)
        self.pocket_status_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pk_row.addWidget(self.pocket_btn)
        pk_row.addWidget(self.pocket_status_lbl, stretch=1)
        pk_lay.addLayout(pk_row)
        col.addWidget(pk_card)

        col.addStretch(1)
        self.stack.addWidget(self._wrap_scroll(inner))
        self._refresh_mcp_list()

    def _refresh_mcp_list(self) -> None:
        self.mcp_list.clear()
        for srv in self.mcp_mgr.list_servers():
            it = QListWidgetItem(f"[{srv['transport']}]  {srv['name']}  →  {srv['target']}")
            it.setData(Qt.ItemDataRole.UserRole, srv["name"])
            self.mcp_list.addItem(it)

    def _add_mcp_server(self) -> None:
        name = self.mcp_name_in.text().strip()
        tgt = self.mcp_target_in.text().strip()
        args = [a for a in self.mcp_args_in.text().split() if a]
        if not name or not tgt:
            self.toast.show_message("Enter server name and command or URL", kind="warn")
            return
        if tgt.startswith(("http://", "https://")):
            res = self.mcp_mgr.add_server(name, url=tgt)
        else:
            res = self.mcp_mgr.add_server(name, command=tgt, args=args)
        if res.get("ok"):
            self.mcp_name_in.clear()
            self.mcp_target_in.clear()
            self.mcp_args_in.clear()
            self._refresh_mcp_list()
            self.toast.show_message(f"✓ Added MCP '{name}'")
        else:
            self.toast.show_message(str(res.get("error")), kind="warn")

    def _remove_mcp_server(self) -> None:
        it = self.mcp_list.currentItem()
        if it is not None:
            name = str(it.data(Qt.ItemDataRole.UserRole) or "")
            if self.mcp_mgr.remove_server(name):
                self._refresh_mcp_list()
                self.toast.show_message(f"Removed '{name}'", kind="info")

    def _discover_mcp_tools(self) -> None:
        it = self.mcp_list.currentItem()
        srv = str(it.data(Qt.ItemDataRole.UserRole) or "") if it is not None else ""
        res = self.mcp_mgr.discover_tools(srv)
        self.toast.show_message("MCP tool discovery complete" if res.get("ok") else "Discovery failed", kind="info")

    def _launch_cdp_browser(self) -> None:
        try:
            port = int(self.cdp_port_edit.text().strip() or "9222")
        except ValueError:
            port = 9222
        res = browser_cdp.launch_browser_with_cdp("edge", port=port)
        self.toast.show_message(str(res.get("message") or res.get("error")), kind="info" if res.get("ok") else "warn")

    def _toggle_pocket(self) -> None:
        if self._pocket_cb is None:
            self.toast.show_message("Start Pocket Remote from the running app or say 'pair phone'", kind="info")
            return
        res = self._pocket_cb("stop" if self._pocket_running else "start")
        self._pocket_running = not self._pocket_running if res.get("ok") else self._pocket_running
        self.pocket_btn.setText("Stop Pocket Remote" if self._pocket_running else "Start Pocket Remote + QR")
        if self._pocket_running:
            self.pocket_status_lbl.setText(f"{res.get('url')}  (PIN: {res.get('pin')})")
            self.toast.show_message("Pocket Remote active + QR saved!")
        else:
            self.pocket_status_lbl.setText("Offline")
            self.toast.show_message("Pocket Remote stopped", kind="info")

    # ── Page 4: Shortcuts & Tour ───────────────────────────────────────────────

    def _build_shortcuts_page(self) -> None:
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(2, 2, 6, 4)
        col.setSpacing(10)

        hk_card, hk_lay = make_card("Global Hotkeys", "Trigger HeyNova instantly from any Windows application.")
        for keys, desc in (
            (self.cfg.hotkeys.command, "Ask / Voice Command"),
            (self.cfg.hotkeys.dictate, "Dictate cleanly into active app"),
            (self.cfg.hotkeys.write, "AI Write or Rewrite selected text"),
            (self.cfg.hotkeys.type_bar, "Open Spotlight Type Bar inside the Notch"),
            (self.cfg.hotkeys.magic_paste, "Open Clipboard Studio & Magic Paste"),
            ('"Hey Nova"', "Hands-free wake phrase (when enabled)"),
        ):
            row = QHBoxLayout()
            row.setSpacing(10)
            k_lbl = QLabel(keys)
            k_lbl.setObjectName("BadgeChip")
            k_lbl.setMinimumWidth(145)
            k_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            d_lbl = QLabel(desc)
            d_lbl.setObjectName("BodyText")
            row.addWidget(k_lbl)
            row.addWidget(d_lbl, stretch=1)
            hk_lay.addLayout(row)
        col.addWidget(hk_card)

        data_card, d_lay = make_card("Local Data & Onboarding")
        path_lbl = QLabel(f"Local storage directory:  {get_data_dir()}")
        path_lbl.setObjectName("MutedLabel")
        path_lbl.setWordWrap(True)
        d_lay.addWidget(path_lbl)
        tour_btn = QPushButton("Launch 5-Stage Welcome Setup Tour...")
        tour_btn.setObjectName("SoftBtn")
        tour_btn.clicked.connect(self._run_wizard)
        d_lay.addWidget(tour_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        col.addWidget(data_card)
        col.addStretch(1)
        self.stack.addWidget(self._wrap_scroll(inner))

    # ── Actions & Helpers ──────────────────────────────────────────────────────

    def _switch_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate(self._nav_btns):
            b.setProperty("active", "true" if i == idx else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        if idx != 0 and self._mic_testing:
            self._stop_mic_test()

    def _refresh_choice_buttons(self) -> None:
        for mid, btn in self._theme_btns.items():
            btn.setObjectName("PrimaryBtn" if mid == self._selected_theme else "SoftBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        for sid, btn in self._shape_btns.items():
            btn.setObjectName("PrimaryBtn" if sid == self._selected_shape else "SoftBtn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _select_theme(self, mode: str) -> None:
        self._selected_theme = mode
        app = QApplication.instance()
        apply_app_theme(app if isinstance(app, QApplication) else None, mode)
        apply_dialog_theme(self, mode)
        self._refresh_choice_buttons()
        self.toast.show_message(f"Theme preview: {mode.title()}", kind="info")

    def _select_shape(self, shape: str) -> None:
        self._selected_shape = shape
        self._mascot.set_look(shape=shape)
        self._refresh_choice_buttons()

    def _toggle_mic_test(self) -> None:
        if self._mic_testing:
            self._stop_mic_test()
            return
        ok, msg = self.mic_meter.start(self.mic_combo.currentData())
        self.mic_meter.setVisible(True)
        self._mic_testing = ok
        self.mic_test_btn.setText("Stop Test" if ok else "Test Mic")
        self.toast.show_message(msg, kind="info" if ok else "warn")

    def _stop_mic_test(self) -> None:
        self._mic_testing = False
        self.mic_meter.stop()
        self.mic_meter.setVisible(False)
        self.mic_test_btn.setText("Test Mic")

    def done(self, result: int) -> None:
        self._stop_mic_test()
        self._mascot.stop_anim()
        if hasattr(self, "_ai_helper"):
            self._ai_helper.cancel(0.8)
        if result == QDialog.DialogCode.Rejected and self._selected_theme != self._initial_theme:
            app = QApplication.instance()
            apply_app_theme(app if isinstance(app, QApplication) else None, self._initial_theme)
        super().done(result)

    def _run_wizard(self) -> None:
        from heynova.setup_wizard import SetupWizardDialog

        wiz = SetupWizardDialog(self.cfg, parent=self)
        if wiz.exec() == wiz.DialogCode.Accepted:
            for combo, val in (
                (self.mic_combo, self.cfg.mic_device),
                (self.stt_combo, self.cfg.stt_mode),
                (self.title_combo, self.cfg.user_title),
                (self.lang_combo, self.cfg.language),
                (self.provider_combo, self.cfg.ai_provider),
            ):
                pos = combo.findData(val)
                if pos >= 0:
                    combo.setCurrentIndex(pos)
            self._selected_theme = self.cfg.ui_theme
            self._selected_shape = self.cfg.notch_shape
            self._refresh_choice_buttons()
            self.voice_tog.setChecked(self.cfg.voice_enabled)
            self.idle_tuck_tog.setChecked(self.cfg.idle_tuck_line)
            self.fullscreen_hide_tog.setChecked(self.cfg.hide_in_fullscreen)
            self.gemini_key_edit.setText(self.cfg.gemini_api_key)
            self.backup_keys_edit.setText(", ".join(self.cfg.gemini_fallback_keys))
            self.gemini_model_combo.setCurrentText(self.cfg.gemini_model)
            self.llm_edit.setText(self.cfg.llm_base_url)
            self.local_model_combo.setCurrentText(self.cfg.llm_model)
            self.local_fallback_tog.setChecked(self.cfg.local_auto_fallback)
            self.stt_fallback_tog.setChecked(self.cfg.stt_auto_fallback)
            self.wake_tog.setChecked(self.cfg.wake_word_enabled)
            self.startup_tog.setChecked(is_startup_enabled())

    def _reset_pos(self) -> None:
        self._reset_pos_pending = True
        self.toast.show_message("Position will reset on Save", kind="info")

    def _on_specs_ready(self, rec: dict) -> None:
        self.hw_info_lbl.setText(str(rec.get("headline") or ""))
        if not rec.get("can_run_local"):
            self.hw_info_lbl.setObjectName("WarnBadge")
            self.hw_info_lbl.style().unpolish(self.hw_info_lbl)
            self.hw_info_lbl.style().polish(self.hw_info_lbl)
            self.ollama_install_btn.setEnabled(False)
            self.ollama_install_btn.setText("Needs 6GB+ RAM")
            return

        self.hw_info_lbl.setObjectName("SuccessBadge")
        self.hw_info_lbl.style().unpolish(self.hw_info_lbl)
        self.hw_info_lbl.style().polish(self.hw_info_lbl)
        models = list(rec.get("installed_models") or [])
        rec_model = str(rec.get("recommended_model") or "qwen2.5:7b")
        if models:
            LocalAIBrainHelper.apply_models_to_combo(
                self.local_model_combo, models, self.cfg.llm_model or rec_model
            )
            self.ollama_install_btn.setEnabled(True)
            self.ollama_install_btn.setText("Pull / Re-verify")
        else:
            size_gb = float(rec.get("approx_size_gb") or 2.0)
            self.ollama_install_btn.setEnabled(True)
            self.ollama_install_btn.setText(f"Install {rec_model} (~{size_gb:.1f} GB)")
            if not self.cfg.llm_model or self.cfg.llm_model in {"local-model", "qwen2.5:7b"}:
                self.local_model_combo.setCurrentText(rec_model)

    def _detect_local_ai(self) -> None:
        desired = self.local_model_combo.currentText().strip() or "qwen2.5:7b"
        ok, msg, url, models = detect_local_ai_summary(self.llm_edit.text().strip(), desired)
        if url:
            self.llm_edit.setText(url)
        if models:
            LocalAIBrainHelper.apply_models_to_combo(self.local_model_combo, models)
        t = get_theme_tokens(self._selected_theme)
        self.test_result_label.setStyleSheet(
            f"color: {t['success_fg']}; font-weight: 600;" if ok else f"color: {t['warn_fg']};"
        )
        self.test_result_label.setText(msg)

    def _install_local_ai(self) -> None:
        model = self.local_model_combo.currentText().strip() or "qwen2.5:7b"
        if not self._ai_helper.install_async(model):
            return
        self.ollama_install_btn.setEnabled(False)
        self.ollama_install_btn.setText("Installing...")
        self.install_progress.setRange(0, 100)
        self.install_progress.setValue(2)
        self.install_progress.setVisible(True)
        t = get_theme_tokens(self._selected_theme)
        self.test_result_label.setStyleSheet(f"color: {t['accent']}; font-weight: 600;")
        self.test_result_label.setText(f"Starting setup for {model}...")

    def _on_install_progress(self, pct: int, msg: str) -> None:
        self.install_progress.setVisible(True)
        if pct < 0:
            self.install_progress.setRange(0, 0)
        else:
            self.install_progress.setRange(0, 100)
            self.install_progress.setValue(pct)
        t = get_theme_tokens(self._selected_theme)
        self.test_result_label.setStyleSheet(f"color: {t['accent']}; font-weight: 600;")
        self.test_result_label.setText(msg)

    def _on_install_done(self, ok: bool, msg: str, models: list) -> None:
        self.install_progress.setRange(0, 100)
        self.install_progress.setValue(100 if ok else 0)
        self.install_progress.setVisible(ok)
        self.ollama_install_btn.setEnabled(True)
        self.ollama_install_btn.setText("Ready ✓" if ok else "Retry Install")
        if ok and models:
            self.llm_edit.setText("http://127.0.0.1:11434/v1")
            LocalAIBrainHelper.apply_models_to_combo(self.local_model_combo, models)
        t = get_theme_tokens(self._selected_theme)
        self.test_result_label.setStyleSheet(
            f"color: {t['success_fg']}; font-weight: 600;" if ok else f"color: {t['danger_fg']};"
        )
        self.test_result_label.setText(msg)

    def _test_gemini_key(self) -> None:
        provider = str(self.provider_combo.currentData() or "auto")
        key = self.gemini_key_edit.text().strip().strip('"').strip("'")
        backups = parse_api_keys(self.backup_keys_edit.text())
        model = self.gemini_model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        local_url = self.llm_edit.text().strip() or "http://127.0.0.1:11434/v1"
        local_model = self.local_model_combo.currentText().strip() or "qwen2.5:1.5b"
        self.test_ai_btn.setEnabled(False)
        self.test_ai_btn.setText("Testing...")
        t = get_theme_tokens(self._selected_theme)
        self.test_result_label.setStyleSheet(f"color: {t['accent']}; font-weight: 600;")
        self.test_result_label.setText(f"Testing {provider} ({local_model})...")
        self._ai_helper.test_connection_async(
            base_url=local_url,
            model=local_model,
            provider=provider,
            gemini_api_key=key,
            gemini_model=model,
            gemini_fallback_keys=backups,
            local_auto_fallback=self.local_fallback_tog.isChecked(),
        )

    def _on_ai_test_done(self, ok: bool, msg: str) -> None:
        self.test_ai_btn.setEnabled(True)
        self.test_ai_btn.setText("Test AI")
        t = get_theme_tokens(self._selected_theme)
        if ok:
            self.test_result_label.setStyleSheet(f"color: {t['success_fg']}; font-weight: 600;")
            self.test_result_label.setText(msg)
            if "Local Light Fallback (" in msg:
                used = msg.split("Local Light Fallback (", 1)[1].split(")", 1)[0].strip()
                if used:
                    self.local_model_combo.setCurrentText(used)
        else:
            self.test_result_label.setStyleSheet(f"color: {t['danger_fg']};")
            self.test_result_label.setText(msg)
            if "qwen2.5:1.5b" in msg and self.local_model_combo.currentText().strip() != "qwen2.5:1.5b":
                self.ollama_install_btn.setText("Install Light (qwen2.5:1.5b)")
                self.local_model_combo.setCurrentText("qwen2.5:1.5b")

    def _save(self) -> None:
        if self._reset_pos_pending:
            self.cfg.pill_x = None
            self.cfg.pill_y = None
        self.cfg.ui_theme = self._selected_theme
        self.cfg.notch_shape = self._selected_shape
        self.cfg.mic_device = self.mic_combo.currentData()
        self.cfg.dictation_mode = str(self.dict_combo.currentData())
        self.cfg.user_title = str(self.title_combo.currentData() or "")
        self.cfg.language = str(self.lang_combo.currentData() or "auto")
        self.cfg.voice_enabled = self.voice_tog.isChecked()
        self.cfg.wake_word_enabled = self.wake_tog.isChecked()
        self.cfg.auto_follow_up = self.followup_tog.isChecked()
        self.cfg.pill_opacity = self.opacity_slider.value() / 100.0
        self.cfg.idle_tuck_line = self.idle_tuck_tog.isChecked()
        self.cfg.hide_in_fullscreen = self.fullscreen_hide_tog.isChecked()
        self.cfg.streaming_replies = self.streaming_tog.isChecked()
        self.cfg.show_text_replies = self.show_text_replies_tog.isChecked()
        self.cfg.live_visual_actions = self.visual_actions_tog.isChecked()
        self.cfg.auto_check_updates = self.auto_updates_tog.isChecked()
        try:
            self.cfg.browser_cdp_port = int(self.cdp_port_edit.text().strip() or "9222")
        except ValueError:
            self.cfg.browser_cdp_port = 9222
        self.cfg.mcp_servers = {
            s["name"]: self.mcp_mgr._servers[s["name"]]
            for s in self.mcp_mgr.list_servers()
            if s["name"] in self.mcp_mgr._servers
        }
        self.cfg.noise_gate = self.noise_gate_slider.value() / 1000.0
        self.cfg.high_pass_filter = self.high_pass_tog.isChecked()
        self.cfg.stt_mode = str(self.stt_combo.currentData())
        self.cfg.silence_ms = int(self.silence_slider.value())
        self.cfg.llm_base_url = self.llm_edit.text().strip() or "http://127.0.0.1:11434/v1"
        self.cfg.llm_model = self.local_model_combo.currentText().strip() or "qwen2.5:7b"
        self.cfg.ai_provider = str(self.provider_combo.currentData() or "auto")
        self.cfg.reasoning_effort = str(self.effort_combo.currentData() or "standard")
        self.cfg.active_work_mode = str(self.work_mode_combo.currentData() or "assistant")
        self.cfg.openai_api_key = self.openai_key_edit.text().strip().strip('"').strip("'")
        self.cfg.anthropic_api_key = self.claude_key_edit.text().strip().strip('"').strip("'")
        self.cfg.deepseek_api_key = self.deepseek_key_edit.text().strip().strip('"').strip("'")
        self.cfg.grok_api_key = self.grok_key_edit.text().strip().strip('"').strip("'")
        self.cfg.mistral_api_key = self.mistral_key_edit.text().strip().strip('"').strip("'")
        self.cfg.perplexity_api_key = self.perplexity_key_edit.text().strip().strip('"').strip("'")
        self.cfg.local_auto_fallback = self.local_fallback_tog.isChecked()
        self.cfg.stt_auto_fallback = self.stt_fallback_tog.isChecked()
        self.cfg.gemini_api_key = self.gemini_key_edit.text().strip().strip('"').strip("'")
        self.cfg.gemini_fallback_keys = parse_api_keys(self.backup_keys_edit.text())
        self.cfg.gemini_model = self.gemini_model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self.cfg.save()
        set_startup_enabled(self.startup_tog.isChecked())
        if self.on_saved:
            self.on_saved()
        self.accept()


class SystemCheckDialog(QDialog):
    """Theme-aware diagnostics dialog with live status badges and Silero VAD downloader."""

    _upd_sig = Signal(object)

    def __init__(
        self,
        voice: VoicePlayer,
        stt: LocalSTT,
        llm: LocalLLM,
        hotkeys: HotkeyManager,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._voice = voice
        self._stt = stt
        self._llm = llm
        self._hotkeys = hotkeys

        self.setWindowTitle("HeyNova System Check")
        self.setMinimumWidth(540)
        apply_dialog_theme(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        h_col = QVBoxLayout()
        h_col.setSpacing(2)
        hdr = QLabel("System Diagnostics")
        hdr.setObjectName("HeaderTitle")
        sub = QLabel("Live status of microphone, voice bank, speech engine, AI brain, and hotkeys.")
        sub.setObjectName("HeaderSub")
        h_col.addWidget(hdr)
        h_col.addWidget(sub)
        top.addLayout(h_col, stretch=1)
        layout.addLayout(top)

        self.card, self.c_layout = make_card("Health Overview")
        layout.addWidget(self.card)

        self.btn_row = QHBoxLayout()
        self.dl_vad_btn = QPushButton("Download Silero VAD (1.8 MB)")
        self.dl_vad_btn.setObjectName("SoftBtn")
        self.dl_vad_btn.clicked.connect(self._download_vad)
        self.btn_row.addWidget(self.dl_vad_btn)

        self.upd_btn = QPushButton("Check for Updates")
        self.upd_btn.setObjectName("SoftBtn")
        self.upd_btn.clicked.connect(self._check_updates)
        self.btn_row.addWidget(self.upd_btn)
        self._upd_sig.connect(self._on_update_checked)

        recheck_btn = QPushButton("Re-check")
        recheck_btn.clicked.connect(self._populate_checks)
        self.btn_row.addWidget(recheck_btn)

        self.btn_row.addStretch()
        close_btn = QPushButton("Done")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        self.btn_row.addWidget(close_btn)
        layout.addLayout(self.btn_row)

        self._populate_checks()

    def _clear_rows(self) -> None:
        while self.c_layout.count() > 1:
            item = self.c_layout.takeAt(1)
            if item.widget():
                item.widget().deleteLater()

    def _populate_checks(self) -> None:
        self._clear_rows()
        mics = list_input_devices()
        vad_path = find_silero_vad_path()
        ai_status = self._llm.status_text()
        hk_summary = ", ".join(
            f"{k}: {'OK' if ok else 'Conflict'}" for k, ok in self._hotkeys.status.items()
        )
        if self._stt.backend_name == "unloaded":
            if self._llm.provider == "local" or not self._llm._active_gemini_keys():
                stt_label = f"Local ONNX STT ({self._stt.model_name}, loads on demand)"
            else:
                stt_label = f"Gemini Audio ({self._llm.gemini_model}) + Local ONNX auto-fallback"
        else:
            stt_label = self._stt.backend_name

        items = [
            ("Microphones", f"{len(mics)} input device(s) found" if mics else "None detected", bool(mics)),
            ("Voice Bank", f"{self._voice.clip_count} Piper WAV clips loaded", self._voice.clip_count > 0),
            ("Silero VAD", f"Ready ({vad_path.name})" if vad_path else "Not downloaded (RMS fallback)", vad_path is not None),
            ("Speech Engine", stt_label + (f" ({self._stt.last_error})" if self._stt.last_error else ""), not self._stt.last_error),
            ("AI Engine", ai_status, self._llm.is_online()),
            ("Global Hotkeys", hk_summary or "None registered", any(self._hotkeys.status.values())),
        ]

        for label, val, ok in items:
            row_frame = QFrame()
            row_frame.setObjectName("SubCard")
            row = QHBoxLayout(row_frame)
            row.setContentsMargins(12, 8, 12, 8)
            row.setSpacing(10)
            name_lbl = QLabel(f"<b>{label}</b>")
            name_lbl.setMinimumWidth(115)
            val_lbl = QLabel(val)
            val_lbl.setWordWrap(True)
            val_lbl.setObjectName("BodyText")
            status_badge = QLabel("OK" if ok else "Attention")
            status_badge.setObjectName("SuccessBadge" if ok else "WarnBadge")
            row.addWidget(name_lbl)
            row.addWidget(val_lbl, stretch=1)
            row.addWidget(status_badge)
            self.c_layout.addWidget(row_frame)

        self.dl_vad_btn.setVisible(vad_path is None)

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)

    def _download_vad(self) -> None:
        self.dl_vad_btn.setEnabled(False)
        self.dl_vad_btn.setText("Downloading...")
        try:
            download_silero_vad()
            self._populate_checks()
        except Exception as exc:
            self.dl_vad_btn.setEnabled(True)
            self.dl_vad_btn.setText("Retry VAD Download")
            QMessageBox.warning(self, "VAD Download Failed", f"Could not download Silero VAD:\n{exc}")

    def _check_updates(self) -> None:
        import threading

        self.upd_btn.setEnabled(False)
        self.upd_btn.setText("Checking...")
        threading.Thread(target=lambda: self._upd_sig.emit(check_for_updates()), daemon=True).start()

    def _on_update_checked(self, res) -> None:
        self.upd_btn.setEnabled(True)
        self.upd_btn.setText("Check for Updates")
        if not res.ok:
            QMessageBox.warning(self, "Update Check Failed", f"Could not check GitHub Releases:\n{res.error}")
            return
        if res.has_update:
            UpdateDialog(res, parent=self).exec()
        else:
            QMessageBox.information(self, "HeyNova is Up to Date", f"You are running the latest version (v{APP_VERSION}).")
