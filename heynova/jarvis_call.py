"""True continuous 'Jarvis' Live Call session: voice + live screen vision + natural barge-in."""

from __future__ import annotations

import threading
import time
from typing import Callable

import numpy as np
import sounddevice as sd

from heynova.audio import SpeechRecorder
from heynova.screen import capture_screen_png_b64


class JarvisLiveCallSession:
    """Hands-free continuous conversational + screen-aware AI call with instant voice barge-in."""

    _STOP_PHRASES = (
        "end call",
        "stop jarvis",
        "hang up",
        "end jarvis",
        "exit live call",
        "stop live call",
        "bye nova",
    )

    def __init__(
        self,
        cfg,
        llm,
        voice,
        transcribe_fn: Callable[[np.ndarray, bool], tuple[str, str | None]],
        router,
        on_status: Callable[[str, str, str], None],
        on_level: Callable[[float], None],
        on_reply: Callable[[str], None],
        on_ended: Callable[[], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.llm = llm
        self.voice = voice
        self.transcribe_fn = transcribe_fn
        self.router = router
        self.on_status = on_status
        self.on_level = on_level
        self.on_reply = on_reply
        self.on_ended = on_ended
        self._running = False
        self._stop_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._active_recorder: SpeechRecorder | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> bool:
        if self._running:
            return True
        self._running = True
        self._stop_ev.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        self._stop_ev.set()
        if self._active_recorder is not None:
            self._active_recorder.stop()
        try:
            self.voice.stop_speaking()
        except Exception:
            pass

    def _wait_with_barge_in(self, max_wait_s: float = 18.0) -> bool:
        """Wait until Nova finishes speaking or interrupt immediately if the user starts talking."""
        start_t = time.monotonic()
        deadline = start_t + max_wait_s
        barge_hits = 0
        thresh = max(0.028, float(getattr(self.cfg, "noise_gate", 0.004)) * 7.5)
        try:
            with sd.InputStream(
                samplerate=16000,
                channels=1,
                dtype="float32",
                blocksize=1024,
                device=self.cfg.mic_device,
            ) as stream:
                while not self._stop_ev.is_set() and time.monotonic() < deadline:
                    is_spk = bool(getattr(self.voice, "is_speaking", False))
                    if not is_spk and (time.monotonic() - start_t) > 0.35:
                        return False
                    frames, _ = stream.read(1024)
                    rms = float(np.sqrt(np.mean(frames * frames))) if frames.size else 0.0
                    if rms > thresh:
                        barge_hits += 1
                        if barge_hits >= 3:
                            self.voice.stop_speaking()
                            return True
                    else:
                        barge_hits = 0
        except Exception:
            time.sleep(0.15)
        return False

    def _loop(self) -> None:
        self.on_status("command", "Jarvis Live Call Connected", "speaking")
        self.on_reply("🎙️ Jarvis Live Call active — talk naturally anytime; say 'end call' to hang up.")
        try:
            if self.voice.enabled:
                self.voice.speak_text("Jarvis Live Call connected. I can hear you and see your screen.")
                self._wait_with_barge_in(max_wait_s=6.0)

            while not self._stop_ev.is_set() and self._running:
                self.on_status("command", "Jarvis Listening (Live)...", "listening")
                rec = SpeechRecorder(
                    device=self.cfg.mic_device,
                    vad_threshold=self.cfg.vad_threshold,
                    noise_gate=self.cfg.noise_gate,
                    use_high_pass=self.cfg.high_pass_filter,
                    silence_ms=min(850, int(self.cfg.silence_ms)),
                    max_seconds=12.0,
                )
                self._active_recorder = rec
                audio = rec.record(on_level=self.on_level, quiet=True)
                self._active_recorder = None

                if self._stop_ev.is_set() or not self._running:
                    break
                if audio.size == 0:
                    continue

                self.on_status("command", "Jarvis Thinking...", "thinking")
                transcript, _err = self.transcribe_fn(audio, True)
                clean = (transcript or "").strip()
                if not clean:
                    continue

                low = clean.lower()
                if any(sp in low for sp in self._STOP_PHRASES):
                    if self.voice.enabled:
                        self.voice.speak_text("Ending Jarvis Live Call. Call me anytime.")
                    break

                # Decide cleanly between tool execution vs live visual screen conversation
                wants_screen_qa = any(
                    k in low
                    for k in ("screen", "look at", "what do you see", "this error", "on my monitor", "what is this", "explain this")
                ) and not any(v in low for v in ("click", "move cursor", "open", "create", "make ", "play "))

                reply_txt = ""
                spoke_already = False
                if wants_screen_qa:
                    png_b64 = capture_screen_png_b64(max_width=960)
                    if png_b64:
                        ans = self.llm.ask_with_image(
                            f"You are in a live voice call looking at the user's screen. Answer conversationally in 1-2 crisp sentences: {clean}",
                            png_b64,
                            max_tokens=260,
                        )
                        if ans:
                            reply_txt = ans.strip()

                if not reply_txt:
                    res = self.router.execute(clean)
                    reply_txt = res.reply
                    # CommandRouter.execute already speaks replies via VoicePlayer; avoid double-speaking!
                    spoke_already = bool(res.ok)

                if reply_txt:
                    self.on_status("command", "Jarvis Speaking...", "speaking")
                    if getattr(self.cfg, "show_text_replies", False):
                        self.on_reply(reply_txt)
                    if self.voice.enabled:
                        if not spoke_already:
                            self.voice.speak_text(reply_txt)
                        self._wait_with_barge_in(max_wait_s=20.0)
        finally:
            self._running = False
            self._active_recorder = None
            self.on_status("idle", "HeyNova", "idle")
            if self.on_ended is not None:
                self.on_ended()
