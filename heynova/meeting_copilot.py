"""Real-time Meeting & Lecture Copilot with rolling transcription, Q&A, and action-item extraction."""

from __future__ import annotations

import datetime as dt
import threading
import time
from typing import Callable

import numpy as np
import sounddevice as sd

from heynova.llm import LocalLLM


def find_loopback_or_mic_device(prefer_loopback: bool = True, fallback_device: int | None = None) -> tuple[int | None, str, bool]:
    """Locate a Windows WASAPI loopback / Stereo Mix device, falling back to microphone."""
    try:
        devices = sd.query_devices()
        if prefer_loopback:
            for idx, dev in enumerate(devices):
                name = str(dev.get("name", ""))
                low = name.lower()
                if dev.get("max_input_channels", 0) > 0 and any(
                    k in low for k in ("stereo mix", "loopback", "what u hear", "voicemeeter")
                ):
                    return idx, name, True
        if fallback_device is not None:
            return fallback_device, str(devices[fallback_device].get("name", "Mic")), False
        default_in = sd.default.device[0]
        if isinstance(default_in, int) and default_in >= 0:
            return default_in, str(devices[default_in].get("name", "Default Mic")), False
    except Exception:
        pass
    return fallback_device, "Default Mic", False


class MeetingCopilot:
    """Captures rolling meeting/lecture audio, transcribes chunks, and answers stealth Q&A."""

    def __init__(
        self,
        llm: LocalLLM,
        transcribe_fn: Callable[[np.ndarray], str],
        on_transcript: Callable[[str], None] | None = None,
    ) -> None:
        self.llm = llm
        self.transcribe_fn = transcribe_fn
        self.on_transcript = on_transcript
        self._running = False
        self._stop_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._lines: list[str] = []
        self.device_label: str = ""
        self.is_loopback: bool = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self, mic_device: int | None = None) -> tuple[bool, str]:
        if self._running:
            return True, f"Meeting Copilot already listening ({self.device_label})."
        dev_idx, dev_name, is_lb = find_loopback_or_mic_device(True, mic_device)
        self.device_label = dev_name
        self.is_loopback = is_lb
        self._stop_ev.clear()
        self._running = True
        with self._lock:
            self._lines.clear()
        self._thread = threading.Thread(target=self._run_loop, args=(dev_idx,), daemon=True)
        self._thread.start()
        mode_note = "system audio" if is_lb else "microphone"
        return True, f"Meeting Copilot active on {mode_note} ({dev_name})."

    def stop(self) -> str:
        self._stop_ev.set()
        self._running = False
        return self.get_transcript()

    def get_transcript(self, tail_lines: int = 30) -> str:
        with self._lock:
            return "\n".join(self._lines[-tail_lines:])

    def _run_loop(self, dev_idx: int | None) -> None:
        sr = 16000
        chunk_sec = 6.0
        while not self._stop_ev.is_set():
            try:
                frames = int(sr * chunk_sec)
                rec = sd.rec(frames, samplerate=sr, channels=1, dtype="float32", device=dev_idx)
                for _ in range(int(chunk_sec * 10)):
                    if self._stop_ev.is_set():
                        sd.stop()
                        return
                    time.sleep(0.1)
                sd.wait()
                audio = rec[:, 0]
                rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0
                if rms < 0.004:
                    continue
                txt = (self.transcribe_fn(audio) or "").strip()
                if txt:
                    stamp = dt.datetime.now().strftime("%H:%M:%S")
                    line = f"[{stamp}] {txt}"
                    with self._lock:
                        self._lines.append(line)
                        if len(self._lines) > 200:
                            self._lines = self._lines[-200:]
                    if self.on_transcript is not None:
                        self.on_transcript(self.get_transcript(tail_lines=10))
            except Exception:
                time.sleep(1.0)

    def summarize_and_extract(self) -> dict[str, object]:
        transcript = self.get_transcript(tail_lines=80)
        if not transcript.strip():
            return {"ok": False, "summary": "No speech captured in this meeting session yet.", "tasks": []}
        ans = self.llm.chat(
            system_prompt=(
                "Summarize this live meeting/lecture transcript concisely in 3-5 bullet points, "
                "then list concrete ACTION ITEMS prefixed with 'ACTION: '."
            ),
            user_prompt=transcript,
            max_tokens=450,
        )
        summary = ans or transcript[-600:]
        tasks = [
            ln.split("ACTION:", 1)[1].strip(" -•*")
            for ln in summary.splitlines()
            if "ACTION:" in ln
        ]
        return {"ok": True, "summary": summary, "tasks": tasks, "transcript": transcript}

    def ask_question(self, question: str) -> str:
        transcript = self.get_transcript(tail_lines=60)
        if not transcript.strip():
            return "Meeting Copilot hasn't captured any dialogue yet."
        ans = self.llm.chat(
            system_prompt="Answer concisely based on the live meeting transcript below.",
            user_prompt=f"Transcript:\n{transcript}\n\nQuestion: {question}",
            max_tokens=220,
        )
        return ans or "Could not answer from current meeting transcript."
