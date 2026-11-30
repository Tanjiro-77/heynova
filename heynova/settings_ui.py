"""Apple-clean Settings and System Check dialogs matching the onboarding UI."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from heynova.audio import list_input_devices
from heynova.config import HeyNovaConfig, SUPPORTED_LANGUAGES
from heynova.hotkeys import HotkeyManager
from heynova.llm import LocalLLM
from heynova.setup_wizard import IOSToggle, NovaMascotPill
from heynova.startup import is_startup_enabled, set_startup_enabled
from heynova.stt import LocalSTT
from heynova.theme import enable_dark_titlebar
from heynova.vad import download_silero_vad, find_silero_vad_path
from heynova.voice import VoicePlayer


def _make_card(title: str) -> tuple[QFrame, QFormLayout]:
    card = QFrame()
    card.setObjectName("CardPanel")
    outer = QVBoxLayout(card)
    outer.setContentsMargins(14, 10, 14, 12)
    outer.setSpacing(7)

    hdr = QLabel(title.upper())
    hdr.setStyleSheet(
        "color: #64748B; font-size: 10.5px; font-weight: 700; letter-spacing: 0.9px;"
    )
    outer.addWidget(hdr)

    form = QFormLayout()
    form.setSpacing(8)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    outer.addLayout(form)
    return card, form


class SettingsDialog(QDialog):
    """Apple-clean Preferences dialog matching the HeyNova onboarding aesthetic."""

    def __init__(self, cfg: HeyNovaConfig, on_saved=None, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.on_saved = on_saved
        self.setWindowTitle("HeyNova Preferences")
        self.setMinimumWidth(560)
        enable_dark_titlebar(self)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(18, 14, 18, 14)
        outer_layout.setSpacing(10)

        top = QHBoxLayout()
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        title_col = QVBoxLayout()
        title = QLabel("HeyNova Preferences")
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #0F172A;")
        subtitle = QLabel("Customize your voice, AI brain, and Dynamic Notch.")
        subtitle.setStyleSheet("font-size: 12px; color: #64748B;")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        top.addLayout(title_col, stretch=1)
        outer_layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(2, 2, 6, 4)
        layout.setSpacing(10)

        # Card 1: Voice & Audio
        audio_card, a_form = _make_card("Voice & Audio")

        self.mic_combo = QComboBox()
        self.mic_combo.addItem("System Default", None)
        for idx, name in list_input_devices():
            self.mic_combo.addItem(name, idx)
        if cfg.mic_device is not None:
            pos = self.mic_combo.findData(cfg.mic_device)
            if pos >= 0:
                self.mic_combo.setCurrentIndex(pos)
        a_form.addRow("Microphone:", self.mic_combo)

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
        self.ng_val_lbl.setMinimumWidth(28)
        self.noise_gate_slider.valueChanged.connect(lambda v: self.ng_val_lbl.setText(str(v)))
        ng_row.addWidget(self.noise_gate_slider, stretch=1)
        ng_row.addWidget(self.ng_val_lbl)
        a_form.addRow("Noise Gate:", ng_row)

        sil_row = QHBoxLayout()
        self.silence_slider = QSlider(Qt.Orientation.Horizontal)
        self.silence_slider.setRange(350, 1500)
        self.silence_slider.setValue(int(cfg.silence_ms))
        self.sil_val_lbl = QLabel(f"{self.silence_slider.value()} ms")
        self.sil_val_lbl.setMinimumWidth(54)
        self.silence_slider.valueChanged.connect(lambda v: self.sil_val_lbl.setText(f"{v} ms"))
        sil_row.addWidget(self.silence_slider, stretch=1)
        sil_row.addWidget(self.sil_val_lbl)
        a_form.addRow("Silence Cutoff:", sil_row)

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
            a_form.addRow(label_txt, r)

        layout.addWidget(audio_card)

        # Card 2: AI Engine
        ai_card, ai_form = _make_card("AI Brain")

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Google Gemini API", "gemini")
        self.provider_combo.addItem("Local (llama-server / Ollama)", "local")
        self.provider_combo.setCurrentIndex(max(0, self.provider_combo.findData(cfg.ai_provider)))
        ai_form.addRow("AI Provider:", self.provider_combo)

        self.gemini_key_edit = QLineEdit(cfg.gemini_api_key)
        self.gemini_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.gemini_key_edit.setPlaceholderText("AIza... or AQ... (or GEMINI_API_KEY env var)")
        ai_form.addRow("Gemini API Key:", self.gemini_key_edit)

        self.gemini_model_combo = QComboBox()
        self.gemini_model_combo.setEditable(True)
        for m in ("gemini-3.5-flash-lite", "gemini-3-flash", "gemini-2.5-flash"):
            self.gemini_model_combo.addItem(m)
        self.gemini_model_combo.setCurrentText(cfg.gemini_model or "gemini-3.5-flash-lite")
        ai_form.addRow("Gemini Model:", self.gemini_model_combo)

        self.llm_edit = QLineEdit(cfg.llm_base_url)
        ai_form.addRow("Local AI URL:", self.llm_edit)

        self.test_result_label = QLabel("")
        self.test_result_label.setWordWrap(True)
        test_btn = QPushButton("Test Key")
        test_btn.clicked.connect(self._test_gemini_key)
        test_row = QHBoxLayout()
        test_row.addWidget(test_btn)
        test_row.addWidget(self.test_result_label, stretch=1)
        ai_form.addRow("Connection:", test_row)

        layout.addWidget(ai_card)

        # Card 3: Notch Appearance
        ui_card, ui_form = _make_card("Notch Appearance")
        op_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(30, 100)
        self.opacity_slider.setValue(int(cfg.pill_opacity * 100))
        self.op_val_lbl = QLabel(f"{self.opacity_slider.value()}%")
        self.op_val_lbl.setMinimumWidth(38)
        self.opacity_slider.valueChanged.connect(lambda v: self.op_val_lbl.setText(f"{v}%"))
        op_row.addWidget(self.opacity_slider, stretch=1)
        op_row.addWidget(self.op_val_lbl)
        ui_form.addRow("Notch Opacity:", op_row)

        self.idle_tuck_tog = IOSToggle(cfg.idle_tuck_line)
        self.fullscreen_hide_tog = IOSToggle(cfg.hide_in_fullscreen)
        for label_txt, tog in (
            ("Auto-tuck into slim top line:", self.idle_tuck_tog),
            ("Step aside in fullscreen apps:", self.fullscreen_hide_tog),
        ):
            r = QHBoxLayout()
            r.addStretch()
            r.addWidget(tog)
            ui_form.addRow(label_txt, r)
        layout.addWidget(ui_card)
        layout.addStretch(1)
        scroll.setWidget(body)
        outer_layout.addWidget(scroll, stretch=1)

        # Bottom action buttons (always visible above taskbar)
        btns = QHBoxLayout()
        reset_pos_btn = QPushButton("Reset Position")
        reset_pos_btn.clicked.connect(self._reset_pos)
        wizard_btn = QPushButton("Welcome Tour...")
        wizard_btn.clicked.connect(self._run_wizard)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Changes")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._save)

        btns.addWidget(reset_pos_btn)
        btns.addWidget(wizard_btn)
        btns.addStretch()
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        outer_layout.addLayout(btns)

        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            target_w = min(600, max(520, avail.width() - 40))
            target_h = min(660, int(avail.height() * 0.84))
            self.setMaximumHeight(max(420, avail.height() - 32))
            self.resize(target_w, target_h)
            self.move(
                avail.x() + (avail.width() - target_w) // 2,
                avail.y() + max(12, (avail.height() - target_h) // 2),
            )

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)

    def _run_wizard(self) -> None:
        from heynova.setup_wizard import SetupWizardDialog

        wiz = SetupWizardDialog(self.cfg, parent=self)
        if wiz.exec() == wiz.DialogCode.Accepted:
            self.gemini_key_edit.setText(self.cfg.gemini_api_key)
            self.gemini_model_combo.setCurrentText(self.cfg.gemini_model)
            self.wake_tog.setChecked(self.cfg.wake_word_enabled)
            self.startup_tog.setChecked(is_startup_enabled())

    def _reset_pos(self) -> None:
        self.cfg.pill_x = None
        self.cfg.pill_y = None

    def _test_gemini_key(self) -> None:
        key = self.gemini_key_edit.text().strip().strip('"').strip("'")
        model = self.gemini_model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        tester = LocalLLM(provider="gemini", gemini_api_key=key, gemini_model=model)
        reply = tester.chat("Reply with only: OK", "Test", max_tokens=16)
        if reply:
            self.test_result_label.setStyleSheet("color: #16A34A; font-weight: 600;")
            self.test_result_label.setText(f"● Connected ({model}): {reply}")
        else:
            self.test_result_label.setStyleSheet("color: #DC2626;")
            self.test_result_label.setText(tester.last_error or "Connection failed.")

    def _save(self) -> None:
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
        self.cfg.noise_gate = self.noise_gate_slider.value() / 1000.0
        self.cfg.high_pass_filter = self.high_pass_tog.isChecked()
        self.cfg.stt_mode = str(self.stt_combo.currentData())
        self.cfg.silence_ms = int(self.silence_slider.value())
        self.cfg.llm_base_url = self.llm_edit.text().strip() or "http://127.0.0.1:8080/v1"
        self.cfg.ai_provider = str(self.provider_combo.currentData())
        self.cfg.gemini_api_key = self.gemini_key_edit.text().strip().strip('"').strip("'")
        self.cfg.gemini_model = self.gemini_model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self.cfg.save()
        set_startup_enabled(self.startup_tog.isChecked())
        if self.on_saved:
            self.on_saved()
        self.accept()


class SystemCheckDialog(QDialog):
    """Apple-clean diagnostics dialog matching the HeyNova onboarding aesthetic."""

    def __init__(
        self,
        voice: VoicePlayer,
        stt: LocalSTT,
        llm: LocalLLM,
        hotkeys: HotkeyManager,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("HeyNova System Check")
        self.setMinimumWidth(500)
        enable_dark_titlebar(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        top = QHBoxLayout()
        self._mascot = NovaMascotPill()
        top.addWidget(self._mascot)
        hdr = QLabel("System Diagnostics")
        hdr.setStyleSheet("font-size: 20px; font-weight: 800; color: #0F172A;")
        top.addWidget(hdr, stretch=1)
        layout.addLayout(top)

        mics = list_input_devices()
        vad_path = find_silero_vad_path()
        ai_status = llm.status_text()
        hk_summary = ", ".join(
            f"{k}: {'OK' if ok else 'Conflict'}" for k, ok in hotkeys.status.items()
        )
        stt_label = (
            f"Gemini Audio ({llm.gemini_model})"
            if stt.backend_name == "unloaded"
            else stt.backend_name
        )

        card = QFrame()
        card.setObjectName("CardPanel")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(16, 14, 16, 14)
        c_layout.setSpacing(10)

        items = [
            ("Microphones", f"{len(mics)} input device(s) found" if mics else "None detected", bool(mics)),
            ("Voice Bank", f"{voice.clip_count} Piper WAV clips loaded", voice.clip_count > 0),
            ("Silero VAD", f"Ready ({vad_path.name})" if vad_path else "Not downloaded (RMS fallback)", vad_path is not None),
            ("Speech Engine", stt_label + (f" ({stt.last_error})" if stt.last_error else ""), not stt.last_error),
            ("AI Engine", ai_status, llm.is_online()),
            ("Global Hotkeys", hk_summary or "None registered", any(hotkeys.status.values())),
        ]

        for label, val, ok in items:
            row = QHBoxLayout()
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {'#34C759' if ok else '#F59E0B'}; font-size: 13px;")
            dot.setFixedWidth(16)
            name_lbl = QLabel(f"<b>{label}</b>")
            name_lbl.setMinimumWidth(120)
            val_lbl = QLabel(val)
            val_lbl.setWordWrap(True)
            val_lbl.setStyleSheet("color: #475569;")
            row.addWidget(dot)
            row.addWidget(name_lbl)
            row.addWidget(val_lbl, stretch=1)
            c_layout.addLayout(row)

        layout.addWidget(card)

        btn_row = QHBoxLayout()
        if vad_path is None:
            dl_vad = QPushButton("Download Silero VAD (1.8 MB)")
            dl_vad.setObjectName("PrimaryBtn")
            dl_vad.clicked.connect(lambda: self._download_vad(dl_vad))
            btn_row.addWidget(dl_vad)
        btn_row.addStretch()
        close_btn = QPushButton("Done")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def done(self, result: int) -> None:
        self._mascot.stop_anim()
        super().done(result)

    def _download_vad(self, btn: QPushButton) -> None:
        btn.setEnabled(False)
        btn.setText("Downloading...")
        try:
            download_silero_vad()
            btn.setText("Silero VAD Ready!")
        except Exception as exc:
            btn.setText(f"Failed: {exc}")
