"""Local Smart Turn v3.2 ONNX turn-completion detector (ported from Stonic AI voice-runtime)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from heynova.config import MODELS_DIR, RUNTIME_DIR, get_data_dir


def find_smart_turn_path() -> Path | None:
    """Locate `smart-turn-v3.2-cpu.onnx` in user data or project models directory."""
    candidates = [
        get_data_dir() / "models" / "smart-turn-v3.2-cpu.onnx",
        MODELS_DIR / "smart-turn-v3.2-cpu.onnx",
        RUNTIME_DIR / "models" / "smart-turn-v3.2-cpu.onnx",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


class SmartTurnDetector:
    """Predicts semantic end-of-turn from trailing 16 kHz audio and pause duration."""

    SAMPLE_RATE = 16000
    MAX_SECONDS = 8

    def __init__(self, threshold: float = 0.50, finished_wait_secs: float = 1.2) -> None:
        self.threshold = float(threshold)
        self.finished_wait_secs = float(finished_wait_secs)
        self.model_path = find_smart_turn_path()
        self._session = None
        self._input_name = ""
        self._loaded = False
        self._load_model()

    def _load_model(self) -> None:
        if self.model_path is None:
            return
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            self._session = ort.InferenceSession(
                str(self.model_path),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
            inputs = self._session.get_inputs()
            if inputs:
                self._input_name = str(inputs[0].name)
            self._loaded = True
        except Exception:
            self._session = None
            self._loaded = False

    @property
    def is_onnx_loaded(self) -> bool:
        return bool(self._loaded and self._session is not None)

    @staticmethod
    def _compute_log_mel(audio_f32: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
        """Compute lightweight 80-bin Whisper-style log-mel features (1, 80, T) without torchaudio/librosa."""
        target_len = 8 * sample_rate
        arr = np.asarray(audio_f32, dtype=np.float32).flatten()
        if arr.size > target_len:
            arr = arr[-target_len:]
        elif arr.size < target_len:
            arr = np.pad(arr, (target_len - arr.size, 0))

        n_fft = 400
        hop = 160
        n_mels = 80
        win = np.hanning(n_fft).astype(np.float32)
        frames = 1 + (arr.size - n_fft) // hop
        idx = np.arange(n_fft)[None, :] + (np.arange(frames) * hop)[:, None]
        windowed = arr[idx] * win[None, :]
        mag_sq = np.abs(np.fft.rfft(windowed, n=n_fft, axis=1)) ** 2

        freqs = np.fft.rfftfreq(n_fft, d=1.0 / sample_rate)
        mel_min, mel_max = 0.0, 2595.0 * np.log10(1.0 + (sample_rate / 2.0) / 700.0)
        mel_pts = np.linspace(mel_min, mel_max, n_mels + 2)
        hz_pts = 700.0 * (10.0 ** (mel_pts / 2595.0) - 1.0)
        fb = np.zeros((n_mels, freqs.size), dtype=np.float32)
        for m in range(1, n_mels + 1):
            f_left, f_center, f_right = hz_pts[m - 1], hz_pts[m], hz_pts[m + 1]
            up = np.clip((freqs - f_left) / max(1e-5, f_center - f_left), 0.0, 1.0)
            down = np.clip((f_right - freqs) / max(1e-5, f_right - f_center), 0.0, 1.0)
            fb[m - 1] = np.minimum(up, down)

        mel = np.maximum(1e-10, mag_sq @ fb.T)
        log_mel = np.log10(mel)
        log_mel = np.maximum(log_mel, np.max(log_mel) - 8.0)
        log_mel = (log_mel + 4.0) / 4.0
        out = log_mel.T[:n_mels, :800]
        if out.shape[1] < 800:
            out = np.pad(out, ((0, 0), (0, 800 - out.shape[1])))
        return out[None, :, :].astype(np.float32)

    def evaluate_turn(self, audio_f32_16k: np.ndarray, silence_secs: float = 0.0) -> dict[str, Any]:
        """Return `{complete, probability, backend}` for the buffered speech turn."""
        if silence_secs >= self.finished_wait_secs:
            return {"complete": True, "probability": 0.99, "backend": "silence-floor"}

        if self._session is not None and self._input_name:
            try:
                inp = self._session.get_inputs()[0]
                shape = inp.shape
                if len(shape) == 3:
                    feat = self._compute_log_mel(audio_f32_16k, self.SAMPLE_RATE)
                    if isinstance(shape[2], int) and shape[2] != feat.shape[2]:
                        if shape[2] < feat.shape[2]:
                            feat = feat[:, :, -shape[2] :]
                        else:
                            feat = np.pad(feat, ((0, 0), (0, 0), (shape[2] - feat.shape[2], 0)))
                else:
                    target_n = int(shape[1]) if (len(shape) == 2 and isinstance(shape[1], int)) else 8 * self.SAMPLE_RATE
                    arr = np.asarray(audio_f32_16k, dtype=np.float32).flatten()
                    if arr.size >= target_n:
                        feat = arr[-target_n:][None, :]
                    else:
                        feat = np.pad(arr, (target_n - arr.size, 0))[None, :]
                outputs = self._session.run(None, {self._input_name: feat.astype(np.float32)})
                raw_val = float(np.asarray(outputs[0]).flatten()[0])
                prob = float(1.0 / (1.0 + np.exp(-raw_val))) if (raw_val < 0.0 or raw_val > 1.0) else raw_val
                return {
                    "complete": prob >= self.threshold or silence_secs >= self.finished_wait_secs,
                    "probability": round(prob, 4),
                    "backend": "smart-turn-v3.2",
                }
            except Exception:
                pass

        # Acoustic trailing-energy decay heuristic
        arr = np.asarray(audio_f32_16k, dtype=np.float32).flatten()
        tail_rms = float(np.sqrt(np.mean(np.square(arr[-3200:])))) if arr.size >= 3200 else 0.0
        prob = min(0.95, 0.35 + (silence_secs / max(0.3, self.finished_wait_secs)) * 0.6 - min(0.3, tail_rms * 5.0))
        return {
            "complete": prob >= self.threshold or silence_secs >= self.finished_wait_secs,
            "probability": round(max(0.0, prob), 4),
            "backend": "vad-heuristic",
        }
