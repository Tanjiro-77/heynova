"""Stonic-matched Gemini Expressive Audio TTS, inline vocal cue parser, and Gemini Live helper."""

from __future__ import annotations

import base64
import io
import os
import re
import time
import wave
from dataclasses import dataclass
from typing import Any

import httpx

AUDIO_OUT_SAMPLE_RATE = 24000
DEFAULT_GEMINI_TTS_MODELS: tuple[str, ...] = (
    "gemini-2.5-flash-preview-tts",
    "gemini-2.5-pro-preview-tts",
    "gemini-2.5-flash",
)
DEFAULT_LIVE_MODEL = "gemini-2.5-flash-native-audio-preview-09-2025"

SOUNDS: frozenset[str] = frozenset(
    {
        "sigh",
        "breath",
        "inhale",
        "exhale",
        "chuckle",
        "soft chuckle",
        "laugh",
        "giggle",
        "snort",
        "yawn",
        "gasp",
        "groan",
        "sniffle",
        "throat clear",
        "short pause",
        "long pause",
        "pause",
    }
)

_EMOTE_RE = re.compile(r"\[EMOTE:[a-zA-Z0-9_]+\]", re.IGNORECASE)
_BRACKET_RE = re.compile(r"\[([^\[\]\n]{1,64})\]")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+(?=[A-Z0-9\"'\[])")

DEFAULT_VOICE_BY_GENDER = {
    "female": "Aoede",
    "male": "Charon",
}

STYLE_BY_PERSONA = {
    "nova": "Warm, playful, natural conversational friend, light smile in voice",
    "girlfriend": "Intimate, soft, affectionate and warm conversational cadence",
    "assistant": "Crisp, poised, warm, attentive modern companion",
    "bestie": "Lively, candid, expressive and upbeat friend",
    "jarvis": "Composed British-cadence AI butler, warm yet understated wit",
    "mentor": "Calm, grounded, thoughtful, reassuring voice",
    "bro": "Relaxed, loyal, direct everyday tone",
}


def resolve_voice_and_style(
    gender: str = "female",
    persona: str = "nova",
    custom_style: str = "",
) -> tuple[str, str]:
    """Select Gemini prebuilt voice ('Aoede' | 'Charon') and acting direction style."""
    g = "male" if (gender or "").strip().lower() == "male" else "female"
    voice = DEFAULT_VOICE_BY_GENDER[g]
    base_style = STYLE_BY_PERSONA.get((persona or "").strip().lower(), STYLE_BY_PERSONA["nova"])
    style = f"{base_style}; {custom_style}".strip("; ") if custom_style else base_style
    return voice, style


def split_directions(text: str) -> tuple[str, str, str]:
    """Parse Stonic-style inline [style] & [sigh]/[chuckle] cues.

    Returns:
        (tts_text, style_direction, visible_display_text)
        - tts_text has non-sound cues removed and SOUNDS mapped to <tag> for Gemini TTS.
        - visible_display_text strips all bracketed metadata cleanly for chat cards.
    """
    raw = _EMOTE_RE.sub("", text or "").strip()
    styles: list[str] = []

    def _to_tts_sub(m: re.Match[str]) -> str:
        inner = m.group(1).strip()
        low = inner.lower()
        # Preserve markdown links if accidental
        if "http" in low or "/" in low:
            return ""
        if low in SOUNDS or any(low == s or low.endswith(f" {s}") for s in SOUNDS):
            tag = "short pause" if low == "pause" else low
            return f"<{tag}>"
        styles.append(inner)
        return ""

    tts_text = _BRACKET_RE.sub(_to_tts_sub, raw)
    tts_text = re.sub(r"\s{2,}", " ", tts_text).strip()

    visible_text = _BRACKET_RE.sub("", raw)
    visible_text = re.sub(r"\s{2,}", " ", visible_text).strip()

    return tts_text, "; ".join(styles), visible_text


def split_into_speech_chunks(text: str, max_chars: int = 240) -> list[str]:
    """Split text on sentence boundaries so first audio chunk starts immediately."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in _CLAUSE_SPLIT_RE.split(cleaned) if p.strip()]
    if not parts:
        return [cleaned]
    chunks: list[str] = []
    cur = parts[0]
    for nxt in parts[1:]:
        if len(cur) + 1 + len(nxt) <= max_chars:
            cur = f"{cur} {nxt}"
        else:
            chunks.append(cur)
            cur = nxt
    if cur:
        chunks.append(cur)
    return chunks


def pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = AUDIO_OUT_SAMPLE_RATE, channels: int = 1) -> bytes:
    """Wrap raw 16-bit PCM mono audio into standard WAV container bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def tts_request_body(tts_text: str, voice_name: str, style: str = "") -> dict[str, Any]:
    """Build Gemini generateContent payload with native AUDIO modality + speechConfig."""
    prompt = tts_text
    if style:
        prompt = f"[Speaking style: {style}]\n{tts_text}"
    return {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_name,
                    }
                }
            },
        },
    }


def _extract_audio_bytes_from_gemini(resp_json: dict[str, Any]) -> tuple[bytes, str] | None:
    for cand in resp_json.get("candidates") or []:
        content = cand.get("content") or {}
        for part in content.get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                mime = str(inline.get("mimeType") or inline.get("mime_type") or "audio/pcm")
                return raw, mime
    return None


@dataclass
class GeminiTTSResult:
    ok: bool
    wav_bytes: bytes = b""
    sample_rate: int = AUDIO_OUT_SAMPLE_RATE
    model: str = ""
    voice: str = ""
    error: str = ""


def synthesize_gemini_expressive(
    text: str,
    api_key: str,
    *,
    gender: str = "female",
    persona: str = "nova",
    models: tuple[str, ...] = DEFAULT_GEMINI_TTS_MODELS,
    timeout_s: float = 16.0,
) -> GeminiTTSResult:
    """Call Gemini Expressive TTS REST API and return playable WAV bytes."""
    key = (api_key or "").strip()
    if not key:
        return GeminiTTSResult(ok=False, error="Missing Gemini API key")

    tts_text, style_dir, visible = split_directions(text)
    if not visible and not tts_text:
        return GeminiTTSResult(ok=False, error="Empty speech text")
    voice_name, merged_style = resolve_voice_and_style(gender, persona, style_dir)
    body = tts_request_body(tts_text or visible, voice_name, merged_style)

    last_err = ""
    with httpx.Client(timeout=timeout_s) as client:
        for mdl in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
            try:
                r = client.post(url, json=body)
                if r.status_code != 200:
                    last_err = f"{mdl}: HTTP {r.status_code} {r.text[:160]}"
                    continue
                extracted = _extract_audio_bytes_from_gemini(r.json())
                if not extracted:
                    last_err = f"{mdl}: no inlineData audio returned"
                    continue
                raw_audio, mime = extracted
                if "wav" in mime.lower() or raw_audio[:4] == b"RIFF":
                    wav_bytes = raw_audio
                else:
                    # Parse optional rate= parameter from mimeType (default 24000 Hz)
                    sr = AUDIO_OUT_SAMPLE_RATE
                    m_sr = re.search(r"rate=(\d+)", mime)
                    if m_sr:
                        sr = int(m_sr.group(1))
                    wav_bytes = pcm16_to_wav_bytes(raw_audio, sample_rate=sr)
                return GeminiTTSResult(
                    ok=True,
                    wav_bytes=wav_bytes,
                    sample_rate=AUDIO_OUT_SAMPLE_RATE,
                    model=mdl,
                    voice=voice_name,
                )
            except Exception as exc:
                last_err = f"{mdl}: {exc}"
    return GeminiTTSResult(ok=False, error=last_err or "Gemini TTS synthesis failed")
