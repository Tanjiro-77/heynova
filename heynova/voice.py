"""Voice output: crystal-clear, zero-glitch Piper TTS, multilingual neural TTS, and WAV/MP3 playback."""

from __future__ import annotations

import asyncio
import ctypes
import inspect
import io
import json
import math
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import wave
from pathlib import Path

if sys.platform == "win32":
    import winsound
else:
    winsound = None  # type: ignore[assignment]

import httpx
import numpy as np
import sounddevice as sd

from heynova.config import MODELS_DIR, VOICE_DIR, get_data_dir
from heynova.floor import SpeakTagScrubber
from heynova.observability import voice_log

_MARKDOWN_STRIP = re.compile(r"[`*_#>~]+")

# Musical note frequencies (Hz) for built-in EMO singing & chimes
_NOTE_HZ: dict[str, float] = {
    "R": 0.0,
    "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.00, "A4": 440.00, "Bb4": 466.16, "B4": 493.88,
    "C5": 523.25, "D5": 587.33, "E5": 659.25, "F5": 698.46, "G5": 783.99, "A5": 880.00, "C6": 1046.50,
}

EMO_SONGS: dict[str, tuple[str, list[tuple[str, list[tuple[str, float]]]]]] = {
    "nova_theme": (
        "Nova's Robot Serenade",
        [
            ("La la la, I'm HeyNova ♪", [("C5", 0.24), ("E5", 0.24), ("G5", 0.28), ("E5", 0.22), ("A5", 0.42), ("G5", 0.36)]),
            ("Dancing on your screen today ♫", [("F5", 0.22), ("E5", 0.22), ("D5", 0.24), ("E5", 0.24), ("C5", 0.45)]),
            ("Glowing bright with melodies ♬", [("G4", 0.22), ("C5", 0.22), ("E5", 0.24), ("G5", 0.26), ("E5", 0.22), ("D5", 0.42)]),
            ("Always right here by your side ♥", [("E5", 0.22), ("F5", 0.22), ("G5", 0.26), ("A5", 0.26), ("G5", 0.22), ("C6", 0.56)]),
        ],
    ),
    "twinkle": (
        "Twinkle Twinkle Little Star",
        [
            ("Twinkle, twinkle, little star ♪", [("C4", 0.34), ("C4", 0.34), ("G4", 0.34), ("G4", 0.34), ("A4", 0.34), ("A4", 0.34), ("G4", 0.62)]),
            ("How I wonder what you are ♫", [("F4", 0.34), ("F4", 0.34), ("E4", 0.34), ("E4", 0.34), ("D4", 0.34), ("D4", 0.34), ("C4", 0.62)]),
            ("Up above the world so high ♬", [("G4", 0.34), ("G4", 0.34), ("F4", 0.34), ("F4", 0.34), ("E4", 0.34), ("E4", 0.34), ("D4", 0.62)]),
            ("Like a diamond in the sky ★", [("C4", 0.34), ("C4", 0.34), ("G4", 0.34), ("G4", 0.34), ("A4", 0.34), ("A4", 0.34), ("G4", 0.52), ("F4", 0.28), ("E4", 0.28), ("C4", 0.62)]),
        ],
    ),
    "birthday": (
        "Happy Birthday",
        [
            ("Happy Birthday to you ♪", [("G4", 0.26), ("G4", 0.18), ("A4", 0.38), ("G4", 0.38), ("C5", 0.38), ("B4", 0.64)]),
            ("Happy Birthday to you ♫", [("G4", 0.26), ("G4", 0.18), ("A4", 0.38), ("G4", 0.38), ("D5", 0.38), ("C5", 0.64)]),
            ("Happy Birthday, my friend ♬", [("G4", 0.26), ("G4", 0.18), ("G5", 0.38), ("E5", 0.38), ("C5", 0.34), ("B4", 0.34), ("A4", 0.58)]),
            ("Happy Birthday to you ★", [("F5", 0.26), ("F5", 0.18), ("E5", 0.38), ("C5", 0.38), ("D5", 0.38), ("C5", 0.68)]),
        ],
    ),
    "lullaby": (
        "Starlight Lullaby",
        [
            ("Close your eyes and drift away ♪", [("E4", 0.32), ("E4", 0.32), ("G4", 0.72), ("E4", 0.32), ("E4", 0.32), ("G4", 0.72)]),
            ("Softly shining stars tonight ♫", [("E4", 0.30), ("G4", 0.30), ("C5", 0.48), ("B4", 0.42), ("A4", 0.38), ("A4", 0.38), ("G4", 0.62)]),
            ("Rest peacefully with Nova near ♥", [("D4", 0.32), ("E4", 0.32), ("F4", 0.48), ("D4", 0.42), ("E4", 0.36), ("D4", 0.36), ("C4", 0.78)]),
        ],
    ),
    "celebrate": (
        "Victory Chime",
        [
            ("Woohoo! Nailed it! ★", [("C5", 0.16), ("E5", 0.16), ("G5", 0.18), ("C6", 0.46)]),
        ],
    ),
}


_CHORDS_HZ: list[tuple[float, float, float, float]] = [
    (261.63, 329.63, 392.00, 130.81),  # C major + C3 bass
    (196.00, 246.94, 293.66, 98.00),   # G major + G2 bass
    (220.00, 261.63, 329.63, 110.00),  # A minor + A2 bass
    (174.61, 220.00, 261.63, 87.31),   # F major + F2 bass
]


def render_melody_wav(notes: list[tuple[str, float]], sr: int = 22050, with_backing: bool = True) -> bytes:
    """Synthesize a rich multi-track EMO song (lead vocal synth + warm chord pad + bass + soft lo-fi beat)."""
    chunks: list[np.ndarray] = []
    rng = np.random.default_rng(42)
    for idx, (note_name, dur) in enumerate(notes):
        dur_s = max(0.06, float(dur))
        n_samp = max(256, int(sr * dur_s))
        t = np.arange(n_samp, dtype=np.float32) / float(sr)
        freq = _NOTE_HZ.get(note_name, 0.0)

        # 1. Lead melody vocal synth (formant-rich vibrato)
        if freq > 0.0:
            vibrato = 1.0 + 0.006 * np.sin(2.0 * math.pi * 5.2 * t)
            phase = 2.0 * math.pi * freq * vibrato * t
            lead = 0.56 * np.sin(phase) + 0.22 * np.sin(2.0 * phase) + 0.08 * np.sin(3.0 * phase)
            att = min(n_samp // 4, max(64, int(sr * 0.018)))
            rel = min(n_samp // 2, max(128, int(sr * 0.055)))
            env = np.ones(n_samp, dtype=np.float32)
            env[:att] = np.linspace(0.0, 1.0, att, dtype=np.float32)
            env[-rel:] = np.linspace(1.0, 0.0, rel, dtype=np.float32)
            mix = lead * env * 0.44
        else:
            mix = np.zeros(n_samp, dtype=np.float32)

        # 2. Background chord pad + warm bass + soft beat groove
        if with_backing:
            c1, c2, c3, bass_f = _CHORDS_HZ[(idx // 2) % len(_CHORDS_HZ)]
            pad = (np.sin(2 * math.pi * c1 * t) + 0.85 * np.sin(2 * math.pi * c2 * t) + 0.75 * np.sin(2 * math.pi * c3 * t)) * 0.075
            bass_env = np.exp(-t * 6.0).astype(np.float32)
            bass = np.sin(2 * math.pi * bass_f * t) * bass_env * 0.22

            # Soft lo-fi sub-kick on even beats, crisp soft shaker on odd beats
            if idx % 2 == 0:
                kick_f = 54.0 + 95.0 * np.exp(-t * 36.0)
                kick = np.sin(2 * math.pi * np.cumsum(kick_f) / sr) * np.exp(-t * 14.0) * 0.26
                drum = kick.astype(np.float32)
            else:
                noise = rng.standard_normal(n_samp).astype(np.float32)
                drum = noise * np.exp(-t * 48.0).astype(np.float32) * 0.065
            mix = mix + pad.astype(np.float32) + bass.astype(np.float32) + drum

        chunks.append(mix)

    pcm = np.concatenate(chunks) if chunks else np.zeros(256, dtype=np.float32)
    peak = float(np.max(np.abs(pcm)))
    if peak > 0.88:
        pcm *= 0.88 / peak
    i16 = np.clip(pcm * 32767.0, -32767, 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(i16.tobytes())
    return buf.getvalue()

_EDGE_VOICES: dict[str, str] = {
    "en": "en-US-AriaNeural",
    "hi": "hi-IN-SwaraNeural",
    "ja": "ja-JP-NanamiNeural",
    "es": "es-ES-ElviraNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "ko": "ko-KR-SunHiNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
    "ar": "ar-SA-ZariyahNeural",
    "pt": "pt-BR-FranciscaNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "it": "it-IT-ElsaNeural",
    "bn": "bn-IN-TanishaaNeural",
    "ta": "ta-IN-PallaviNeural",
    "te": "te-IN-ShrutiNeural",
    "mr": "mr-IN-AarohiNeural",
}


def detect_speech_language(text: str, configured: str = "auto") -> str:
    """Detect script language from text (Hindi, Japanese, Korean, Arabic, etc.) or fall back to configured."""
    for ch in text:
        code = ord(ch)
        if 0x3040 <= code <= 0x30FF:
            return "ja"
        if 0xAC00 <= code <= 0xD7AF:
            return "ko"
        if 0x4E00 <= code <= 0x9FFF:
            return "zh-CN"
        if 0x0900 <= code <= 0x097F:
            return "hi"
        if 0x0600 <= code <= 0x06FF:
            return "ar"
        if 0x0980 <= code <= 0x09FF:
            return "bn"
        if 0x0B80 <= code <= 0x0BFF:
            return "ta"
        if 0x0C00 <= code <= 0x0C7F:
            return "te"
        if 0x0400 <= code <= 0x04FF:
            return "ru"
    if configured and configured != "auto":
        return configured
    return "en"


def _split_tts_chunks(text: str, limit: int = 175) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts = re.split(r"(?<=[.!?।。！？\n])\s*", text)
    chunks: list[str] = []
    cur = ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(cur) + len(p) + 1 <= limit:
            cur = f"{cur} {p}".strip()
        else:
            if cur:
                chunks.append(cur)
            while len(p) > limit:
                chunks.append(p[:limit])
                p = p[limit:]
            cur = p
    if cur:
        chunks.append(cur)
    return chunks or [text[:limit]]


def _clean_for_speech(text: str) -> str:
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Convert LaTeX/math delimiters & commands into clean spoken text before stripping symbols
    cleaned = cleaned.replace("$$", "$")
    cleaned = re.sub(r"\\text\{([^}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\mathrm\{([^}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\mathbf\{([^}]*)\}", r"\1", cleaned)
    cleaned = re.sub(r"\\frac\{([^}]*)\}\{([^}]*)\}", r"\1 over \2", cleaned)
    cleaned = re.sub(r"\\sqrt\{([^}]*)\}", r"square root of \1", cleaned)
    for latex_tok, spoken_tok in (
        (r"\\times", " times "),
        (r"\\cdot", " times "),
        (r"\\div", " divided by "),
        (r"\\pm", " plus or minus "),
        (r"\\approx", " approximately "),
        (r"\\simeq", " approximately "),
        (r"\\neq", " is not equal to "),
        (r"\\leq", " is less than or equal to "),
        (r"\\geq", " is greater than or equal to "),
    ):
        cleaned = re.sub(latex_tok + r"\b", spoken_tok, cleaned)
    cleaned = re.sub(r"\^\{?2\}?(?!\d)", " squared", cleaned)
    cleaned = re.sub(r"\^\{?3\}?(?!\d)", " cubed", cleaned)
    cleaned = re.sub(r"\^\{([^}]+)\}", r" to the power of \1", cleaned)
    cleaned = re.sub(r"\^(\d+)", r" to the power of \1", cleaned)
    # Strip paired inline LaTeX ($...$) while preserving standalone currency like $50
    cleaned = re.sub(r"\$([^$\n]+)\$", r" \1 ", cleaned)
    cleaned = re.sub(r"\\([a-zA-Z]+)", " ", cleaned)
    cleaned = re.sub(r"[`*_#>~{}\\]+", " ", cleaned)
    cleaned = re.sub(r"\$(?!\d)", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


class VoicePlayer:
    """Plays pre-recorded WAV clips and crystal-clear synthesized Piper TTS replies."""

    def __init__(
        self,
        voice_dir: Path = VOICE_DIR,
        models_dir: Path = MODELS_DIR,
        enabled: bool = True,
        language: str = "auto",
        on_speaking_changed=None,
        on_speaking_level=None,
        on_emotion_changed=None,
        gemini_api_key: str = "",
        cloud_tts_fallback: bool = False,
        emotion_enabled: bool = True,
        avatar_gender: str = "female",
        avatar_persona: str = "nova",
    ) -> None:
        self.voice_dir = voice_dir
        self.models_dir = models_dir
        self.enabled = enabled
        self.language = language
        self.gemini_api_key = gemini_api_key
        self.cloud_tts_fallback = bool(cloud_tts_fallback)
        self.emotion_enabled = bool(emotion_enabled)
        self.avatar_gender = avatar_gender
        self.avatar_persona = avatar_persona
        self.on_speaking_changed = on_speaking_changed
        self.on_speaking_level = on_speaking_level
        self.on_emotion_changed = on_emotion_changed
        self.current_emotion: str = "neutral"
        self.last_tts_backend: str = "local-piper-stonic"
        self._stop_ev = threading.Event()
        self._gen_lock = threading.Lock()
        self._playback_gen = 0
        self._tmp_idx = 0
        self._clips: dict[str, dict[str, object]] = {}
        self._by_cue: dict[str, list[str]] = {}
        self._queue: queue.Queue[tuple[int, str, object]] = queue.Queue()
        self._piper_voice = None
        self._piper_lock = threading.Lock()
        self._tts_dedup_lock = threading.Lock()
        self._last_tts_clean = ""
        self._last_tts_ts = 0.0
        self._speaking_active = False
        self._load_manifest()

        self._worker = threading.Thread(target=self._playback_loop, daemon=True)
        self._worker.start()

    def _load_manifest(self) -> None:
        manifest_path = self.voice_dir / "manifest.json"
        if not manifest_path.exists():
            return
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            clips = data.get("clips", {})
            if isinstance(clips, dict):
                self._clips = clips
                for clip_id, meta in clips.items():
                    cue = str(meta.get("cue", ""))
                    if cue:
                        self._by_cue.setdefault(cue, []).append(clip_id)
        except Exception:
            self._clips = {}
            self._by_cue = {}

    def _get_piper_voice(self):
        with self._piper_lock:
            if self._piper_voice is not None:
                return self._piper_voice
            onnx_models = sorted(
                p for p in self.models_dir.glob("*.onnx") if "silero" not in p.name.lower()
            )
            if not onnx_models:
                return None
            try:
                from piper import PiperVoice

                self._piper_voice = PiperVoice.load(str(onnx_models[0]))
                return self._piper_voice
            except Exception:
                return None

    def preload(self) -> None:
        """Warm up Piper TTS voice model in background so first reply is instant."""
        self._get_piper_voice()

    @property
    def clip_count(self) -> int:
        return len(self._clips)

    @property
    def is_speaking(self) -> bool:
        return self._speaking_active or (not self._queue.empty())

    def _resolve_path(self, clip_id: str) -> Path | None:
        meta = self._clips.get(clip_id)
        if not meta:
            return None
        rel = str(meta.get("file", ""))
        path = self.voice_dir / rel
        return path if path.exists() else None

    def stop_speaking(self) -> None:
        """Clear queued speech and interrupt current playback cleanly."""
        with self._gen_lock:
            self._playback_gen += 1
            self._stop_ev.set()
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

    def _enqueue(self, kind: str, payload: object) -> None:
        with self._gen_lock:
            gen = self._playback_gen
            self._queue.put((gen, kind, payload))

    def play_clip(self, clip_id: str) -> bool:
        if not self.enabled:
            return False
        path = self._resolve_path(clip_id)
        if path is None:
            return False
        self._enqueue("files", [path])
        return True

    def play_sequence(self, clip_ids: list[str]) -> bool:
        if not self.enabled:
            return False
        paths = [p for cid in clip_ids if (p := self._resolve_path(cid)) is not None]
        if not paths:
            return False
        self._enqueue("files", paths)
        return True

    def play_cue(self, cue: str) -> bool:
        if not self.enabled:
            return False
        candidates = self._by_cue.get(cue)
        if not candidates:
            return False
        return self.play_clip(random.choice(candidates))

    def speak_text(self, text: str, on_audio_start=None) -> bool:
        clean = _clean_for_speech(text)
        if not clean:
            return False
        # Deduplicate back-to-back repeated statements inside the same reply (e.g., "Hi. Hi.")
        parts = re.split(r"(?<=[.!?।。！？])\s+", clean)
        dedup_parts: list[str] = []
        for p_seg in parts:
            norm_s = p_seg.strip()
            if not norm_s:
                continue
            if not dedup_parts or norm_s.lower() != dedup_parts[-1].lower():
                dedup_parts.append(norm_s)
        clean = " ".join(dedup_parts).strip()
        if not clean:
            return False

        if not self.enabled:
            if on_audio_start is not None:
                est_s = max(1.2, len(clean.split()) / 2.7)
                on_audio_start(clean, est_s)
            return False

        now = time.monotonic()
        with self._tts_dedup_lock:
            norm_all = clean.lower()
            if norm_all == self._last_tts_clean and (now - self._last_tts_ts) < 4.5:
                return False
            self._last_tts_clean = norm_all
            self._last_tts_ts = now

        self._enqueue("tts", (clean, on_audio_start))
        return True

    def speak_stream_sentence(self, sentence: str) -> bool:
        """Enqueue a sentence from a streaming LLM reply immediately without waiting for the whole answer."""
        return self.speak_text(sentence)

    def speak_stream_tagged(self, sentence: str, scrubber: SpeakTagScrubber | None = None, on_audio_start=None) -> bool:
        """Enqueue a sentence from a streaming LLM reply with floor tag scrubbing.

        Args:
            sentence: Text chunk from streaming LLM
            scrubber: Optional SpeakTagScrubber instance to strip <for-me> tags across chunks
            on_audio_start: Callback when audio begins playing
        """
        if scrubber is not None:
            clean = scrubber.feed(sentence)
        else:
            clean = sentence
        if not clean:
            return False
        return self.speak_text(clean, on_audio_start=on_audio_start)

    def barge_in(self) -> None:
        """Immediately halt current speech and clear queued TTS so the user can interrupt naturally."""
        self.stop_speaking()

    def sing_melody(self, song_key: str = "nova_theme", on_phrase=None, on_done=None) -> str:
        """Queue an EMO-style musical singing performance with live phrase callbacks."""
        key = song_key if song_key in EMO_SONGS else "nova_theme"
        title, phrases = EMO_SONGS[key]
        if self.enabled:
            self._enqueue("melody", (phrases, on_phrase, on_done))
        elif on_done is not None:
            on_done()
        return title

    def _decode_and_polish_pcm(self, wav_bytes: bytes) -> tuple[np.ndarray, int]:
        """Decode WAV bytes, remove DC offset, de-click fade, peak-normalize, and pad tail."""
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            if wf.getsampwidth() != 2:
                return np.array([], dtype=np.float32), 22050
            sr = wf.getframerate() or 22050
            ch = wf.getnchannels() or 1
            nframes = wf.getnframes()
            raw = wf.readframes(nframes)
        pcm_i16 = np.frombuffer(raw, dtype=np.int16)
        if pcm_i16.size == 0:
            return np.array([], dtype=np.float32), sr
        if ch > 1:
            pcm_i16 = pcm_i16.reshape(-1, ch).mean(axis=1).astype(np.int16)

        f = pcm_i16.astype(np.float32) / 32768.0
        f -= float(np.mean(f))

        peak = float(np.max(np.abs(f)))
        if peak > 0.01:
            target_peak = 0.86
            gain = min(1.35, target_peak / peak) if peak < target_peak else (target_peak / peak)
            f *= gain

        # Smooth 8 ms fade-in & 20 ms fade-out to eliminate pops/clicks
        fade_in = min(f.size // 4, max(16, int(sr * 0.008)))
        fade_out = min(f.size // 4, max(32, int(sr * 0.020)))
        if fade_in > 1:
            f[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
        if fade_out > 1:
            f[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)

        # Pad 80 ms clean silence so Windows audio hardware never truncates the final syllable
        pad = np.zeros(max(256, int(sr * 0.08)), dtype=np.float32)
        return np.concatenate([f, pad]), sr

    def _play_wav_with_levels(
        self,
        wav_bytes: bytes,
        file_path: Path | None = None,
        on_audio_start=None,
        spoken_text: str = "",
    ) -> None:
        if self._stop_ev.is_set() or not self.enabled:
            return
        try:
            audio, sr = self._decode_and_polish_pcm(wav_bytes)
        except Exception:
            audio = np.array([], dtype=np.float32)
            sr = 22050

        if audio.size > 0:
            if on_audio_start is not None:
                dur_s = max(0.35, (audio.size / float(sr)) - 0.08)
                try:
                    on_audio_start(spoken_text, dur_s)
                except Exception:
                    pass
            played_any = False
            try:
                block = 1024
                with sd.OutputStream(samplerate=sr, channels=1, dtype="float32", blocksize=block) as stream:
                    for idx in range(0, audio.size, block):
                        if self._stop_ev.is_set() or not self.enabled:
                            break
                        chunk = audio[idx : idx + block]
                        if chunk.size < block:
                            padded = np.zeros(block, dtype=np.float32)
                            padded[: chunk.size] = chunk
                            to_write = padded
                        else:
                            to_write = chunk
                        stream.write(to_write.reshape(-1, 1))
                        played_any = True
                        if self.on_speaking_level is not None:
                            rms = float(np.sqrt(np.mean(chunk * chunk)))
                            self.on_speaking_level(min(1.0, rms * 4.8))
                if self.on_speaking_level is not None:
                    self.on_speaking_level(0.0)
                return
            except Exception as exc:
                if played_any:
                    return
                voice_log().warning("[HeyNova] sounddevice playback fallback (%s)", exc)

        # Reliable OS fallback when sounddevice cannot play directly
        if winsound is None:
            return
        target = file_path
        if target is None:
            target = get_data_dir() / f"_tts_{self._tmp_idx}.wav"
            self._tmp_idx ^= 1
            try:
                target.write_bytes(wav_bytes)
            except Exception:
                winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
                return
        winsound.PlaySound(str(target), winsound.SND_FILENAME)

    def _mci_cmd(self, cmd: str) -> str:
        if sys.platform != "win32":
            return ""
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.winmm.mciSendStringW(cmd, buf, 255, 0)
        return buf.value.strip()

    def _play_mp3_file_mci(self, mp3_path: Path, fire_start_cb=None, spoken_text: str = "") -> bool:
        """Play an MP3 natively via Windows winmm MCI (or afplay/ffplay on macOS/Linux)."""
        if self._stop_ev.is_set() or not self.enabled:
            return False
        if sys.platform != "win32":
            player = next((c for c in ("afplay", "ffplay", "mpg123", "cvlc") if shutil.which(c)), None)
            if player is None:
                return False
            args = [player, "-nodisp", "-autoexit", "-loglevel", "quiet", str(mp3_path)] if player == "ffplay" else [player, str(mp3_path)]
            try:
                if fire_start_cb is not None:
                    fire_start_cb(spoken_text, max(1.0, len(spoken_text.split()) / 2.6))
                proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                while proc.poll() is None:
                    if self._stop_ev.is_set() or not self.enabled:
                        proc.terminate()
                        return False
                    time.sleep(0.05)
                return proc.returncode == 0
            except Exception:
                return False
        alias = f"novamp3_{self._tmp_idx}"
        self._tmp_idx ^= 1
        safe_path = str(mp3_path).replace('"', "")
        try:
            self._mci_cmd(f"close {alias}")
            err = ctypes.windll.winmm.mciSendStringW(f'open "{safe_path}" type mpegvideo alias {alias}', None, 0, 0)
            if err != 0 or self._stop_ev.is_set() or not self.enabled:
                self._mci_cmd(f"close {alias}")
                return False
            dur_str = self._mci_cmd(f"status {alias} length")
            dur_s = max(0.35, (int(dur_str) / 1000.0) if dur_str.isdigit() else max(1.0, len(spoken_text.split()) / 2.6))
            if self._stop_ev.is_set() or not self.enabled:
                self._mci_cmd(f"close {alias}")
                return False
            if fire_start_cb is not None:
                try:
                    fire_start_cb(spoken_text, dur_s)
                except Exception:
                    pass
            ctypes.windll.winmm.mciSendStringW(f"play {alias}", None, 0, 0)
            t0 = time.monotonic()
            while not self._stop_ev.is_set() and self.enabled:
                mode = self._mci_cmd(f"status {alias} mode").lower()
                if mode not in {"playing", "seeking"}:
                    break
                if self.on_speaking_level is not None:
                    el = time.monotonic() - t0
                    lvl = 0.25 + 0.55 * abs(math.sin(el * 9.5)) * (0.65 + 0.35 * math.cos(el * 4.2))
                    self.on_speaking_level(min(1.0, lvl))
                time.sleep(0.04)
            self._mci_cmd(f"stop {alias}")
            self._mci_cmd(f"close {alias}")
            if self.on_speaking_level is not None:
                self.on_speaking_level(0.0)
            return True
        except Exception:
            try:
                self._mci_cmd(f"close {alias}")
            except Exception:
                pass
            return False

    def _speak_multilingual(self, text: str, lang: str, on_audio_start=None) -> bool:
        """Speak non-English (Hindi, Japanese, Spanish, etc.) via edge-tts, translate_tts, or WinRT offline."""
        base_lang = lang.split("-")[0].lower()
        mp3_tmp = get_data_dir() / "_tts_multi.mp3"

        # Tier 1: Neural Edge TTS if installed
        try:
            import edge_tts  # type: ignore

            voice_name = _EDGE_VOICES.get(base_lang, _EDGE_VOICES["en"])
            asyncio.run(edge_tts.Communicate(text, voice=voice_name).save(str(mp3_tmp)))
            if self._stop_ev.is_set() or not self.enabled:
                return False
            if mp3_tmp.exists() and self._play_mp3_file_mci(mp3_tmp, fire_start_cb=on_audio_start, spoken_text=text):
                return True
        except Exception:
            pass

        # Tier 2: Zero-install HTTP multilingual TTS (chunks <= 175 chars cleanly)
        try:
            chunks = _split_tts_chunks(text, limit=175)
            audio_blobs: list[bytes] = []
            with httpx.Client(timeout=8.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
                for ch in chunks:
                    if self._stop_ev.is_set() or not self.enabled:
                        return False
                    url = (
                        "https://translate.googleapis.com/translate_tts"
                        f"?ie=UTF-8&client=tw-ob&tl={urllib.parse.quote(lang)}&q={urllib.parse.quote(ch)}"
                    )
                    r = client.get(url)
                    if r.status_code == 200 and r.content:
                        audio_blobs.append(r.content)
            if audio_blobs:
                mp3_tmp.write_bytes(b"".join(audio_blobs))
                if self._play_mp3_file_mci(mp3_tmp, fire_start_cb=on_audio_start, spoken_text=text):
                    return True
        except Exception:
            pass

        # Tier 3: Built-in offline Windows WinRT SpeechSynthesizer matching language prefix
        wav_tmp = get_data_dir() / "_tts_winrt.wav"
        safe_txt = text[:3000].replace("'@", "' @")
        safe_wav = str(wav_tmp).replace("'", "''")
        ps = (
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
            "$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
            "$null = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]; "
            "$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer; "
            f"$v = $synth.AllVoices | Where-Object {{ $_.Language -like '{base_lang}*' }} | Select-Object -First 1; "
            "if ($v) { $synth.Voice = $v }; "
            "$txt = @'\n"
            f"{safe_txt}\n"
            "'@\n"
            "$asTaskOp = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
            "$t = $asTaskOp.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($synth.SynthesizeTextToStreamAsync($txt))); "
            "$t.Wait(); $stream = $t.Result.AsStreamForRead(); "
            f"$fs = [System.IO.File]::Create('{safe_wav}'); $stream.CopyTo($fs); $fs.Close(); $stream.Close()"
        )
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                timeout=15,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and wav_tmp.exists():
                self._play_wav_with_levels(wav_tmp.read_bytes(), file_path=wav_tmp, on_audio_start=on_audio_start, spoken_text=text)
                return True
        except Exception:
            pass
        return False

    def _set_emotion(self, emotion: str) -> None:
        emo = str(emotion or "neutral").strip().lower() or "neutral"
        self.current_emotion = emo
        if self.on_emotion_changed is not None:
            try:
                self.on_emotion_changed(emo)
            except Exception:
                pass

    def _speak_gemini_expressive(self, text: str, on_audio_start=None) -> bool:
        """Optional cloud Expressive TTS fallback (disabled by default; local Piper+Stonic runs primary)."""
        if not self.cloud_tts_fallback:
            return False
        key = (self.gemini_api_key or "").strip()
        if not key:
            return False
        try:
            from heynova.voice_engine.gemini_tts import (
                split_directions,
                split_into_speech_chunks,
                synthesize_gemini_expressive,
            )

            _, _, full_visible = split_directions(text)
            chunks = split_into_speech_chunks(text, max_chars=240)
            if not chunks:
                return False

            played_any = False
            for idx, ch in enumerate(chunks):
                if not self.enabled or self._stop_ev.is_set():
                    return played_any
                res = synthesize_gemini_expressive(
                    ch,
                    key,
                    gender=self.avatar_gender,
                    persona=self.avatar_persona,
                )
                if not res.ok or not res.wav_bytes:
                    return False if not played_any else True
                cb = on_audio_start if idx == 0 else None
                spoken = full_visible if idx == 0 else ""
                self._play_wav_with_levels(res.wav_bytes, on_audio_start=cb, spoken_text=spoken)
                played_any = True
            return played_any
        except Exception as exc:
            voice_log().warning("[HeyNova] Gemini Expressive TTS fallback: %s", exc)
            return False

    def _speak_piper(self, text: str, on_audio_start=None) -> None:
        raw_input_text = str(text or "")
        if self.emotion_enabled:
            try:
                from heynova.voice_engine.gemini_tts import split_directions
                from heynova.voice_engine.local_expressive_tts import (
                    infer_emotion_from_text,
                    synthesize_local_expressive,
                )

                _, style_str, plain_text = split_directions(raw_input_text)
                profile = infer_emotion_from_text(plain_text or raw_input_text, style_str)
                self._set_emotion(profile.name)
            except Exception:
                plain_text = raw_input_text
        else:
            plain_text = raw_input_text

        voice = self._get_piper_voice()
        lang = detect_speech_language(plain_text or raw_input_text, self.language)

        # Primary: Local neural Piper ONNX with Stonic acting cues, breath pauses, and pitch/warmth DSP
        if voice is not None and lang.lower().startswith("en") and self.emotion_enabled:
            try:
                from heynova.voice_engine.local_expressive_tts import synthesize_local_expressive

                synth = synthesize_local_expressive(
                    voice,
                    raw_input_text,
                    gender=self.avatar_gender,
                )
                if synth.get("ok") and synth.get("wav_bytes"):
                    self.last_tts_backend = str(synth.get("backend") or "local-piper-stonic")
                    self._set_emotion(str(synth.get("emotion") or "neutral"))
                    spoken = str(synth.get("spoken_text") or plain_text or raw_input_text)
                    self._play_wav_with_levels(
                        synth["wav_bytes"],
                        on_audio_start=on_audio_start,
                        spoken_text=spoken,
                    )
                    return
            except Exception as exc:
                voice_log().warning("[HeyNova] Local expressive TTS fallback: %s", exc)

        # Optional cloud expressive fallback ONLY if user explicitly enabled cloud fallback
        if self._speak_gemini_expressive(raw_input_text, on_audio_start=on_audio_start):
            self.last_tts_backend = "cloud-gemini-expressive"
            return

        # Strip Stonic acting bracket cues before handing to Edge/WinRT/plain Piper engines
        try:
            from heynova.voice_engine.gemini_tts import split_directions

            _, _, cleaned = split_directions(raw_input_text)
            text = cleaned or raw_input_text
        except Exception:
            text = plain_text or raw_input_text

        if not lang.lower().startswith("en"):
            if self._speak_multilingual(text, lang, on_audio_start=on_audio_start):
                self.last_tts_backend = f"multilingual-{lang}"
                return

        if voice is None:
            if self._speak_multilingual(text, "en", on_audio_start=on_audio_start):
                self.last_tts_backend = "windows-speech"
                return
            voice_log().warning("[HeyNova] Piper voice model unavailable in %s", self.models_dir)
            if on_audio_start is not None:
                on_audio_start(text, max(1.2, len(text.split()) / 2.7))
            return
        buf = io.BytesIO()
        syn_cfg = None
        try:
            from piper.config import SynthesisConfig  # type: ignore

            syn_cfg = SynthesisConfig(length_scale=1.02, noise_scale=0.45, noise_w_scale=0.75)
        except Exception:
            syn_cfg = None

        with wave.open(buf, "wb") as wf:
            if syn_cfg is not None and "syn_config" in inspect.signature(voice.synthesize_wav).parameters:
                voice.synthesize_wav(text, wf, syn_config=syn_cfg)
            else:
                voice.synthesize_wav(text, wf)
        self.last_tts_backend = "local-piper-plain"
        self._play_wav_with_levels(buf.getvalue(), on_audio_start=on_audio_start, spoken_text=text)

    def _playback_loop(self) -> None:
        while True:
            item_gen, kind, payload = self._queue.get()
            if not self.enabled:
                continue
            with self._gen_lock:
                if item_gen != self._playback_gen:
                    continue
                self._stop_ev.clear()
            try:
                if kind == "files":
                    paths = list(payload)  # type: ignore[arg-type]
                    spoken_clip = any(p.stem.startswith(("reply_", "lead_")) for p in paths)
                    if spoken_clip and self.on_speaking_changed is not None:
                        self.on_speaking_changed(True)
                    try:
                        for path in paths:
                            if not self.enabled or self._stop_ev.is_set():
                                break
                            self._play_wav_with_levels(path.read_bytes(), file_path=path)
                    finally:
                        if spoken_clip and self.on_speaking_changed is not None:
                            self.on_speaking_changed(False)
                elif kind == "tts":
                    if isinstance(payload, tuple):
                        text_str, cb = payload
                    else:
                        text_str, cb = str(payload), None
                    if self.on_speaking_changed is not None:
                        self.on_speaking_changed(True)
                    self._speaking_active = True
                    try:
                        self._speak_piper(str(text_str), on_audio_start=cb)
                    finally:
                        self._speaking_active = False
                        if self.on_speaking_changed is not None:
                            self.on_speaking_changed(False)
                elif kind == "melody":
                    phrases, on_phrase, on_done = payload  # type: ignore[misc]
                    if self.on_speaking_changed is not None:
                        self.on_speaking_changed(True)
                    try:
                        for lyric, notes in phrases:
                            if not self.enabled or self._stop_ev.is_set():
                                break
                            if on_phrase is not None:
                                try:
                                    on_phrase(lyric)
                                except Exception:
                                    pass
                            wav_bytes = render_melody_wav(notes)
                            self._play_wav_with_levels(wav_bytes)
                    finally:
                        if self.on_speaking_changed is not None:
                            self.on_speaking_changed(False)
                        if on_done is not None:
                            try:
                                on_done()
                            except Exception:
                                pass
            except Exception as exc:
                voice_log().error("[HeyNova] Voice loop error: %s", exc)
