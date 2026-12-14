"""Local Stonic-parity expressive TTS pipeline driving Piper ONNX (`en_US-lessac-medium.onnx`).

Preserves Stonic AI's acting cues, chunk aggregation (`chunk_min_chars=220`),
natural pause/breath synthesis, pitch-contour inflection, warmth EQ, and loudness guard
entirely offline on this laptop without requiring paid cloud voice APIs.
"""

from __future__ import annotations

from dataclasses import dataclass
import inspect
import io
import re
from typing import Any
import wave

import numpy as np

from heynova.voice_engine.gemini_tts import split_directions, split_into_speech_chunks
from heynova.voice_engine.loudness_guard import apply_soft_limiter


@dataclass(frozen=True)
class EmotionVoiceProfile:
    name: str
    length_scale: float
    noise_scale: float
    noise_w_scale: float
    pitch_semitones: float
    warmth_gain: float
    gain: float


EMOTION_PROFILES: dict[str, EmotionVoiceProfile] = {
    "neutral": EmotionVoiceProfile("neutral", 1.00, 0.48, 0.78, 0.15, 0.12, 1.00),
    "warm": EmotionVoiceProfile("warm", 1.04, 0.52, 0.80, 0.55, 0.25, 1.02),
    "friendly": EmotionVoiceProfile("warm", 1.02, 0.54, 0.82, 0.70, 0.22, 1.02),
    "excited": EmotionVoiceProfile("excited", 0.90, 0.64, 0.88, 1.45, 0.14, 1.08),
    "happy": EmotionVoiceProfile("excited", 0.93, 0.60, 0.85, 1.15, 0.18, 1.06),
    "empathetic": EmotionVoiceProfile("empathetic", 1.11, 0.44, 0.72, -0.35, 0.30, 0.94),
    "gentle": EmotionVoiceProfile("empathetic", 1.10, 0.42, 0.70, -0.25, 0.28, 0.94),
    "humorous": EmotionVoiceProfile("humorous", 0.95, 0.58, 0.86, 0.95, 0.16, 1.04),
    "playful": EmotionVoiceProfile("humorous", 0.94, 0.58, 0.86, 1.05, 0.16, 1.04),
    "serious": EmotionVoiceProfile("serious", 1.06, 0.36, 0.66, -1.05, 0.22, 1.00),
    "calm": EmotionVoiceProfile("calm", 1.12, 0.38, 0.68, -0.35, 0.26, 0.96),
    "urgent": EmotionVoiceProfile("urgent", 0.87, 0.55, 0.82, 0.85, 0.08, 1.10),
    "whisper": EmotionVoiceProfile("whisper", 1.15, 0.72, 0.84, -0.50, -0.10, 0.72),
}

_DIRECTION_MAP: dict[str, str] = {
    "warm": "warm",
    "warmly": "warm",
    "friendly": "warm",
    "excited": "excited",
    "cheerful": "excited",
    "happy": "excited",
    "enthusiastic": "excited",
    "empathetic": "empathetic",
    "softly": "empathetic",
    "gently": "empathetic",
    "care": "empathetic",
    "sad": "empathetic",
    "humorous": "humorous",
    "playful": "humorous",
    "amused": "humorous",
    "teasing": "humorous",
    "serious": "serious",
    "firm": "serious",
    "focused": "serious",
    "calm": "calm",
    "reassuring": "calm",
    "relaxed": "calm",
    "urgent": "urgent",
    "quick": "urgent",
    "alert": "urgent",
    "whisper": "whisper",
    "whispering": "whisper",
}

_CUETOKEN_RE = re.compile(r"\[([^\]]+)\]")


def infer_emotion_from_text(
    text: str,
    explicit_directions: str | list[str] | tuple[str, ...] | None = None,
) -> EmotionVoiceProfile:
    """Resolve the active EmotionVoiceProfile from explicit Stonic bracket tags or text cues."""
    if isinstance(explicit_directions, str):
        dir_items = [explicit_directions]
    else:
        dir_items = list(explicit_directions or [])
    for d in dir_items:
        norm = re.sub(r"[^a-z]+", " ", str(d).lower()).strip()
        for word in norm.split():
            if word in _DIRECTION_MAP:
                return EMOTION_PROFILES[_DIRECTION_MAP[word]]

    lower = str(text or "").lower()
    if any(k in lower for k in ("careful", "warning", "urgent", "immediately", "critical", "alert")):
        return EMOTION_PROFILES["urgent"]
    if any(k in lower for k in ("sorry", "unfortunately", "i understand", "take it easy", "i'm here", "tough")):
        return EMOTION_PROFILES["empathetic"]
    if any(k in lower for k in ("haha", "hehe", "funny", "joke", "plot twist", "wink")):
        return EMOTION_PROFILES["humorous"]
    if "!" in text or any(k in lower for k in ("awesome", "amazing", "fantastic", "done!", "woohoo", "nailed it")):
        return EMOTION_PROFILES["excited"]
    if any(k in lower for k in ("good morning", "welcome", "glad to", "hey there", "thank you", "of course")):
        return EMOTION_PROFILES["warm"]
    if any(k in lower for k in ("step 1", "note:", "error", "warning:", "security", "important")):
        return EMOTION_PROFILES["serious"]
    if any(k in lower for k in ("breathe", "relax", "calm", "quiet", "slow down")):
        return EMOTION_PROFILES["calm"]
    return EMOTION_PROFILES["neutral"]


class ReplyChunkAggregator:
    """Port of Stonic AI's ReplyChunkAggregator for low-latency Ollama -> Piper sentence streaming."""

    def __init__(self, first_min_chars: int = 90, next_min_chars: int = 220) -> None:
        self.first_min_chars = int(first_min_chars)
        self.next_min_chars = int(next_min_chars)
        self._buf = ""
        self._sent_first = False

    def feed(self, token: str) -> list[str]:
        if not token:
            return []
        self._buf += token
        out: list[str] = []
        min_chars = self.next_min_chars if self._sent_first else self.first_min_chars
        while True:
            match = re.search(r"[.!?।。！？](?:\s+|$)", self._buf)
            if not match:
                break
            end = match.end()
            candidate = self._buf[:end].strip()
            if len(candidate) < min_chars and "\n" not in candidate:
                # Look ahead for a later sentence boundary if current clause is very short
                next_match = re.search(r"[.!?।。！？](?:\s+|$)", self._buf[end:])
                if not next_match:
                    break
                end = end + next_match.end()
                candidate = self._buf[:end].strip()
            if candidate:
                out.append(candidate)
                self._sent_first = True
                min_chars = self.next_min_chars
            self._buf = self._buf[end:].lstrip()
        return out

    def flush(self) -> str:
        rem = self._buf.strip()
        self._buf = ""
        return rem


def _generate_breath_audio(sr: int, duration_s: float = 0.18, amplitude: float = 0.015) -> np.ndarray:
    """Synthesize a soft natural breath/pause filler between phrases."""
    n = max(128, int(sr * duration_s))
    rng = np.random.default_rng(42)
    noise = rng.normal(0.0, 1.0, size=n).astype(np.float32)
    # Smooth two-tap low-pass for silky breath air
    filtered = np.convolve(noise, np.array([0.2, 0.3, 0.3, 0.2], dtype=np.float32), mode="same")
    env = np.sin(np.linspace(0.0, np.pi, n, dtype=np.float32)) ** 1.6
    return filtered * env * amplitude


def _apply_prosody_dsp(
    pcm_f32: np.ndarray,
    sr: int,
    profile: EmotionVoiceProfile,
) -> np.ndarray:
    """Shape pitch contour, warmth low-mid body, and natural phrasing envelope in pure NumPy."""
    if pcm_f32.size < 64:
        return pcm_f32

    x = pcm_f32.astype(np.float32, copy=True)

    # 1. Gentle pitch/formant shift via spline linear interpolation when semitone delta != 0
    if abs(profile.pitch_semitones) >= 0.08:
        ratio = 2.0 ** (profile.pitch_semitones / 12.0)
        new_len = max(64, int(round(x.size / ratio)))
        src_pos = np.linspace(0.0, x.size - 1, num=new_len, dtype=np.float32)
        x = np.interp(src_pos, np.arange(x.size, dtype=np.float32), x).astype(np.float32)

    # 2. Warmth shelving via weighted 5-tap smoothing blend
    if abs(profile.warmth_gain) > 0.02:
        kernel = np.array([0.15, 0.22, 0.26, 0.22, 0.15], dtype=np.float32)
        low_body = np.convolve(x, kernel, mode="same")
        x = x + profile.warmth_gain * (low_body - 0.35 * x)

    # 3. Expressive gentle gain & soft limiter
    x = x * profile.gain
    return apply_soft_limiter(x, ceiling=0.92).astype(np.float32)


def _decode_wav_f32(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        sr = wf.getframerate() or 22050
        ch = wf.getnchannels() or 1
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1 and pcm.size >= ch:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    return pcm, sr


def _encode_wav_bytes(pcm_f32: np.ndarray, sr: int) -> bytes:
    clipped = np.clip(pcm_f32, -0.98, 0.98)
    pcm_i16 = (clipped * 32767.0).astype(np.int16)
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm_i16.tobytes())
    return out.getvalue()


def synthesize_local_expressive(
    piper_voice: Any,
    text: str,
    *,
    gender: str = "female",
) -> dict[str, Any]:
    """Synthesize expressive WAV audio with Piper ONNX using Stonic emotion tags + DSP prosody."""
    style_str_top: str
    _, style_str_top, plain_text = split_directions(text)
    profile = infer_emotion_from_text(plain_text or text, style_str_top)

    # Male persona voice subtly shifts base pitch warmer/deeper
    eff_pitch = profile.pitch_semitones + (-1.3 if gender == "male" else 0.0)
    eff_profile = EmotionVoiceProfile(
        name=profile.name,
        length_scale=profile.length_scale,
        noise_scale=profile.noise_scale,
        noise_w_scale=profile.noise_w_scale,
        pitch_semitones=eff_pitch,
        warmth_gain=profile.warmth_gain,
        gain=profile.gain,
    )

    chunks = split_into_speech_chunks(text, max_chars=240) or [text]
    segments: list[np.ndarray] = []
    sr_out = 22050
    has_syn_cfg = False
    syn_cfg = None
    try:
        from piper.config import SynthesisConfig  # type: ignore

        syn_cfg = SynthesisConfig(
            length_scale=eff_profile.length_scale,
            noise_scale=eff_profile.noise_scale,
            noise_w_scale=eff_profile.noise_w_scale,
        )
        has_syn_cfg = "syn_config" in inspect.signature(piper_voice.synthesize_wav).parameters
    except Exception:
        syn_cfg = None

    for idx, ch in enumerate(chunks):
        sub_tts, sub_style, sub_visible = split_directions(ch)
        if not (sub_tts or sub_visible):
            continue
        sub_prof = infer_emotion_from_text(sub_visible or sub_tts, sub_style) if sub_style else eff_profile

        parts = re.split(r"(<[^>]+>)", sub_tts or sub_visible)
        for part in parts:
            tok = part.strip()
            if not tok:
                continue
            if tok.startswith("<") and tok.endswith(">"):
                low_tag = tok.lower()
                if "long pause" in low_tag:
                    segments.append(np.zeros(int(sr_out * 0.42), dtype=np.float32))
                elif "pause" in low_tag:
                    segments.append(np.zeros(int(sr_out * 0.22), dtype=np.float32))
                elif any(s in low_tag for s in ("sigh", "breath", "gasp")):
                    segments.append(_generate_breath_audio(sr_out, duration_s=0.19, amplitude=0.015))
                continue

            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                if syn_cfg is not None and has_syn_cfg:
                    piper_voice.synthesize_wav(tok, wf, syn_config=syn_cfg)
                else:
                    piper_voice.synthesize_wav(tok, wf)
            pcm, sr = _decode_wav_f32(buf.getvalue())
            sr_out = sr or sr_out
            if pcm.size > 0:
                shaped = _apply_prosody_dsp(pcm, sr_out, sub_prof)
                segments.append(shaped)
        if idx < len(chunks) - 1:
            segments.append(np.zeros(int(sr_out * 0.14), dtype=np.float32))

    if not segments:
        return {"ok": False, "emotion": eff_profile.name, "wav_bytes": b"", "spoken_text": plain_text, "duration_s": 0.0}

    full_pcm = np.concatenate(segments)
    wav_bytes = _encode_wav_bytes(full_pcm, sr_out)
    duration_s = round(full_pcm.size / float(sr_out), 3)
    return {
        "ok": True,
        "emotion": eff_profile.name,
        "wav_bytes": wav_bytes,
        "spoken_text": plain_text or text,
        "duration_s": duration_s,
        "backend": "local-piper-stonic",
    }
