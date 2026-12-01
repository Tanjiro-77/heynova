"""Main application orchestrator for HeyNova."""

from __future__ import annotations

import os
import sys
import threading
import time

os.environ.setdefault("QT_LOGGING_RULES", "qt.multimedia.*=false")
os.environ.setdefault("FFREPORT", "level=quiet")

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from heynova import mega_tools, pc_tools
from heynova.audio import SpeechRecorder, WakeWordListener
from heynova.commands import CommandRouter
from heynova.config import ASSETS_DIR, HeyNovaConfig
from heynova.dashboard_ui import DashboardDialog
from heynova.dictation import format_dictation
from heynova.hotkeys import HotkeyManager
from heynova.llm import LocalLLM
from heynova.mcp_server import run_mcp_stdio
from heynova.media import MediaMonitor
from heynova.menu_dialogs import (
    AppNamesDialog,
    GuideDialog,
    PrivacyDialog,
    ReportProblemDialog,
    WhatNovaCanDoDialog,
    YourSitesDialog,
)
from heynova.music_player import InAppMusicPlayer
from heynova.pill import FloatingPill
from heynova.settings_ui import SettingsDialog, SystemCheckDialog
from heynova.setup_wizard import SetupWizardDialog
from heynova.storage import LocalStore
from heynova.stt import LocalSTT
from heynova.theme import APPLE_DARK_QSS
from heynova.tray import _load_tray_icon, create_tray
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

    def __init__(self, app: QApplication, *, first_launch: bool = False) -> None:
        super().__init__()
        self.app = app
        self._first_launch = first_launch
        self.cfg = HeyNovaConfig.load()
        self.store = LocalStore()
        self._speaking = False
        self._standby = False
        self.voice = VoicePlayer(
            enabled=self.cfg.voice_enabled,
            language=self.cfg.language,
            on_speaking_changed=lambda active: self.speaking_signal.emit(active),
            on_speaking_level=lambda lvl: self.level_signal.emit(lvl),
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
        )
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
        )
        self.router.user_title = self.cfg.user_title
        self.router.language = self.cfg.language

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
            look={
                "notch_shape": self.cfg.notch_shape,
                "notch_color": self.cfg.notch_color,
                "eye_color": self.cfg.eye_color,
                "song_bar_style": self.cfg.song_bar_style,
                "in_bar_style": self.cfg.in_bar_style,
                "behind_music": self.cfg.behind_music,
            },
        )

        self.status_signal.connect(self._on_status_signal)
        self.level_signal.connect(self.pill.set_audio_level)
        self.reply_signal.connect(self.pill.show_reply)
        self.wake_signal.connect(self._on_wake_triggered)
        self.media_signal.connect(self.pill.update_media)
        self.hud_signal.connect(self.pill.show_hud)
        self.teleprompter_signal.connect(self._handle_teleprompter)
        self.confirm_signal.connect(self._show_confirm_dialog)
        self.speaking_signal.connect(self._on_speaking_changed)
        self.focus_signal.connect(
            lambda mins, lbl: self.pill.start_focus_timer(mins, lbl) if mins > 0 else self.pill.stop_focus_timer()
        )
        self.stopwatch_signal.connect(lambda start: self.pill.start_stopwatch() if start else self.pill.stop_stopwatch())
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
            on_exit=self.shutdown,
        )

        self.hotkeys = HotkeyManager(
            {
                "command": self.cfg.hotkeys.command,
                "dictate": self.cfg.hotkeys.dictate,
                "write": self.cfg.hotkeys.write,
                "type_bar": self.cfg.hotkeys.type_bar,
            }
        )
        self.hotkeys.triggered.connect(self._on_hotkey)
        self.hotkeys.start()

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

        self._media_running = True
        threading.Thread(target=self._media_poll_loop, daemon=True).start()

        self.pill.show()
        threading.Thread(target=self._warmup_models, daemon=True).start()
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
        if not self.cfg.wake_word_enabled:
            self._wake_listener.stop()
        self._hidden_for_fullscreen = False
        self.pill.show()
        self.pill.raise_()
        if action == "type_bar":
            self.pill.toggle_text_bar()
        else:
            self.toggle_mode(action)

    def _on_text_command(self, text: str) -> None:
        if self._busy:
            return
        self._busy = True
        self.voice.stop_speaking()
        threading.Thread(
            target=self._run_text_command_worker, args=(text,), daemon=True
        ).start()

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
            print(f"[HeyNova] 1. Recorded {audio.size / 16000:.2f}s audio in {t_rec:.2f}s", flush=True)

            if audio.size == 0:
                if not is_followup:
                    self.voice.play_cue("not_heard")
                    self.reply_signal.emit("Didn't hear anything.")
                return

            self.status_signal.emit(mode, "Transcribing...", "thinking")
            t1 = time.perf_counter()
            transcript, err = self._transcribe_audio(audio, allow_lazy_load=True)
            t_stt = time.perf_counter() - t1
            print(f"[HeyNova] 2. Transcribed '{transcript}' in {t_stt:.2f}s", flush=True)
            if not transcript:
                self.voice.play_cue("not_heard")
                self.reply_signal.emit(err or "Could not transcribe speech.")
                return

            t2 = time.perf_counter()
            if mode == "dictate":
                self._handle_dictate(transcript, target)
            elif mode == "write":
                self._handle_write(transcript, target)
            else:
                self._run_command_text(transcript)
            t_act = time.perf_counter() - t2
            t_tot = time.perf_counter() - t_start
            print(
                f"[HeyNova] 3. Action/AI took {t_act:.2f}s (total={t_tot:.2f}s)",
                flush=True,
            )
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
        # Speak replies with the animated mouth instead of showing spoken text lines
        if (not result.ok) or (not self.voice.enabled):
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
        self.cfg.song_bar_style = look.get("song_bar_style", self.cfg.song_bar_style)
        self.cfg.in_bar_style = look.get("in_bar_style", self.cfg.in_bar_style)
        self.cfg.behind_music = look.get("behind_music", self.cfg.behind_music)
        self.cfg.save()

    def open_dashboard(self, initial_tab: int = 0) -> None:
        dlg = DashboardDialog(self.store, parent=self.pill, initial_tab=initial_tab)
        dlg.exec()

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
        wiz = SetupWizardDialog(self.cfg, parent=self.pill)
        if wiz.exec() == wiz.DialogCode.Accepted:
            self._apply_settings()

    def open_privacy(self) -> None:
        dlg = PrivacyDialog(self.store, on_cleared=self.router.clear_chat_context, parent=self.pill)
        dlg.exec()

    def open_report(self) -> None:
        dlg = ReportProblemDialog(self.cfg, self.store, on_system_check=self.open_system_check, parent=self.pill)
        dlg.exec()

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.cfg, on_saved=self._apply_settings, parent=self.pill)
        dlg.exec()

    def _apply_settings(self) -> None:
        self.voice.enabled = self.cfg.voice_enabled
        self.voice.language = self.cfg.language
        self.stt.language = self.cfg.language
        self.pill.setWindowOpacity(self.cfg.pill_opacity)
        self.pill.set_idle_tuck(self.cfg.idle_tuck_line)
        self.pill.apply_look(
            {
                "notch_shape": self.cfg.notch_shape,
                "notch_color": self.cfg.notch_color,
                "eye_color": self.cfg.eye_color,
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
        self.llm._key_cooldown_until.clear()
        self.router.user_title = self.cfg.user_title
        self.router.language = self.cfg.language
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

    def open_system_check(self) -> None:
        dlg = SystemCheckDialog(self.voice, self.stt, self.llm, self.hotkeys, parent=self.pill)
        dlg.exec()

    def shutdown(self) -> None:
        self._media_running = False
        mega_tools.stop_ambient_sound()
        self.music_player.shutdown()
        self.media.shutdown()
        self.voice.stop_speaking()
        self._wake_listener.stop()
        self.hotkeys.stop()
        self.llm.shutdown()
        self.app.quit()


def main() -> int:
    if "--mcp" in sys.argv:
        return run_mcp_stdio()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(APPLE_DARK_QSS)
    app.setWindowIcon(_load_tray_icon(ASSETS_DIR))

    cfg = HeyNovaConfig.load()
    was_first_setup = not cfg.setup_completed
    if "--setup" in sys.argv or was_first_setup:
        wiz = SetupWizardDialog(cfg)
        if wiz.exec() != wiz.DialogCode.Accepted:
            return 0

    from heynova.startup import register_start_menu_shortcut

    threading.Thread(target=register_start_menu_shortcut, daemon=True).start()

    _controller = AppController(app, first_launch=was_first_setup)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
