"""Silero VAD wrapper with DC/rumble removal and tunable noise gate."""

from __future__ import annotations

from pathlib import Path

import httpx
import numpy as np

from heynova.config import MODELS_DIR, RUNTIME_DIR, get_data_dir

SILERO_VAD_URL = (
    "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx"
)


def find_silero_vad_path() -> Path | None:
    candidates = [
        get_data_dir() / "models" / "silero_vad.onnx",
        MODELS_DIR / "silero_vad.onnx",
        RUNTIME_DIR / "models" / "silero_vad.onnx",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def download_silero_vad() -> Path:
    """Download silero_vad.onnx atomically into the writable user data directory."""
    dest = get_data_dir() / "models" / "silero_vad.onnx"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".onnx.tmp")
    with httpx.Client(timeout=25.0, follow_redirects=True) as client:
        resp = client.get(SILERO_VAD_URL)
        resp.raise_for_status()
        tmp.write_bytes(resp.content)
    tmp.replace(dest)
    return dest


def high_pass_filter(frame: np.ndarray) -> np.ndarray:
    """Remove DC offset without attenuating normal speech frequencies."""
    if frame.size == 0:
        return frame
    return frame - np.mean(frame)


class VoiceActivityDetector:
    """Runs Silero VAD ONNX on 512-sample 16 kHz frames with noise gate."""

    SAMPLE_RATE = 16000
    FRAME_SAMPLES = 512  # 32 ms at 16 kHz

    def __init__(
        self,
        threshold: float = 0.50,
        noise_gate: float = 0.004,
        use_high_pass: bool = True,
    ) -> None:
        self.threshold = threshold
        self.noise_gate = noise_gate
        self.use_high_pass = use_high_pass
        self._session = None
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._sr = np.array([self.SAMPLE_RATE], dtype=np.int64)
        self._context = np.zeros((1, 64), dtype=np.float32)
        self.using_silero = False
        self._load_model()

    def _load_model(self) -> None:
        model_path = find_silero_vad_path()
        if model_path is None:
            return
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            self._session = ort.InferenceSession(
                str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
            )
            self.using_silero = True
        except Exception:
            self._session = None
            self.using_silero = False

    def reset(self) -> None:
        self._state.fill(0.0)
        self._context.fill(0.0)

    def is_speech(self, frame_1d: np.ndarray) -> bool:
        """Return True if a 512-sample frame passes the noise gate and VAD."""
        if frame_1d.size != self.FRAME_SAMPLES:
            return False

        proc = high_pass_filter(frame_1d) if self.use_high_pass else frame_1d
        rms = float(np.sqrt(np.mean(np.square(proc))))
        if rms < self.noise_gate:
            return False

        if self._session is not None:
            try:
                x = proc.astype(np.float32).reshape(1, self.FRAME_SAMPLES)
                inp = np.concatenate([self._context, x], axis=1)
                self._context = x[:, -64:]
                out, state = self._session.run(
                    None,
                    {
                        "input": inp,
                        "state": self._state,
                        "sr": self._sr,
                    },
                )
                self._state = state
                prob = float(out[0][0])
                return prob >= self.threshold
            except Exception:
                self._session = None
                self.using_silero = False

        return rms >= max(self.noise_gate, 0.008)
