"""Microphone capture with VAD end-of-speech detection and wake-phrase listener."""

from __future__ import annotations

import queue
import re
import threading
import time
from collections import deque
from typing import Callable

import numpy as np
import sounddevice as sd

from heynova.stt import LocalSTT
from heynova.vad import VoiceActivityDetector

SAMPLE_RATE = 16000
FRAME_SAMPLES = 512  # 32 ms


def list_input_devices() -> list[tuple[int, str]]:
    """Return available microphone input devices as (index, name)."""
    devices = []
    for idx, dev in enumerate(sd.query_devices()):
        if dev.get("max_input_channels", 0) > 0:
            devices.append((idx, str(dev.get("name", f"Device {idx}"))))
    return devices


class SpeechRecorder:
    """Records one utterance using VAD to stop after trailing silence."""

    def __init__(
        self,
        device: int | None = None,
        vad_threshold: float = 0.62,
        noise_gate: float = 0.025,
        use_high_pass: bool = True,
        silence_ms: int = 1300,
        max_seconds: float = 30.0,
    ) -> None:
        self.device = device
        self.use_high_pass = use_high_pass
        self.vad = VoiceActivityDetector(
            threshold=vad_threshold,
            noise_gate=noise_gate,
            use_high_pass=use_high_pass,
        )
        self.silence_ms = silence_ms
        self.max_seconds = max_seconds
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def record(self, on_level: Callable[[float], None] | None = None, quiet: bool = False) -> np.ndarray:
        """Block until speech ends (or stop() called) and return 16 kHz float32 audio."""
        self._stop_event.clear()
        self.vad.reset()

        frame_q: queue.Queue[np.ndarray] = queue.Queue()
        pre_roll: deque[np.ndarray] = deque(maxlen=15)  # ~480 ms pre-speech buffer
        recorded: list[np.ndarray] = []
        speech_started = False
        speech_streak = 0
        post_speech_streak = 0
        silence_frames = 0
        peak_rms = 0.0
        max_silence_frames = max(5, self.silence_ms // 32)
        no_speech_timeout_s = min(4.5, self.max_seconds)
        start_time = time.monotonic()

        def callback(indata, frames, _time_info, _status) -> None:
            frame_q.put(indata[:, 0].copy())

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=FRAME_SAMPLES,
            device=self.device,
            callback=callback,
        ):
            while not self._stop_event.is_set():
                elapsed = time.monotonic() - start_time
                if elapsed >= self.max_seconds:
                    break
                if not speech_started and elapsed >= no_speech_timeout_s:
                    break
                try:
                    frame = frame_q.get(timeout=0.1)
                except queue.Empty:
                    continue

                rms = float(np.sqrt(np.mean(np.square(frame))))
                if rms > peak_rms:
                    peak_rms = rms
                if on_level is not None:
                    on_level(min(1.0, rms * 18.0))

                is_sp = self.vad.is_speech(frame)
                if not speech_started:
                    pre_roll.append(frame)
                    if is_sp:
                        speech_streak += 1
                        if speech_streak >= 2:  # require ~64 ms continuous voice
                            speech_started = True
                            recorded.extend(pre_roll)
                            silence_frames = 0
                    else:
                        speech_streak = 0
                else:
                    recorded.append(frame)
                    if is_sp:
                        post_speech_streak += 1
                        if post_speech_streak >= 2:  # ignore single-frame room clicks
                            silence_frames = 0
                    else:
                        post_speech_streak = 0
                        silence_frames += 1
                        if silence_frames >= max_silence_frames:
                            break

        if not recorded:
            if not quiet:
                print(
                    f"[HeyNova Mic] No speech triggered (peak_rms={peak_rms:.4f}, "
                    f"noise_gate={self.vad.noise_gate:.4f}, silero={self.vad.using_silero})",
                    flush=True,
                )
            return np.array([], dtype=np.float32)
        return np.concatenate(recorded, axis=0)


class WakeWordListener:
    """Continuously listens for 'Hey Nova' using VAD first, then lightweight STT."""

    _WAKE_ALIASES = (
        "hey nova",
        "hey noah",
        "hey nora",
        "hey nava",
        "hey noba",
        "hi nova",
        "hay nova",
        "ok nova",
        "okay nova",
        "a nova",
        "hey know what",
        "heynova",
        "हे नोवा",
        "हे नोव्हा",
        "हे नौवा",
        "ए नोवा",
        "हाय नोवा",
        "ヘイ ノヴァ",
        "ヘイノヴァ",
        "ヘイ ノバ",
        "ヘイノバ",
        "oye nova",
        "eh nova",
        "salut nova",
    )

    def __init__(
        self,
        stt: LocalSTT,
        wake_phrase: str = "hey nova",
        device: int | None = None,
        noise_gate: float = 0.004,
        vad_threshold: float = 0.50,
        transcribe_fn: Callable[[np.ndarray], str] | None = None,
        on_wake: Callable[[str], None] | None = None,
    ) -> None:
        self.stt = stt
        self.wake_phrase = wake_phrase.lower().strip()
        self.device = device
        self.noise_gate = noise_gate
        self.vad_threshold = vad_threshold
        self.transcribe_fn = transcribe_fn
        self.on_wake = on_wake
        self._running = threading.Event()
        self._paused = threading.Event()
        self._thread: threading.Thread | None = None
        self._active_recorder: SpeechRecorder | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        if self._active_recorder is not None:
            self._active_recorder.stop()

    def pause(self, paused: bool) -> None:
        if paused:
            self._paused.set()
            if self._active_recorder is not None:
                self._active_recorder.stop()
        else:
            self._paused.clear()

    def _match_wake(self, text: str) -> str | None:
        norm = re.sub(r"[,!?.:;\-—'\"""''।。！？]+", " ", text.lower())
        norm = re.sub(r"\s+", " ", norm).strip()
        if not norm:
            return None
        if norm in {"nova", "नोवा", "ノヴァ", "ノバ"}:
            return ""
        aliases = (self.wake_phrase,) + tuple(a for a in self._WAKE_ALIASES if a != self.wake_phrase)
        for alias in aliases:
            if norm.startswith(alias):
                return norm[len(alias) :].strip()
            if f" {alias} " in f" {norm} ":
                return norm.split(alias, 1)[1].strip()
        return None

    def _loop(self) -> None:
        while self._running.is_set():
            if self._paused.is_set():
                time.sleep(0.15)
                continue

            try:
                recorder = SpeechRecorder(
                    device=self.device,
                    vad_threshold=min(self.vad_threshold, 0.38),
                    noise_gate=self.noise_gate,
                    use_high_pass=True,
                    silence_ms=650,
                    max_seconds=4.5,
                )
                self._active_recorder = recorder
                audio = recorder.record(quiet=True)
                self._active_recorder = None

                if not self._running.is_set() or self._paused.is_set():
                    continue
                if audio.size < int(SAMPLE_RATE * 0.25):
                    continue

                if self.transcribe_fn is not None:
                    text = self.transcribe_fn(audio)
                else:
                    text = self.stt.transcribe(audio)

                if not text:
                    continue

                print(f"[HeyNova Wake] Heard: '{text}'", flush=True)
                remainder = self._match_wake(text)
                if remainder is not None:
                    print(f"[HeyNova Wake] Triggered: '{text}'", flush=True)
                    self._paused.set()
                    if self.on_wake is not None:
                        self.on_wake(remainder)
            except Exception as exc:
                self._active_recorder = None
                print(f"[HeyNova Wake] Listener recovered from error: {exc}", flush=True)
                time.sleep(0.4)
