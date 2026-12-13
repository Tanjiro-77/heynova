"""Local Speech-to-Text engine using onnx-asr (Parakeet/Whisper) with faster-whisper fallback."""

from __future__ import annotations

import threading
import time

import numpy as np

from heynova.observability import audio_log


class LocalSTT:
    """Thread-safe lazy loader for local speech recognition."""

    def __init__(self, model_name: str = "nemo-parakeet-tdt-0.6b-v3", language: str = "auto") -> None:
        self.model_name = model_name
        self.language = language
        self._model = None
        self._backend = "unloaded"
        self._error: str | None = None
        self._last_fail_ts: float = 0.0
        self._lock = threading.RLock()

    @property
    def backend_name(self) -> str:
        return self._backend

    @property
    def last_error(self) -> str | None:
        return self._error

    def set_model(self, model_name: str) -> None:
        if model_name != self.model_name:
            with self._lock:
                self.model_name = model_name
                self._model = None
                self._backend = "unloaded"
                self._last_fail_ts = 0.0

    def load(self) -> bool:
        with self._lock:
            if self._model is not None:
                return True
            if self._last_fail_ts and (time.monotonic() - self._last_fail_ts) < 60.0:
                return False
            try:
                import onnx_asr

                for candidate in (self.model_name, "nemo-parakeet-tdt-0.6b-v3"):
                    try:
                        try:
                            self._model = onnx_asr.load_model(candidate, quantization="int8")
                            self._backend = f"onnx-asr ({candidate} int8)"
                        except Exception:
                            self._model = onnx_asr.load_model(candidate)
                            self._backend = f"onnx-asr ({candidate})"
                        self._error = None
                        audio_log().info("Loaded %s", self._backend)
                        return True
                    except Exception as exc:
                        self._error = f"{candidate}: {exc}"
                        audio_log().warning("Failed to load model: %s", self._error)
            except Exception as exc:
                self._error = str(exc)
                audio_log().error("[HeyNova STT] Import failed: %s", self._error)

            # Optional fallback to faster-whisper if installed
            try:
                from faster_whisper import WhisperModel

                self._model = WhisperModel("small", device="cpu", compute_type="int8")
                self._backend = "faster-whisper (small)"
                self._error = None
                return True
            except Exception as exc2:
                self._error = f"{self._error}; fallback: {exc2}"
                self._last_fail_ts = time.monotonic()
                return False

    def transcribe(self, audio: np.ndarray, sample_rate: int = 16000) -> str:
        """Transcribe 1D float32 audio array at 16 kHz into text."""
        if audio.size == 0:
            return ""
        with self._lock:
            if self._model is None and not self.load():
                return ""
            model = self._model
            backend = self._backend
            lang = self.language
            if model is None:
                return ""
            try:
                audio_f32 = np.asarray(audio, dtype=np.float32).flatten()
                if backend.startswith("onnx-asr"):
                    result = model.recognize(audio_f32, sample_rate=sample_rate)
                    return str(result).strip()

                # faster-whisper fallback (supports 99 languages when language=None or ISO code)
                lang_arg = None if lang in {"", "auto"} else lang.split("-")[0].lower()
                segments, _info = model.transcribe(audio_f32, language=lang_arg)
                return " ".join(seg.text.strip() for seg in segments).strip()
            except Exception as exc:
                self._error = str(exc)
                return ""
