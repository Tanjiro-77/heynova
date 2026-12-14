"""Main application orchestrator for HeyNova."""

from __future__ import annotations

import os
import sys
import threading
import time

os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")
os.environ.setdefault("FFREPORT", "level=quiet")

from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from heynova import mega_tools, pc_tools
from heynova.audio import SpeechRecorder, WakeWordListener
from heynova.automations import AutomationEngine
from heynova.canvas_studio import CanvasStudioDialog
from heynova.web_host import create_cockpit_window, create_first_contact_dialog
from heynova.commands import CommandRouter
from heynova.jarvis_call import JarvisLiveCallSession
from heynova.xray_coach import TeachMeOverlay, XRayHudOverlay, analyze_screen_for_xray, plan_teach_me_steps
from heynova.config import ASSETS_DIR, HeyNovaConfig
from heynova.dashboard_ui import DashboardDialog
from heynova.dictation import format_dictation
from heynova.hotkeys import HotkeyManager
from heynova.live_visuals import (
    LiveWordTypewriterWindow,
    VisualActionOverlay,
    clear_visual_state,
    set_visual_actions_enabled,
    subscribe_visual_events,
    unsubscribe_visual_events,
)
from heynova.llm import LocalLLM
from heynova.mcp_client import McpClientManager
from heynova.mcp_server import run_mcp_stdio
from heynova.media import MediaMonitor
from heynova.meeting_copilot import MeetingCopilot
from heynova.menu_dialogs import (
    AppNamesDialog,
    GuideDialog,
    PrivacyDialog,
    ReportProblemDialog,
    WhatNovaCanDoDialog,
    YourSitesDialog,
)
from heynova.music_player import InAppMusicPlayer
from heynova.overlay import DesktopShell
from heynova.pill import FloatingPill
from heynova.pocket_remote import PocketRemoteServer
from heynova.settings_ui import SettingsDialog, SystemCheckDialog
from heynova.setup_wizard import SetupWizardDialog
from heynova.storage import LocalStore
from heynova.stt import LocalSTT
from heynova.theme import apply_app_theme
from heynova.floor import Floor, FloorHooks, FloorLimits, open_reply, SpeakTagScrubber, settle_reply, Signals, read_signals
from heynova.tray import _load_tray_icon, create_tray
from heynova.updater import UpdateDialog, check_for_updates
from heynova.uia_tools import HighlightRingOverlay
from heynova.voice import VoicePlayer
from heynova.win_target import (
    TargetWindow,
    VK_MEDIA_NEXT_TRACK,
    VK_MEDIA_PLAY_PAUSE,
    VK_MEDIA_PREV_TRACK,
    capture_foreground_target,
    insert_text_safely,
    read_selected_text,
    send_virtual_key,
)
from heynova.observability import app_log, get_tracer
from heynova.logging_setup import configure_logging, install_crash_hooks
from heynova.win_boot import (
    SingleInstanceMutex,
    WinBootContext,
    detect_windows_build,
    enable_per_monitor_dpi_v2,
    ensure_windows_platform,
    log_boot_diagnostics,
    parse_cli_flags,
)


class AppController(QObject):
    """Coordinates UI, audio capture, STT, commands, dictation, AI, and reminders."""

    status_signal = Signal(str, str, str)
    level_signal = Signal(float)
    reply_signal = Signal(str)
    wake_signal = Signal(str)
    media_signal = Signal(bool, str, str, str, float)
    hud_signal = Signal(str, str, object)
    teleprompter_signal = Signal(bool)
    confirm_signal = Signal(str, str, object)
    speaking_signal = Signal(bool)
    focus_signal = Signal(int, str)
    stopwatch_signal = Signal(bool)
    followup_signal = Signal()
    standby_signal = Signal()
    highlight_signal = Signal(int, int, int, int, str)
    heart_eyes_signal = Signal()
    emote_signal = Signal(str, int, str, bool, bool)
    cu_step_signal = Signal(int, int, str)
    meeting_signal = Signal(bool, str)
    context_signal = Signal(str, str)
    pocket_clip_signal = Signal(str)
    pocket_cmd_signal = Signal(str)
    stream_start_signal = Signal()
    stream_chunk_signal = Signal(str)
    stream_end_signal = Signal(int)
    visual_event_signal = Signal(object)
    xray_ready_signal = Signal(object)
    teach_ready_signal = Signal(object)
    update_ready_signal = Signal(object, bool)

    def __init__(self, app: QApplication, *, first_launch: bool = False, quiet_launch: bool = False) -> None:
        super().__init__()
        self.app = app
        self._first_launch = first_launch
        self._quiet_launch = quiet_launch
        self.cfg = HeyNovaConfig.load()
        self.store = LocalStore()
        self._speaking = False
        self._standby = False
        self._abort_cu_ev = threading.Event()
        self._auto_tick_running = False
        self._magic_target: TargetWindow | None = None
        set_visual_actions_enabled(self.cfg.live_visual_actions)
        def _on_voice_speaking(active: bool) -> None:
            self.speaking_signal.emit(active)
            # Floor awareness: Nova started/stopped speaking
            if hasattr(self, "router") and self.router and hasattr(self.router, "agent"):
                self.router.agent._floor.nova_speaking(active)

        self.voice = VoicePlayer(
            enabled=self.cfg.voice_enabled,
            language=self.cfg.language,
            on_speaking_changed=_on_voice_speaking,
            on_speaking_level=lambda lvl: self.level_signal.emit(lvl),
            gemini_api_key=self.cfg.gemini_api_key,
            avatar_gender=self.cfg.avatar_gender,
            avatar_persona=self.cfg.avatar_persona,
        )
        self.stt = LocalSTT(model_name=self.cfg.stt_model, language=self.cfg.language)
        self.media = MediaMonitor()
        self.music_player = InAppMusicPlayer()
        self.llm = LocalLLM(
            base_url=self.cfg.llm_base_url,
            model=self.cfg.llm_model,
            timeout_s=self.cfg.llm_timeout_s,
            provider=self.cfg.ai_provider,
            gemini_api_key=self.cfg.gemini_api_key,
            gemini_model=self.cfg.gemini_model,
            gemini_fallback_keys=self.cfg.gemini_fallback_keys,
            local_auto_fallback=self.cfg.local_auto_fallback,
            openai_api_key=self.cfg.openai_api_key,
            openai_model=self.cfg.openai_model,
            anthropic_api_key=self.cfg.anthropic_api_key,
            claude_model=self.cfg.claude_model,
            deepseek_api_key=self.cfg.deepseek_api_key,
            deepseek_model=self.cfg.deepseek_model,
            grok_api_key=self.cfg.grok_api_key,
            grok_model=self.cfg.grok_model,
            mistral_api_key=self.cfg.mistral_api_key,
            mistral_model=self.cfg.mistral_model,
            perplexity_api_key=self.cfg.perplexity_api_key,
            perplexity_model=self.cfg.perplexity_model,
            reasoning_effort=self.cfg.reasoning_effort,
        )
        self.mcp_mgr = McpClientManager(self.cfg.mcp_servers)
        self.meeting_copilot = MeetingCopilot(
            self.llm,
            self._transcribe_audio_any,
            on_transcript=lambda txt: self.meeting_signal.emit(True, txt),
        )
        self.pocket_remote = PocketRemoteServer(
            port=self.cfg.pocket_remote_port,
            pin=self.cfg.pocket_remote_pin,
            on_command=lambda cmd: self.pocket_cmd_signal.emit(cmd),
            on_action=self._handle_pocket_action,
            on_clipboard=lambda txt: self.pocket_clip_signal.emit(txt),
        )
        self.automations = AutomationEngine(self.store, on_trigger=self._on_automation_triggered)
        self.router = CommandRouter(
            self.store,
            self.voice,
            self.llm,
            confirm_cb=self._confirm_from_worker,
            teleprompter_cb=lambda start: self.teleprompter_signal.emit(start),
            media_monitor=self.media,
            music_player=self.music_player,
            focus_cb=lambda mins, lbl: self.focus_signal.emit(mins, lbl),
            stopwatch_cb=lambda start: self.stopwatch_signal.emit(start),
            hud_cb=lambda k, l, v=None: self.hud_signal.emit(k, l, v),
            on_language_changed=self._on_language_changed,
            standby_cb=lambda: self.standby_signal.emit(),
            highlight_cb=lambda x, y, w, h, lbl: self.highlight_signal.emit(x, y, w, h, lbl),
            thank_you_cb=lambda: self.heart_eyes_signal.emit(),
            emote_cb=lambda emo, dur=3800, cap="", open_stage=True, pin_stage=False: self.emote_signal.emit(
                str(emo), int(dur), str(cap), bool(open_stage), bool(pin_stage)
            ),
            step_cb=lambda s, tot, lbl: self.cu_step_signal.emit(s, tot, lbl),
            meeting_cb=self._handle_meeting_cb,
            pocket_cb=self._handle_pocket_cb,
            mcp_mgr=self.mcp_mgr,
            abort_event=self._abort_cu_ev,
            cdp_port=self.cfg.browser_cdp_port,
            rag_folders=self.cfg.rag_folders or ["documents", "desktop"],
            cfg=self.cfg,
            xray_cb=self.open_xray_hud,
            teach_cb=self.open_teach_me,
            jarvis_cb=self._toggle_jarvis_call,
        )
        # Pass config to agent for UI-TARS visual grounding
        if hasattr(self.router, "agent") and self.router.agent:
            self.router.agent.cfg = self.cfg
        self.router.user_title = self.cfg.user_title
        self.router.language = self.cfg.language

        # ── Floor awareness instance ─────────────────────────────────────────
        self._floor = Floor(
            limits=FloorLimits(
                nudge_after_secs=8.0,
                nudge_again_secs=20.0,
                max_nudges=2,
            ),
            hooks=FloorHooks(
                speak=lambda text: self.voice.speak_text(text) if text else None,
                log=lambda msg: app_log().info(f"[floor] {msg}"),
                moment_note=lambda text: self.store.save_moment_note(text) if text else None,
            ),
        )
        # Pass floor to agent for system prompt injection & tag parsing
        if hasattr(self.router, "agent") and self.router.agent:
            self.router.agent._floor = self._floor

        if self.cfg.pill_y is not None and self.cfg.pill_y <= 40:
            self.cfg.pill_x = None
            self.cfg.pill_y = None
            self.cfg.save()

        pos = (
            (self.cfg.pill_x, self.cfg.pill_y)
            if self.cfg.pill_x is not None and self.cfg.pill_y is not None
            else None
        )
        self.pill = FloatingPill(
            opacity=self.cfg.pill_opacity,
            pos=pos,
            idle_tuck=self.cfg.idle_tuck_line,
            show_text_replies=self.cfg.show_text_replies,
            look={
                "notch_shape": self.cfg.notch_shape,
                "notch_color": self.cfg.notch_color,
                "eye_color": self.cfg.eye_color,
                "notch_outfit": self.cfg.notch_outfit,
                "seasonal_looks": "on" if self.cfg.seasonal_looks else "off",
                "song_bar_style": self.cfg.song_bar_style,
                "in_bar_style": self.cfg.in_bar_style,
                "behind_music": self.cfg.behind_music,
            },
        )
        self.pill.set_language_badge(self.cfg.language)
        self.cockpit = create_cockpit_window(self.cfg, self.store)

        self.status_signal.connect(self._on_status_signal)
        self.status_signal.connect(self.cockpit.set_status)
        self.level_signal.connect(self.pill.set_audio_level)
        self.level_signal.connect(self.cockpit.set_audio_level)
        self.reply_signal.connect(self.pill.show_reply)
        self.reply_signal.connect(self.cockpit.show_reply)
        self.wake_signal.connect(self._on_wake_triggered)
        self.media_signal.connect(self.pill.update_media)
        self.media_signal.connect(self.cockpit.update_media)
        self.hud_signal.connect(self.pill.show_hud)
        self.teleprompter_signal.connect(self._handle_teleprompter)
        self.confirm_signal.connect(self._show_confirm_dialog)
        self.speaking_signal.connect(self._on_speaking_changed)
        self.focus_signal.connect(
            lambda mins, lbl: self.pill.start_focus_timer(mins, lbl) if mins > 0 else self.pill.stop_focus_timer()
        )
        self.stopwatch_signal.connect(lambda start: self.pill.start_stopwatch() if start else self.pill.stop_stopwatch())
        self._highlight_ring = HighlightRingOverlay()
        self._visual_overlay = VisualActionOverlay()
        self._shell: DesktopShell | None = (
            DesktopShell(on_stop=self._abort_computer_use) if os.name == "nt" else None
        )
        self._shell_hide_timer: threading.Timer | None = None
        self._shell_hide_lock = threading.Lock()
        self._shell_step = 0
        self._shell_max_steps = 0
        self._shell_task = ""
        self._word_preview = LiveWordTypewriterWindow()
        self._xray_overlay = XRayHudOverlay()
        self._xray_overlay.action_requested.connect(self._on_text_command)
        self._teach_overlay = TeachMeOverlay()
        self.xray_ready_signal.connect(lambda items: self._xray_overlay.show_xray(items))
        self.teach_ready_signal.connect(lambda steps: self._teach_overlay.start_walkthrough(steps))
        self.update_ready_signal.connect(self._on_update_result)
        self._jarvis_call = JarvisLiveCallSession(
            cfg=self.cfg,
            llm=self.llm,
            voice=self.voice,
            transcribe_fn=self._transcribe_audio,
            router=self.router,
            on_status=lambda m, t, s: self.status_signal.emit(m, t, s),
            on_level=lambda lv: self.level_signal.emit(lv),
            on_reply=lambda r: self.reply_signal.emit(r),
            on_ended=lambda: self._wake_listener.pause(False) if self.cfg.wake_word_enabled else None,
        )
        self._visual_sub = self._handle_visual_bus_event
        subscribe_visual_events(self._visual_sub)
        self.visual_event_signal.connect(self._on_visual_event)
        self.highlight_signal.connect(self._highlight_ring.show_target)
        self.heart_eyes_signal.connect(self.pill.trigger_heart_eyes)
        self.emote_signal.connect(self.pill.trigger_emotion)
        self.cu_step_signal.connect(self._on_cu_step)
        self.meeting_signal.connect(self.pill.show_meeting_copilot)
        self.context_signal.connect(self.pill.set_foreground_context)
        self.context_signal.connect(self.cockpit.set_foreground_context)
        self.pocket_clip_signal.connect(lambda txt: (self.app.clipboard().setText(txt), self.pill.show_reply("Beamed from Phone to PC Clipboard!", duration_ms=4000)))
        self.pocket_cmd_signal.connect(self._on_text_command)
        self.stream_start_signal.connect(self.pill.stream_reply_start)
        self.stream_start_signal.connect(self.cockpit.stream_reply_start)
        self.stream_chunk_signal.connect(self.pill.stream_reply_chunk)
        self.stream_chunk_signal.connect(self.cockpit.stream_reply_chunk)
        self.stream_end_signal.connect(self.pill.stream_reply_finish)
        self.stream_end_signal.connect(lambda _ms: self.cockpit.stream_reply_finish())

        self.cockpit.command_submitted.connect(self._on_text_command)
        self.cockpit.voice_requested.connect(lambda: self.toggle_mode("command"))
        self.cockpit.dictate_requested.connect(lambda: self.toggle_mode("dictate"))
        self.cockpit.write_requested.connect(lambda: self.toggle_mode("write"))
        self.cockpit.magic_paste_requested.connect(self._open_clipboard_studio)
        self.cockpit.meeting_requested.connect(self._toggle_meeting_copilot)
        self.cockpit.pocket_requested.connect(self._toggle_pocket_remote)
        self.cockpit.open_memory_requested.connect(lambda: self.open_dashboard(initial_tab=4))
        self.cockpit.open_skills_requested.connect(self.open_capabilities)
        self.cockpit.open_soul_requested.connect(lambda: self.open_dashboard(initial_tab=7))
        self.cockpit.open_settings_requested.connect(self.open_settings)
        self.cockpit.open_xray_requested.connect(lambda: self.open_xray_hud(""))
        self.cockpit.open_teach_requested.connect(self._prompt_teach_me)
        self.cockpit.open_canvas_requested.connect(self.open_canvas)
        self.cockpit.open_dashboard_requested.connect(self.open_dashboard)
        self.cockpit.open_tour_requested.connect(self.open_setup_tour)
        self.cockpit.open_feedback_requested.connect(self.open_report)
        self.cockpit.new_chat_requested.connect(self.start_new_chat)
        self.cockpit.toggle_pill_requested.connect(self._toggle_floating_pill)
        self.cockpit.overlay_demo_requested.connect(self._preview_desktop_shell)
        self.cockpit.theme_changed.connect(self._on_cockpit_theme_changed)
        self.cockpit.thinking_toggled.connect(self._on_cockpit_thinking_toggled)
        self.followup_signal.connect(lambda: self.toggle_mode("command", is_followup=True))
        self.standby_signal.connect(lambda: self.enter_standby(say_goodbye=False))

        self.app.clipboard().dataChanged.connect(self._on_clipboard_changed)

        self.pill.mode_requested.connect(self.toggle_mode)
        self.pill.text_command_submitted.connect(self._on_text_command)
        self.pill.dashboard_requested.connect(self.open_dashboard)
        self.pill.history_requested.connect(lambda: self.open_dashboard(initial_tab=4))
        self.pill.new_chat_requested.connect(self.start_new_chat)
        self.pill.capabilities_requested.connect(self.open_capabilities)
        self.pill.sites_requested.connect(self.open_sites)
        self.pill.apps_requested.connect(self.open_apps)
        self.pill.guide_requested.connect(self.open_guide)
        self.pill.privacy_requested.connect(self.open_privacy)
        self.pill.report_requested.connect(self.open_report)
        self.pill.settings_requested.connect(self.open_settings)
        self.pill.system_check_requested.connect(self.open_system_check)
        self.pill.exit_requested.connect(lambda: self.enter_standby(say_goodbye=True))
        self.pill.teleprompter_requested.connect(lambda: self._handle_teleprompter(True))
        self.pill.canvas_requested.connect(self.open_canvas)
        self.pill.xray_requested.connect(lambda: self.open_xray_hud(""))
        self.pill.jarvis_call_requested.connect(lambda: self._toggle_jarvis_call(None))
        self.pill.teach_me_requested.connect(self._prompt_teach_me)
        self.pill.clipboard_requested.connect(self._open_clipboard_studio)
        self.pill.meeting_requested.connect(self._toggle_meeting_copilot)
        self.pill.pocket_requested.connect(self._toggle_pocket_remote)
        self.pill.drop_action_requested.connect(self._handle_drop_action)
        self.pill.magic_paste_requested.connect(self._handle_magic_paste)
        self.pill.abort_computer_use_requested.connect(self._abort_computer_use)
        self.pill.focus_finished.connect(self._on_focus_finished)
        self.pill.media_action_requested.connect(self._handle_media_action)
        self.pill.position_changed.connect(self._save_position)
        self.pill.look_changed.connect(self._on_look_changed)

        self.tray = create_tray(
            self.app,
            self.pill,
            ASSETS_DIR,
            on_show=self.wake_from_standby,
            on_standby=lambda: self.enter_standby(say_goodbye=True),
            on_type_command=self.pill.toggle_text_bar,
            on_dashboard=self.open_dashboard,
            on_settings=self.open_settings,
            on_system_check=self.open_system_check,
            on_check_updates=lambda: self.open_update_check(silent=False),
            on_exit=self.shutdown,
        )

        self.hotkeys = HotkeyManager(
            {
                "command": self.cfg.hotkeys.command,
                "dictate": self.cfg.hotkeys.dictate,
                "write": self.cfg.hotkeys.write,
                "type_bar": self.cfg.hotkeys.type_bar,
                "magic_paste": self.cfg.hotkeys.magic_paste,
                "xray_hud": self.cfg.hotkeys.xray_hud,
                "jarvis_call": self.cfg.hotkeys.jarvis_call,
            }
        )
        self.hotkeys.triggered.connect(self._on_hotkey)
        self.hotkeys.start()
        if self.cfg.pocket_remote_enabled:
            self.pocket_remote.start()

        self._recorder: SpeechRecorder | None = None
        self._busy = False
        self._wake_listener = WakeWordListener(
            stt=self.stt,
            wake_phrase=self.cfg.wake_phrase,
            device=self.cfg.mic_device,
            noise_gate=self.cfg.noise_gate,
            vad_threshold=self.cfg.vad_threshold,
            transcribe_fn=self._transcribe_audio_any,
            on_wake=lambda rem: self.wake_signal.emit(rem),
        )
        if self.cfg.wake_word_enabled:
            self._wake_listener.start()

        self._last_ac_plugged: bool | None = None
        self._hidden_for_fullscreen = False
        self._reminder_timer = QTimer(self)
        self._reminder_timer.timeout.connect(self._check_reminders)
        self._reminder_timer.start(2000)

        # ── Floor awareness: periodic check for proactive nudging (every 2s) ─────
        self._floor_timer = QTimer(self)
        self._floor_timer.timeout.connect(self._check_floor_due)
        self._floor_timer.start(2000)

        self._media_running = True
        threading.Thread(target=self._media_poll_loop, daemon=True).start()

        if self._quiet_launch and not self._first_launch:
            self._standby = True
            self.pill.hide()
            self.cockpit.hide()
        else:
            self.pill.show()
            if self.cfg.show_cockpit_on_launch:
                self.cockpit.show()
        if self._shell is not None:
            self._shell.start()
        threading.Thread(target=self._warmup_models, daemon=True).start()
        if self.cfg.auto_check_updates and (time.time() - float(self.cfg.auto_update_last_checked_ts or 0.0)) >= 86400:
            QTimer.singleShot(5000, lambda: self.open_update_check(silent=True))
        if self._first_launch:
            QTimer.singleShot(520, self._show_first_launch_welcome)

    def _show_first_launch_welcome(self) -> None:
        title = " Sir" if self.cfg.user_title == "sir" else (" Ma'am" if self.cfg.user_title == "maam" else "")
        wake_tip = 'say "Hey Nova"' if self.cfg.wake_word_enabled else "press Ctrl+Alt+Space"
        self.pill.show_reply(
            f"Welcome{title}! HeyNova is docked at the top — {wake_tip} or hover here anytime.",
            duration_ms=7500,
        )
        if self.cfg.voice_enabled:
            self.voice.speak_text(f"Welcome{title}. HeyNova is ready at the top of your screen.")

    def _on_hotkey(self, action: str) -> None:
        self._standby = False
        # Instant voice barge-in if Nova is currently speaking
        self.voice.barge_in()
        if not self.cfg.wake_word_enabled:
            self._wake_listener.stop()
        self._hidden_for_fullscreen = False
        self.pill.show()
        self.pill.raise_()
        if action == "type_bar":
            self.pill.toggle_text_bar()
        elif action == "magic_paste":
            self._open_clipboard_studio()
        elif action == "xray_hud":
            self.open_xray_hud("")
        elif action == "jarvis_call":
            self._toggle_jarvis_call(None)
        else:
            self.toggle_mode(action)

    def _on_text_command(self, text: str) -> None:
        if self._busy:
            return
        self._busy = True
        self._abort_cu_ev.clear()
        self.voice.stop_speaking()
        threading.Thread(
            target=self._run_text_command_worker, args=(text,), daemon=True
        ).start()

    def _on_emo_action(self, action: str) -> None:
        if action == "sing_song":
            self.voice.stop_speaking()
            if self._busy:
                return
            self._on_text_command("sing a song")

    def _run_text_command_worker(self, text: str) -> None:
        try:
            self._run_command_text(text)
        except Exception as exc:
            self.voice.play_cue("cannot")
            self.reply_signal.emit(f"Command failed: {exc}")
        finally:
            self._busy = False
            self.status_signal.emit("idle", "HeyNova", "speaking" if self._speaking else "idle")

    def _on_clipboard_changed(self) -> None:
        text = self.app.clipboard().text()
        if text:
            self.store.save_clipboard_entry(text)

    def _maybe_resume_wake(self) -> None:
        if (
            not self._busy
            and not self._speaking
            and not self.voice.is_speaking
            and self.voice._queue.empty()
            and (self.cfg.wake_word_enabled or self._standby)
        ):
            self._wake_listener.pause(False)

    def _on_status_signal(self, mode: str, text: str, badge_state: str) -> None:
        if badge_state == "idle" and (self._speaking or not self.voice._queue.empty()):
            self.pill.set_status("idle", "HeyNova", "speaking")
        else:
            self.pill.set_status(mode, text, badge_state)
            if badge_state == "idle":
                QTimer.singleShot(250, self._maybe_resume_wake)

    def _on_speaking_changed(self, active: bool) -> None:
        self._speaking = bool(active)
        if active:
            self._wake_listener.pause(True)
            self.pill.set_status("idle", "HeyNova", "speaking")
        elif not self._busy and self.voice._queue.empty():
            self.pill.set_status("idle", "HeyNova", "idle")
            QTimer.singleShot(260, self._maybe_resume_wake)
            if self.cfg.auto_follow_up and not self._standby:
                QTimer.singleShot(300, self.followup_signal.emit)

    def _confirm_from_worker(self, title: str, message: str) -> bool:
        result_box = {"ok": False, "ev": threading.Event()}
        self.confirm_signal.emit(title, message, result_box)
        result_box["ev"].wait(timeout=60)
        return bool(result_box["ok"])

    def _show_confirm_dialog(self, title: str, message: str, result_box: dict) -> None:
        ans = QMessageBox.question(
            self.pill,
            title,
            message,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        result_box["ok"] = ans == QMessageBox.StandardButton.Yes
        result_box["ev"].set()

    def _handle_teleprompter(self, start: bool) -> None:
        if start:
            text = self.app.clipboard().text().strip()
            if not text:
                entered, ok = QInputDialog.getMultiLineText(
                    self.pill,
                    "Teleprompter Script",
                    "Paste or type the script you want on your private Teleprompter:",
                    "",
                )
                if not ok or not entered.strip():
                    return
                text = entered.strip()
            self.pill.start_teleprompter(text)
        else:
            self.pill.stop_teleprompter()

    def _handle_media_action(self, action: str) -> None:
        if self.music_player.is_active():
            if action == "stop":
                self.music_player.stop()
                return
            if action == "play_pause":
                self.music_player.toggle_pause()
                return
            if action == "next" and self.music_player.play_next():
                return
            if action == "prev" and self.music_player.play_prev():
                return
        vk_map = {
            "prev": VK_MEDIA_PREV_TRACK,
            "play_pause": VK_MEDIA_PLAY_PAUSE,
            "next": VK_MEDIA_NEXT_TRACK,
        }
        if action in vk_map:
            send_virtual_key(vk_map[action])

    def _media_poll_loop(self) -> None:
        last_sig: tuple[bool, str, str, float] | None = None
        inactive_streak = 0
        while self._media_running:
            active = False
            title = ""
            artist = ""
            lyric = ""
            prog = 0.0

            active_mp, mp_title, pos_s, dur_s = self.music_player.get_snapshot()
            if active_mp and mp_title:
                active = True
                title = mp_title
                artist = "HeyNova Stream"
                prog = (pos_s / dur_s) if dur_s > 1.0 else 0.25
                win = self.media.get_lyrics_window(title, artist, dur_s, pos_s)
                lyric = "\n".join(win) if any(win) else ""
            else:
                ms = self.media.poll()
                if ms.active and ms.title and ms.status.lower() in {"playing", "4", ""}:
                    active = True
                    title = ms.title
                    artist = ms.artist
                    prog = (ms.position_s / ms.duration_s) if ms.duration_s > 1.0 else 0.25
                    lyric = "\n".join(ms.lyric_window) if any(ms.lyric_window) else ms.lyric_line

            if active:
                inactive_streak = 0
            else:
                inactive_streak += 1
                if last_sig and last_sig[0] and inactive_streak < 2:
                    time.sleep(1.5)
                    continue

            sig = (active, title, lyric, round(prog, 2))
            if sig != last_sig:
                last_sig = sig
                self.media_signal.emit(active, title, artist, lyric, float(prog))
            time.sleep(1.5 if active else 3.0)

    def _warmup_models(self) -> None:
        if self.cfg.voice_enabled:
            self.voice.preload()
        if self.cfg.ai_provider == "local" or (
            self.cfg.local_auto_fallback and not self.llm._all_gemini_keys()
        ):
            self.llm.try_autostart_llama_server()
            self.llm.try_autostart_ollama()
        # Keep startup ultra-light when Gemini is ready; preload local STT if offline/local mode.
        if (
            self.cfg.stt_mode == "local"
            or self.cfg.ai_provider == "local"
            or (self.cfg.stt_auto_fallback and not self.llm._active_gemini_keys())
        ):
            self.stt.load()

    def _save_position(self, x: int, y: int) -> None:
        if x < 0 or y < 0:
            self.cfg.pill_x = None
            self.cfg.pill_y = None
        else:
            self.cfg.pill_x = x
            self.cfg.pill_y = y
        self.cfg.save()

    def _check_floor_due(self) -> None:
        """Periodic check for proactive floor nudging (every 2s)."""
        if hasattr(self, "_floor") and self._floor:
            busy = self._busy or self._speaking or (hasattr(self, "voice") and self.voice and self.voice._queue and not self.voice._queue.empty())
            action = self._floor.due(busy=busy)
            if action:
                # Proactive nudge triggered — floor.hooks.speak will handle TTS
                app_log().info(f"[floor] proactive nudge: {action}")
                # The floor's speak hook already queues TTS, just log it
                pass

    def _check_reminders(self) -> None:
        for rem in self.store.pop_due_reminders():
            self.voice.play_clip("timer_up")
            self.pill.show_reply(f"Reminder: {rem.text}", duration_ms=10000)

        # Native battery charger plug/unplug HUD notification (zero CPU overhead)
        bat = pc_tools.get_battery_status()
        if bat.get("ok") and bat.get("has_battery"):
            plugged = bool(bat["ac_plugged"])
            pct = int(bat["percent"])
            if self._last_ac_plugged is not None and plugged != self._last_ac_plugged:
                self.pill.show_hud(
                    "power",
                    f"{'Charging' if plugged else 'On battery'} • {pct}%",
                    pct / 100.0,
                )
            self._last_ac_plugged = plugged

        # Auto step aside during fullscreen games/videos/slideshows (unless sleeping in standby)
        if not self._standby:
            if self.cfg.hide_in_fullscreen:
                fs = pc_tools.is_fullscreen_app_active()
                if fs and not self._hidden_for_fullscreen and not self._busy and not self.pill._any_card_open():
                    self._hidden_for_fullscreen = True
                    self.pill.hide()
                elif not fs and self._hidden_for_fullscreen:
                    self._hidden_for_fullscreen = False
                    self.pill.show()
            elif self._hidden_for_fullscreen:
                self._hidden_for_fullscreen = False
                self.pill.show()

        if self._wake_listener._paused.is_set():
            self._maybe_resume_wake()

        # Chameleon foreground context update
        try:
            pill_hwnd = int(self.pill.winId())
            fg = capture_foreground_target(exclude_hwnds={pill_hwnd})
            title = (fg.title if fg else "").strip()
            low_t = title.lower()
            if any(k in low_t for k in ("visual studio code", "vscode", "cursor", "windsurf", "pycharm", "powershell", "terminal", "cmd")):
                cat = "code"
            elif any(k in low_t for k in ("excel", ".xlsx", ".csv")):
                cat = "excel"
            elif any(k in low_t for k in ("chrome", "edge", "firefox", "brave", "opera")):
                cat = "browser"
            elif any(k in low_t for k in ("word", "outlook", "gmail", "notion", "docs")):
                cat = "word_mail"
            else:
                cat = "general"
            short_lbl = title.split(" - ")[-1][:24] if title else ""
            self.context_signal.emit(cat, short_lbl)
        except Exception:
            pass

        # Event-driven Automations Engine tick
        if not self._auto_tick_running:
            self._auto_tick_running = True

            def _tick_auto() -> None:
                try:
                    self.automations.tick()
                finally:
                    self._auto_tick_running = False

            threading.Thread(target=_tick_auto, daemon=True).start()

    def _on_automation_triggered(self, name: str, detail: str, cmd: str) -> None:
        self.reply_signal.emit(f"Automation '{name}' ({detail}): {cmd}")
        self.pocket_cmd_signal.emit(cmd)

    def _open_clipboard_studio(self) -> None:
        pill_hwnd = int(self.pill.winId())
        self._magic_target = capture_foreground_target(exclude_hwnds={pill_hwnd})
        entries = self.store.list_clipboard_history(5)
        self.pill.show_clipboard_studio(entries)

    def _handle_magic_paste(self, mode: str, text: str) -> None:
        if not text.strip():
            self.pill.show_reply("Clipboard is empty.", duration_ms=3500)
            return
        if self._magic_target is None:
            pill_hwnd = int(self.pill.winId())
            self._magic_target = capture_foreground_target(exclude_hwnds={pill_hwnd})

        if mode == "raw":
            insert_text_safely(self._magic_target, text)
            return

        prompts = {
            "markdown_table": "Convert the following data into a clean Markdown table. Return ONLY the table.",
            "json": "Convert or format the following text into valid pretty JSON. Return ONLY JSON.",
            "tsv": "Convert the following text/data into clean tab-separated (TSV) rows ready to paste into Excel. Return ONLY the TSV.",
            "polish": "Fix grammar, spelling, and formatting cleanly while preserving meaning. Return ONLY the edited text.",
            "summarize": "Summarize the following text into 2-4 crisp bullet points. Return ONLY the summary.",
        }
        sys_p = prompts.get(mode, prompts["polish"])

        def _worker() -> None:
            self.status_signal.emit("write", "Magic Paste...", "thinking")
            transformed = self.llm.chat(sys_p, text[:6000], max_tokens=700)
            out = transformed.strip() if transformed else text
            ok, msg = insert_text_safely(self._magic_target, out)
            if ok:
                self.voice.play_cue("done")
                self.reply_signal.emit(f"Magic Paste ({mode}) inserted.")
            else:
                self.app.clipboard().setText(out)
                self.reply_signal.emit(f"Copied Magic Paste ({mode}) — {msg}")
            self.status_signal.emit("idle", "HeyNova", "speaking" if self._speaking else "idle")

        threading.Thread(target=_worker, daemon=True).start()

    def _handle_drop_action(self, action: str, item_val: str) -> None:
        p = Path(item_val)
        is_file = p.exists()
        all_paths = list(self.pill._dropped_paths or ([item_val] if is_file else []))
        if action == "open" and is_file:
            os.startfile(str(p))  # noqa: S606
            return
        if action == "save_note":
            self.store.add_note(item_val)
            self.pill.show_reply("Saved dropped item to Notes!", duration_ms=4000)
            return
        if action == "canvas":
            txt = ""
            if is_file and p.is_file():
                try:
                    txt = p.read_text(encoding="utf-8", errors="ignore")[:24000]
                except Exception:
                    txt = ""
            else:
                txt = item_val
            dlg = CanvasStudioDialog(
                self.store,
                llm=self.llm,
                initial_title=p.name if is_file else "Dropped Canvas",
                initial_content=txt,
                project_id=self.cfg.active_project_id,
                parent=self.pill,
            )
            dlg.exec()
            return
        if action == "images_pdf":
            from heynova import apex_tools

            imgs = [x for x in all_paths if Path(x).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}]
            if p.is_dir():
                imgs = [str(f) for f in sorted(p.iterdir()) if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}]
            if imgs:
                res_pdf = apex_tools.images_to_pdf(image_paths=imgs, open_after=True)
                self.pill.show_reply(f"Created PDF from {len(imgs)} image(s): {res_pdf.get('path', '')}")
                return
        if action == "organize_folder" and p.is_dir():
            self._on_text_command(f"organize folder '{item_val}'")
            return
        if action == "find_duplicates" and p.is_dir():
            self._on_text_command(f"find duplicate files in '{item_val}'")
            return
        if action == "index_brain":
            self._on_text_command(f"index '{p.parent if p.is_file() else item_val}' into my second brain")
            return
        if action == "make_pptx":
            list_str = ", ".join(all_paths[:8]) if len(all_paths) > 1 else item_val
            self._on_text_command(f"make a polished PowerPoint presentation summarizing {list_str}")
            return
        if action == "deep_research":
            self._on_text_command(f"deep research on {item_val}")
            return
        cmd_map = {
            "summarize": f"summarize and explain '{', '.join(all_paths[:6])}'" if is_file else f"summarize this: {item_val}",
            "ocr": f"extract text and explain image '{item_val}'",
            "palette": f"extract color palette from image '{item_val}'",
            "to_excel": f"convert '{item_val}' to xlsx",
            "review_code": f"read '{item_val}' and find any bugs or improvements",
            "transcribe": f"read or inspect '{item_val}'",
            "translate": f"translate this to English: {item_val}",
        }
        prompt = cmd_map.get(action, f"inspect '{item_val}'")
        self._on_text_command(prompt)

    def _handle_meeting_cb(self, action: str, question: str) -> dict[str, object]:
        if action == "start":
            ok, msg = self.meeting_copilot.start(self.cfg.mic_device)
            self.meeting_signal.emit(ok, msg)
            return {"ok": ok, "message": msg}
        if action == "stop":
            self.meeting_copilot.stop()
            res = self.meeting_copilot.summarize_and_extract()
            for t in res.get("tasks") or []:
                self.store.add_task(str(t))
            if res.get("summary"):
                self.store.add_note(f"Meeting Summary:\n{res['summary']}")
            self.meeting_signal.emit(False, "")
            return res
        if action == "ask":
            ans = self.meeting_copilot.ask_question(question)
            return {"ok": True, "answer": ans}
        return {"ok": False, "error": f"Unknown meeting action: {action}"}

    def _toggle_meeting_copilot(self) -> None:
        if self.meeting_copilot.is_running:
            self._on_text_command("stop meeting copilot")
        else:
            self._on_text_command("start meeting copilot")

    def _handle_pocket_cb(self, action: str) -> dict[str, object]:
        if action == "start":
            res = self.pocket_remote.start()
            if res.get("ok"):
                self.cfg.pocket_remote_enabled = True
                self.cfg.pocket_remote_pin = str(res.get("pin") or "")
                self.cfg.save()
            return res
        self.pocket_remote.stop()
        self.cfg.pocket_remote_enabled = False
        self.cfg.save()
        return {"ok": True, "message": "Pocket Remote stopped."}

    def _toggle_pocket_remote(self) -> None:
        if self.pocket_remote.is_running:
            self._handle_pocket_cb("stop")
            self.pill.show_reply("Pocket Remote stopped.", duration_ms=4000)
        else:
            res = self._handle_pocket_cb("start")
            if res.get("ok"):
                self.pill.show_reply(f"Pocket Remote: {res.get('url')}\nPIN: {res.get('pin')}", duration_ms=10000)
            else:
                self.pill.show_reply(str(res.get("error") or "Failed to start Pocket Remote."))

    def _handle_pocket_action(self, action: str) -> None:
        from heynova.win_target import VK_VOLUME_DOWN, VK_VOLUME_MUTE, VK_VOLUME_UP

        if action in {"prev", "play_pause", "next"}:
            self._handle_media_action(action)
        elif action == "vol_up":
            send_virtual_key(VK_VOLUME_UP)
        elif action == "vol_down":
            send_virtual_key(VK_VOLUME_DOWN)
        elif action == "mute":
            send_virtual_key(VK_VOLUME_MUTE)
        elif action == "slide_next":
            pc_tools.press_shortcut_key("right")
        elif action == "slide_prev":
            pc_tools.press_shortcut_key("left")

    def _transcribe_audio(self, audio, allow_lazy_load: bool = True) -> tuple[str, str | None]:
        """Transcribe speech with Gemini Audio and automatic fallback to Local ONNX STT."""
        gemini_err: str | None = None
        if (
            self.cfg.stt_mode == "gemini"
            and self.cfg.ai_provider != "local"
            and self.llm._active_gemini_keys()
        ):
            text = self.llm.transcribe_audio(audio, language=self.cfg.language) or ""
            if text:
                return text, None
            gemini_err = self.llm.last_error

        should_use_local = (
            self.cfg.stt_mode == "local"
            or self.cfg.ai_provider == "local"
            or self.cfg.stt_auto_fallback
        )
        if should_use_local and (
            allow_lazy_load or self.stt._model is not None or self.cfg.stt_mode == "local"
        ):
            text = self.stt.transcribe(audio)
            if text:
                return text, None
            return "", self.stt.last_error or gemini_err
        return "", gemini_err

    def _transcribe_audio_any(self, audio) -> str:
        text, _err = self._transcribe_audio(
            audio,
            allow_lazy_load=bool(
                self.cfg.stt_mode == "local"
                or self.cfg.ai_provider == "local"
                or (self.cfg.stt_auto_fallback and not self.llm._active_gemini_keys())
            ),
        )
        return text

    def _on_language_changed(self, code: str) -> None:
        self.cfg.language = code
        self.stt.language = code
        self.voice.language = code
        self.pill.set_language_badge(code)
        self.cfg.save()

    def wake_from_standby(self) -> None:
        self._standby = False
        if not self.cfg.wake_word_enabled:
            self._wake_listener.stop()
        self._hidden_for_fullscreen = False
        self.pill._startup_peek = True
        self.pill._startup_peek_timer.start(2800)
        self.pill._sync_notch_layout(animate=True)
        self.pill.showNormal()
        self.pill.raise_()
        self.pill._ensure_topmost()
        if self.cfg.show_cockpit_on_launch:
            self.cockpit.showNormal()
            self.cockpit.raise_()

    def enter_standby(self, say_goodbye: bool = True) -> None:
        self._standby = True
        self._busy = False
        self._hidden_for_fullscreen = False
        if self._recorder is not None:
            self._recorder.stop()
        mega_tools.stop_ambient_sound()
        self.music_player.stop()
        self.pill._close_menu_panel()
        self.pill.hide_reply()
        self.pill.text_bar_card.setVisible(False)
        self.pill.hide()
        self.cockpit.hide()
        if say_goodbye:
            self.voice.stop_speaking()
            self.voice.speak_text("Goodbye! Say Hey Nova anytime to wake me.")
        self._wake_listener.start()
        self._wake_listener.pause(False)

    def _on_wake_triggered(self, remainder: str) -> None:
        if self._busy:
            self._maybe_resume_wake()
            return
        self.wake_from_standby()
        self.voice.stop_speaking()
        if remainder:
            self._busy = True
            self._wake_listener.pause(True)
            threading.Thread(
                target=self._run_wake_command_worker, args=(remainder,), daemon=True
            ).start()
        else:
            self.toggle_mode("command", play_wake_cue=True)

    def _run_wake_command_worker(self, remainder: str) -> None:
        try:
            self._run_command_text(remainder)
        except Exception as exc:
            self.voice.play_cue("cannot")
            self.reply_signal.emit(f"Command failed: {exc}")
        finally:
            self._busy = False
            self.status_signal.emit("idle", "HeyNova", "speaking" if self._speaking else "idle")

    def toggle_mode(
        self, mode: str, is_followup: bool = False, play_wake_cue: bool = False
    ) -> None:
        if self._recorder is not None:
            self._recorder.stop()
            return
        if self._busy:
            return

        self._standby = False
        pill_hwnd = int(self.pill.winId())
        target = capture_foreground_target(exclude_hwnds={pill_hwnd})
        self._hidden_for_fullscreen = False
        self.pill.show()
        self._busy = True
        self._wake_listener.pause(True)
        self.voice.stop_speaking()
        if play_wake_cue:
            self.voice.play_cue("wake")

        threading.Thread(
            target=self._run_voice_session, args=(mode, target, is_followup), daemon=True
        ).start()

    def _run_voice_session(
        self, mode: str, target: TargetWindow | None, is_followup: bool = False
    ) -> None:
        t_start = time.perf_counter()
        try:
            self.status_signal.emit(mode, f"Listening ({mode})...", "listening")
            recorder = SpeechRecorder(
                device=self.cfg.mic_device,
                vad_threshold=self.cfg.vad_threshold,
                noise_gate=self.cfg.noise_gate,
                use_high_pass=self.cfg.high_pass_filter,
                silence_ms=self.cfg.silence_ms,
                max_seconds=30.0 if mode == "dictate" else (5.0 if is_followup else 10.0),
            )
            self._recorder = recorder
            t0 = time.perf_counter()
            audio = recorder.record(on_level=lambda lvl: self.level_signal.emit(lvl))
            t_rec = time.perf_counter() - t0
            self._recorder = None
            app_log().info("Recorded %.2fs audio in %.2fs", audio.size / 16000, t_rec)

            if audio.size == 0:
                if not is_followup:
                    self.voice.play_cue("not_heard")
                    self.reply_signal.emit("Didn't hear anything.")
                return

            self.status_signal.emit(mode, "Transcribing...", "thinking")
            t1 = time.perf_counter()
            transcript, err = self._transcribe_audio(audio, allow_lazy_load=True)
            t_stt = time.perf_counter() - t1
            app_log().info("Transcribed '%s' in %.2fs", transcript, t_stt)
            if not transcript:
                self.voice.play_cue("not_heard")
                self.reply_signal.emit(err or "Could not transcribe speech.")
                return

            # Floor awareness: user spoke, notify floor
            if hasattr(self, "_floor") and self._floor:
                self._floor.heard()

            t2 = time.perf_counter()
            if mode == "dictate":
                self._handle_dictate(transcript, target)
            elif mode == "write":
                self._handle_write(transcript, target)
            else:
                self._run_command_text(transcript)
            t_act = time.perf_counter() - t2
            t_tot = time.perf_counter() - t_start
            app_log().info("Action/AI took %.2fs (total=%.2fs)", t_act, t_tot)
        except Exception as exc:
            self.voice.play_cue("cannot")
            self.reply_signal.emit(f"Voice action error: {exc}")
        finally:
            self._recorder = None
            self._busy = False
            self.status_signal.emit("idle", "HeyNova", "speaking" if self._speaking else "idle")

    def _run_command_text(self, transcript: str) -> None:
        self.status_signal.emit("command", "Working...", "thinking")
        result = self.router.execute(transcript)
        self.store.log_turn("command", transcript, result.reply)
        has_rich_content = (
            "```" in result.reply
            or "Pocket Remote" in result.reply
            or "Second Brain" in result.reply
            or "http://" in result.reply
            or "https://" in result.reply
        )
        if self.cfg.show_text_replies and ((not result.ok) or (not self.voice.enabled) or has_rich_content):
            if self.cfg.streaming_replies and len(result.reply) > 40 and result.ok:
                self.stream_start_signal.emit()
                words = result.reply.split(" ")
                buf = []
                for idx, w in enumerate(words):
                    buf.append(w)
                    if len(buf) >= 3 or idx == len(words) - 1:
                        piece = " ".join(buf) + (" " if idx < len(words) - 1 else "")
                        self.stream_chunk_signal.emit(piece)
                        buf.clear()
                        time.sleep(0.018)
                self.stream_end_signal.emit(9500)
            else:
                self.reply_signal.emit(result.reply)

    def _on_focus_finished(self, label: str) -> None:
        self.voice.play_clip("timer_up")
        self.pill.show_reply(f"{label} timer finished!", duration_ms=10000)

    def _handle_dictate(self, transcript: str, target: TargetWindow | None) -> None:
        self.status_signal.emit("dictate", "Formatting...", "thinking")
        formatted = format_dictation(
            transcript,
            self.cfg.dictation_mode,
            self.llm,
            dictionary=self.store.get_dictionary(),
            snippets=self.store.get_snippets(),
            window_title=target.title if target else "",
            language=self.cfg.language,
            app_styles=self.cfg.app_dictation_styles,
        )
        ok, msg = insert_text_safely(target, formatted)
        self.store.log_turn("dictate", transcript, formatted if ok else msg)
        if ok:
            self.voice.play_cue("done")
            self.reply_signal.emit(f"Dictated: {formatted[:120]}")
        else:
            self.voice.play_cue("cannot")
            self.reply_signal.emit(msg)

    def _handle_write(self, instruction: str, target: TargetWindow | None) -> None:
        self.status_signal.emit("write", "Writing...", "thinking")
        selected = read_selected_text(target)
        if selected:
            prompt = f"Instruction: {instruction}\n\nSelected text:\n{selected}"
            sys_prompt = "Rewrite the selected text according to the instruction. Return only the rewritten text."
        else:
            prompt = instruction
            sys_prompt = "Write clean, ready-to-paste text matching the user's request. Return only the text."

        draft = self.llm.chat(sys_prompt, prompt, max_tokens=600)
        if not draft:
            self.voice.play_cue("cannot")
            self.reply_signal.emit("Write mode needs a Gemini API key or local AI server (Settings).")
            return

        ok, msg = insert_text_safely(target, draft)
        self.store.log_turn("write", instruction, draft if ok else msg)
        if ok:
            self.voice.play_cue("done")
            self.reply_signal.emit("Inserted AI draft.")
        else:
            self.voice.play_cue("cannot")
            self.reply_signal.emit(msg)

    def _on_look_changed(self, look: dict[str, str]) -> None:
        self.cfg.notch_shape = look.get("notch_shape", self.cfg.notch_shape)
        self.cfg.notch_color = look.get("notch_color", self.cfg.notch_color)
        self.cfg.eye_color = look.get("eye_color", self.cfg.eye_color)
        self.cfg.notch_outfit = look.get("notch_outfit", self.cfg.notch_outfit)
        if "seasonal_looks" in look:
            self.cfg.seasonal_looks = look["seasonal_looks"] != "off"
        self.cfg.song_bar_style = look.get("song_bar_style", self.cfg.song_bar_style)
        self.cfg.in_bar_style = look.get("in_bar_style", self.cfg.in_bar_style)
        self.cfg.behind_music = look.get("behind_music", self.cfg.behind_music)
        self.cfg.save()

    def open_dashboard(self, initial_tab: int = 0) -> None:
        dlg = DashboardDialog(
            self.store,
            parent=self.pill,
            initial_tab=initial_tab,
            cfg=self.cfg,
            llm=self.llm,
        )
        dlg.exec()

    def open_canvas(self) -> None:
        dlg = CanvasStudioDialog(
            self.store,
            llm=self.llm,
            project_id=self.cfg.active_project_id,
            parent=self.pill,
        )
        dlg.exec()

    def open_xray_hud(self, focus_goal: str = "") -> None:
        self.reply_signal.emit("🔍 Scanning screen with X-Ray Vision...")

        def _worker() -> None:
            items = analyze_screen_for_xray(self.llm, focus_goal=focus_goal)
            self.xray_ready_signal.emit(items)

        threading.Thread(target=_worker, daemon=True).start()

    def _prompt_teach_me(self) -> None:
        goal, ok = QInputDialog.getText(
            self.pill,
            "Teach Me Spotlight Coach",
            "What do you want Nova to guide you through on screen?\n(e.g. 'Export as PDF', 'Create a pivot table', 'Open Developer Settings')",
        )
        if ok and goal.strip():
            self.open_teach_me(goal.strip())

    def open_teach_me(self, goal: str) -> None:
        self.reply_signal.emit(f"🎯 Preparing interactive guide for: {goal}...")

        def _worker() -> None:
            steps = plan_teach_me_steps(self.llm, goal)
            self.teach_ready_signal.emit(steps)

        threading.Thread(target=_worker, daemon=True).start()

    def _toggle_jarvis_call(self, enable: bool | None = None) -> None:
        want = (not self._jarvis_call.is_running) if enable is None else bool(enable)
        if want:
            if self._wake_listener is not None:
                self._wake_listener.pause(True)
            self._jarvis_call.start()
        else:
            self._jarvis_call.stop()
            self.reply_signal.emit("Jarvis Live Call ended.")

    def start_new_chat(self) -> None:
        self.router.clear_chat_context()
        self.pill.hide_reply()
        if not self.pill.text_bar_card.isVisible():
            self.pill.toggle_text_bar()
        else:
            self.pill.activateWindow()
            self.pill.text_input.setFocus()

    def open_capabilities(self) -> None:
        dlg = WhatNovaCanDoDialog(self._on_text_command, parent=self.pill)
        dlg.exec()

    def open_sites(self) -> None:
        dlg = YourSitesDialog(self.store, parent=self.pill)
        dlg.exec()

    def open_apps(self) -> None:
        dlg = AppNamesDialog(self.store, parent=self.pill)
        dlg.exec()

    def open_guide(self) -> None:
        dlg = GuideDialog(self.open_setup_tour, parent=self.pill)
        dlg.exec()

    def open_setup_tour(self) -> None:
        wiz = create_first_contact_dialog(self.cfg, parent=self.pill)
        if wiz.exec() == wiz.DialogCode.Accepted:
            self._apply_settings()

    def open_privacy(self) -> None:
        dlg = PrivacyDialog(self.store, on_cleared=self.router.clear_chat_context, parent=self.pill)
        dlg.exec()

    def open_report(self) -> None:
        dlg = ReportProblemDialog(self.cfg, self.store, on_system_check=self.open_system_check, parent=self.pill)
        dlg.exec()

    def _on_cu_step(self, step: int, total: int, label: str) -> None:
        self._shell_step = int(step or 0)
        self._shell_max_steps = int(total or 0)
        self._shell_task = str(label or "")
        self.pill.set_computer_use_step(step, total, label)
        self.cockpit.append_tool_step(step, total, label)

    def _toggle_floating_pill(self) -> None:
        if self.pill.isVisible():
            self.pill.hide()
        else:
            self.pill.show()
            self.pill.raise_()

    def _on_cockpit_theme_changed(self, theme_id: str) -> None:
        self.cfg.cockpit_theme = theme_id
        self.cfg.save()

    def _on_cockpit_thinking_toggled(self, enabled: bool) -> None:
        self.cfg.reasoning_effort = "high" if enabled else "standard"
        self.llm.reasoning_effort = self.cfg.reasoning_effort
        self.cfg.save()

    def _preview_desktop_shell(self) -> None:
        if self._shell is None:
            return
        self._shell.set_state(
            phase="running",
            task="Desktop Shell Preview",
            step=1,
            max_steps=3,
            thought="Capture-excluded Aura, Comet & HUD active",
        )
        self._schedule_shell_hide(3.2)

    def _cancel_shell_hide(self) -> None:
        with self._shell_hide_lock:
            if self._shell_hide_timer is not None:
                self._shell_hide_timer.cancel()
                self._shell_hide_timer = None

    def _schedule_shell_hide(self, delay_s: float = 1.8) -> None:
        self._cancel_shell_hide()
        if self._shell is None:
            return
        shell = self._shell

        def _do_hide() -> None:
            with self._shell_hide_lock:
                self._shell_hide_timer = None
            shell.hide()

        timer = threading.Timer(delay_s, _do_hide)
        timer.daemon = True
        with self._shell_hide_lock:
            self._shell_hide_timer = timer
        timer.start()

    def _bridge_visual_to_shell(self, evt: dict[str, object]) -> None:
        if self._shell is None:
            return
        kind = str(evt.get("kind") or "")
        if kind in {"word_start", "word_chunk", "word_done"}:
            return
        if kind == "hide":
            self._cancel_shell_hide()
            self._shell_step = 0
            self._shell_max_steps = 0
            self._shell_task = ""
            self._shell.hide()
            return

        doing = str(evt.get("doing") or "")
        status_str = str(evt.get("status") or "")
        cursor: tuple[int, int] | None = None
        if "x" in evt and "y" in evt:
            try:
                cursor = (int(evt["x"]), int(evt["y"]))  # type: ignore[arg-type]
            except (TypeError, ValueError):
                cursor = None

        if kind == "idle" or status_str == "idle":
            shell_status = "stopped" if status_str == "blocked" else "done"
            self._shell.set_state(
                phase="done",
                task=self._shell_task or doing,
                step=self._shell_step,
                max_steps=self._shell_max_steps,
                status=shell_status,
                summary=doing or "Done — Control returned to you",
            )
            self._schedule_shell_hide(1.8)
            return

        if kind == "blocked" or status_str == "blocked":
            self._shell.set_state(
                phase="done",
                task=self._shell_task or doing,
                step=self._shell_step,
                max_steps=self._shell_max_steps,
                status="stopped",
                summary=doing or "Stopped",
                cursor=cursor,
            )
            self._schedule_shell_hide(2.2)
            return

        self._cancel_shell_hide()
        self._shell.set_state(
            phase="running",
            task=self._shell_task or doing,
            step=self._shell_step,
            max_steps=self._shell_max_steps,
            thought=doing or "Working...",
            cursor=cursor,
            click=(kind == "click"),
        )

    def _handle_visual_bus_event(self, evt: dict[str, object]) -> None:
        self._bridge_visual_to_shell(evt)
        self.visual_event_signal.emit(evt)

    def _on_visual_event(self, evt: object) -> None:
        if not isinstance(evt, dict):
            return
        if self._shell is None or not self._shell.is_running:
            self._visual_overlay.handle_event(evt)
        if str(evt.get("kind") or "") in {"word_start", "word_chunk", "word_done", "hide"}:
            self._word_preview.handle_event(evt)

    def _abort_computer_use(self) -> None:
        self._abort_cu_ev.set()
        clear_visual_state("Stopped by Esc", "Not clicking or typing anymore", status="blocked")

    def open_settings(self) -> None:
        dlg = SettingsDialog(
            self.cfg,
            on_saved=self._apply_settings,
            mcp_mgr=self.mcp_mgr,
            pocket_cb=self._handle_pocket_cb,
            pocket_running=self.pocket_remote.is_running,
            pocket_url=self.pocket_remote.url if self.pocket_remote.is_running else "",
            parent=self.pill,
        )
        dlg.exec()

    def _apply_settings(self) -> None:
        apply_app_theme(self.app, self.cfg.ui_theme)
        set_visual_actions_enabled(self.cfg.live_visual_actions)
        self.voice.enabled = self.cfg.voice_enabled
        self.voice.language = self.cfg.language
        self.voice.gemini_api_key = self.cfg.gemini_api_key
        self.voice.avatar_gender = self.cfg.avatar_gender
        self.voice.avatar_persona = self.cfg.avatar_persona
        self.stt.language = self.cfg.language
        self.pill.set_language_badge(self.cfg.language)
        self.pill.set_pill_opacity(self.cfg.pill_opacity)
        self.pill.set_show_text_replies(self.cfg.show_text_replies)
        self.pill.set_idle_tuck(self.cfg.idle_tuck_line)
        self.pill.apply_look(
            {
                "notch_shape": self.cfg.notch_shape,
                "notch_color": self.cfg.notch_color,
                "eye_color": self.cfg.eye_color,
                "notch_outfit": self.cfg.notch_outfit,
                "seasonal_looks": "on" if self.cfg.seasonal_looks else "off",
                "song_bar_style": self.cfg.song_bar_style,
                "in_bar_style": self.cfg.in_bar_style,
                "behind_music": self.cfg.behind_music,
            }
        )
        if self.cfg.pill_x is None or self.cfg.pill_y is None:
            self.pill.center_top()
        self.llm.base_url = self.cfg.llm_base_url.rstrip("/")
        self.llm.model = self.cfg.llm_model
        self.llm.provider = self.cfg.ai_provider
        self.llm.gemini_api_key = self.cfg.gemini_api_key
        self.llm.gemini_fallback_keys = list(self.cfg.gemini_fallback_keys)
        self.llm.gemini_model = self.cfg.gemini_model
        self.llm.local_auto_fallback = self.cfg.local_auto_fallback
        self.llm.openai_api_key = self.cfg.openai_api_key
        self.llm.openai_model = self.cfg.openai_model
        self.llm.anthropic_api_key = self.cfg.anthropic_api_key
        self.llm.claude_model = self.cfg.claude_model
        self.llm.deepseek_api_key = self.cfg.deepseek_api_key
        self.llm.deepseek_model = self.cfg.deepseek_model
        self.llm.grok_api_key = self.cfg.grok_api_key
        self.llm.grok_model = self.cfg.grok_model
        self.llm.mistral_api_key = self.cfg.mistral_api_key
        self.llm.mistral_model = self.cfg.mistral_model
        self.llm.perplexity_api_key = self.cfg.perplexity_api_key
        self.llm.perplexity_model = self.cfg.perplexity_model
        self.llm.reasoning_effort = self.cfg.reasoning_effort
        self.llm._key_cooldown_until.clear()
        self.router.user_title = self.cfg.user_title
        self.router.language = self.cfg.language
        self.router.agent.cdp_port = self.cfg.browser_cdp_port
        self.router.agent.rag_folders = self.cfg.rag_folders or ["documents", "desktop"]
        self.pocket_remote.pin = self.cfg.pocket_remote_pin
        self.pocket_remote.port = self.cfg.pocket_remote_port
        old_dev = self._wake_listener.device
        self._wake_listener.device = self.cfg.mic_device
        self._wake_listener.noise_gate = self.cfg.noise_gate
        self._wake_listener.vad_threshold = self.cfg.vad_threshold
        if self.cfg.ai_provider == "local" or (
            self.cfg.local_auto_fallback and not self.llm._all_gemini_keys()
        ):
            threading.Thread(
                target=lambda: (self.llm.try_autostart_llama_server(), self.llm.try_autostart_ollama()),
                daemon=True,
            ).start()
        if self.cfg.stt_mode == "local" or self.cfg.ai_provider == "local":
            if self.cfg.stt_model != self.stt.model_name:
                self.stt.set_model(self.cfg.stt_model)
            threading.Thread(target=self.stt.load, daemon=True).start()
        if self.cfg.wake_word_enabled:
            if old_dev != self.cfg.mic_device:
                self._wake_listener.stop()
            self._wake_listener.start()
        else:
            self._wake_listener.stop()
        if hasattr(self, "cockpit"):
            self.cockpit.sync_from_config()

    def open_system_check(self) -> None:
        dlg = SystemCheckDialog(self.voice, self.stt, self.llm, self.hotkeys, parent=self.pill)
        dlg.exec()

    def open_update_check(self, silent: bool = False) -> None:
        def _worker() -> None:
            res = check_for_updates()
            if res.ok:
                self.cfg.auto_update_last_checked_ts = time.time()
                self.cfg.save()
            self.update_ready_signal.emit(res, not silent)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_update_result(self, res, show_when_latest: bool) -> None:
        if not res.ok:
            if show_when_latest:
                QMessageBox.warning(self.pill, "Update Check Failed", f"Could not check GitHub Releases:\n{res.error}")
            return
        if res.has_update:
            UpdateDialog(res, parent=self.pill).exec()
        elif show_when_latest:
            QMessageBox.information(self.pill, "HeyNova is Up to Date", f"You are running the latest version (v{res.current_version}).")

    def shutdown(self) -> None:
        self._media_running = False
        if hasattr(self, "_floor_timer"):
            self._floor_timer.stop()
        unsubscribe_visual_events(self._visual_sub)
        self._cancel_shell_hide()
        if self._shell is not None:
            self._shell.shutdown()
        self.cockpit.shutdown_ui()
        self.cockpit.close()
        self._visual_overlay.stop()
        self._visual_overlay.close()
        self._xray_overlay.stop()
        self._xray_overlay.close()
        self._teach_overlay.stop()
        self._teach_overlay.close()
        self._jarvis_call.stop()
        self._word_preview.hide()
        self._word_preview.close()
        self._highlight_ring.stop()
        self._highlight_ring.close()
        self.pocket_remote.stop()
        self.meeting_copilot.stop()
        mega_tools.stop_ambient_sound()
        self.music_player.shutdown()
        self.media.shutdown()
        self.voice.stop_speaking()
        self._wake_listener.stop()
        self.hotkeys.stop()
        self.llm.shutdown()
        self.app.quit()


def main() -> int:
    cli_flags = parse_cli_flags(sys.argv[1:])
    if cli_flags.mcp_mode:
        return run_mcp_stdio()

    ensure_windows_platform()
    dpi_result = enable_per_monitor_dpi_v2()
    configure_logging()
    install_crash_hooks()
    build_info = detect_windows_build()

    mutex = SingleInstanceMutex()
    if not mutex.acquire():
        app_log().warning("Another HeyNova instance is already running; exiting duplicate launch.")
        return 0

    boot_ctx = WinBootContext(
        build_info=build_info,
        dpi_result=dpi_result,
        cli_flags=cli_flags,
        mutex=mutex,
    )
    log_boot_diagnostics(boot_ctx, app_log())

    try:
        # Use exact fractional DPI scaling across 125% / 150% / 175% Windows laptops
        try:
            QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
                Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
            )
        except Exception:
            pass

        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        cfg = HeyNovaConfig.load()
        apply_app_theme(app, cfg.ui_theme)
        app.setWindowIcon(_load_tray_icon(ASSETS_DIR))

        was_first_setup = not cfg.setup_completed
        if cli_flags.setup_mode or was_first_setup:
            wiz = create_first_contact_dialog(cfg)
            if wiz.exec() != wiz.DialogCode.Accepted:
                wiz.deleteLater()
                app.processEvents()
                return 0
            wiz.deleteLater()

        from heynova.startup import register_start_menu_shortcut

        threading.Thread(target=register_start_menu_shortcut, daemon=True).start()

        _controller = AppController(
            app,
            first_launch=was_first_setup,
            quiet_launch=cli_flags.quiet_launch,
        )
        return app.exec()
    finally:
        mutex.release()


if __name__ == "__main__":
    raise SystemExit(main())
