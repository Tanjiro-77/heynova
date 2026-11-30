"""AI client supporting Google Gemini API and local OpenAI-compatible servers."""

from __future__ import annotations

import base64
import io
import os
import subprocess
import threading
import wave

import httpx
import numpy as np

from heynova.config import MODELS_DIR, RUNTIME_DIR

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class LocalLLM:
    """Unified AI client for Gemini API or local llama-server / Ollama."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8080/v1",
        model: str = "local-model",
        timeout_s: float = 18.0,
        provider: str = "gemini",
        gemini_api_key: str = "",
        gemini_model: str = "gemini-3.5-flash-lite",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.provider = provider
        self.gemini_api_key = gemini_api_key
        self.gemini_model = gemini_model
        self.last_error: str | None = None
        self._proc: subprocess.Popen | None = None
        self._http_lock = threading.Lock()
        self._client = httpx.Client(timeout=max(self.timeout_s, 60.0))

    def _effective_gemini_key(self) -> str:
        raw = self.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")
        return raw.strip().strip('"').strip("'")

    def is_online(self) -> bool:
        if self.provider == "gemini":
            return bool(self._effective_gemini_key())
        try:
            with httpx.Client(timeout=1.5) as client:
                r = client.get(f"{self.base_url}/models")
                return r.status_code == 200
        except Exception:
            return False

    def status_text(self) -> str:
        if self.provider == "gemini":
            if self._effective_gemini_key():
                return f"Gemini API Ready ({self.gemini_model})"
            return "Gemini API Key Missing (set in Settings)"
        return "Online (OpenAI-compatible)" if self.is_online() else "Offline (start llama-server or Ollama)"

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 400,
        history: list[dict[str, str]] | None = None,
    ) -> str | None:
        if self.provider == "gemini":
            contents: list[dict[str, object]] = []
            for turn in history or []:
                role = "model" if turn.get("role") == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": turn.get("content", "")}]})
            contents.append({"role": "user", "parts": [{"text": user_prompt}]})
            return self._gemini_generate_contents(system_prompt, contents, max_tokens)

        messages = [{"role": "system", "content": system_prompt}]
        for turn in history or []:
            messages.append({"role": turn.get("role", "user"), "content": turn.get("content", "")})
        messages.append({"role": "user", "content": user_prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": max_tokens,
        }
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                r = client.post(f"{self.base_url}/chat/completions", json=payload)
                if r.status_code != 200:
                    return None
                data = r.json()
                return str(data["choices"][0]["message"]["content"]).strip()
        except Exception:
            return None

    def transcribe_audio(
        self, audio_f32: np.ndarray, sample_rate: int = 16000, language: str = "auto"
    ) -> str | None:
        """Multilingual speech transcription using Gemini inline audio/wav (English, Hindi, Japanese, 100+ languages)."""
        if audio_f32.size == 0:
            return ""
        pcm16 = np.clip(audio_f32 * 32767.0, -32768, 32767).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm16.tobytes())
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        lang_hint = (
            f"The speaker may be speaking {language}; transcribe accurately in that language's native script (or Latin if spoken in English)."
            if language and language != "auto"
            else "Auto-detect the spoken language (English, Hindi, Japanese, Spanish, French, Korean, Arabic, etc.) and transcribe verbatim in its natural native script."
        )
        parts: list[dict[str, object]] = [
            {
                "text": (
                    "Transcribe the spoken words exactly as plain text. "
                    + lang_hint
                    + " Return only the transcript, nothing else. If silence or unintelligible, return empty."
                )
            },
            {"inlineData": {"mimeType": "audio/wav", "data": b64}},
        ]
        res = self._gemini_generate_contents(
            "You are an accurate multilingual speech-to-text transcriber across 100+ languages. Output only the verbatim transcript.",
            [{"role": "user", "parts": parts}],
            max_tokens=240,
        )
        return (res or "").strip()

    def ask_with_image(self, question: str, png_b64: str, max_tokens: int = 350) -> str | None:
        if self.provider == "gemini":
            parts = [
                {"text": question},
                {"inline_data": {"mime_type": "image/png", "data": png_b64}},
            ]
            return self._gemini_generate(
                "You are HeyNova. Answer concisely based on the user's screen.",
                parts,
                max_tokens,
            )

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are HeyNova. Answer concisely based on the user's screen.",
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": question},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{png_b64}"},
                        },
                    ],
                },
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        try:
            with httpx.Client(timeout=max(self.timeout_s, 30.0)) as client:
                r = client.post(f"{self.base_url}/chat/completions", json=payload)
                if r.status_code != 200:
                    return None
                data = r.json()
                return str(data["choices"][0]["message"]["content"]).strip()
        except Exception:
            return None

    def _gemini_generate(
        self, system_prompt: str, parts: list[dict[str, object]], max_tokens: int
    ) -> str | None:
        return self._gemini_generate_contents(
            system_prompt, [{"role": "user", "parts": parts}], max_tokens
        )

    def _gemini_generate_contents(
        self, system_prompt: str, contents: list[dict[str, object]], max_tokens: int
    ) -> str | None:
        api_key = self._effective_gemini_key()
        if not api_key:
            self.last_error = "Gemini API key is missing. Right-click pill > Settings to add it."
            return None
        url = f"{GEMINI_API_BASE}/{self.gemini_model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_tokens},
        }
        try:
            with self._http_lock:
                r = self._client.post(
                    url,
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                )
            if r.status_code != 200:
                try:
                    err_msg = r.json().get("error", {}).get("message", r.text[:160])
                except Exception:
                    err_msg = r.text[:160]
                self.last_error = f"Gemini error ({r.status_code}): {err_msg}"
                return None
            data = r.json()
            candidates = data.get("candidates") or []
            if not candidates:
                self.last_error = "Gemini returned no candidates."
                return None
            resp_parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(str(p.get("text", "")) for p in resp_parts).strip()
            self.last_error = None if text else "Gemini returned an empty response."
            return text or None
        except Exception as exc:
            self.last_error = f"Gemini request failed: {exc}"
            return None

    def gemini_generate_raw(
        self,
        system_prompt: str,
        contents: list[dict[str, object]],
        tools: list[dict[str, object]] | None = None,
        max_tokens: int = 450,
    ) -> list[dict[str, object]] | None:
        """Call Gemini generateContent and return the candidate's content parts (text or functionCall)."""
        api_key = self._effective_gemini_key()
        if not api_key:
            self.last_error = "Gemini API key is missing. Right-click pill > Settings to add it."
            return None
        url = f"{GEMINI_API_BASE}/{self.gemini_model}:generateContent"
        payload: dict[str, object] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if tools:
            payload["tools"] = [{"function_declarations": tools}]
        try:
            with self._http_lock:
                r = self._client.post(
                    url,
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                )
            if r.status_code != 200:
                try:
                    err_msg = r.json().get("error", {}).get("message", r.text[:160])
                except Exception:
                    err_msg = r.text[:160]
                self.last_error = f"Gemini error ({r.status_code}): {err_msg}"
                return None
            data = r.json()
            candidates = data.get("candidates") or []
            if not candidates:
                self.last_error = "Gemini returned no candidates."
                return None
            self.last_error = None
            return list(candidates[0].get("content", {}).get("parts") or [])
        except Exception as exc:
            self.last_error = f"Gemini request failed: {exc}"
            return None

    def try_autostart_llama_server(self) -> bool:
        """Start bundled runtime/llama/llama-server.exe if local provider is chosen and GGUF exists."""
        if self.provider != "local" or self.is_online():
            return False
        server_exe = RUNTIME_DIR / "llama" / "llama-server.exe"
        if not server_exe.exists():
            return False
        ggufs = sorted(MODELS_DIR.glob("*.gguf"))
        main_models = [g for g in ggufs if "mmproj" not in g.name.lower()]
        if not main_models:
            return False

        cmd = [
            str(server_exe),
            "-m",
            str(main_models[0]),
            "--host",
            "127.0.0.1",
            "--port",
            "8080",
            "-ngl",
            "99",
        ]
        mmprojs = [g for g in ggufs if "mmproj" in g.name.lower()]
        if mmprojs:
            cmd.extend(["--mmproj", str(mmprojs[0])])

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            return True
        except Exception:
            return False

    def shutdown(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
