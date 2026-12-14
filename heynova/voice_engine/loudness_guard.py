"""Pure NumPy audio RMS & soft-limiter guard (zero Windows Smart App Control DLL issues)."""

from __future__ import annotations

import numpy as np


def compute_rms_level(samples: np.ndarray, gain: float = 3.2) -> float:
    """Return normalized RMS loudness in [0.0, 1.0] from int16 or float32 mono/stereo audio."""
    if samples.size == 0:
        return 0.0
    arr = samples.astype(np.float32, copy=False)
    if np.issubdtype(samples.dtype, np.integer):
        arr = arr / 32768.0
    rms = float(np.sqrt(np.mean(np.square(arr))))
    return max(0.0, min(1.0, rms * gain))


def apply_soft_limiter(samples: np.ndarray, ceiling: float = 0.94) -> np.ndarray:
    """Softly limit PCM peaks using tanh compression to prevent digital clipping."""
    if samples.size == 0:
        return samples
    peak = float(np.max(np.abs(samples)))
    if peak <= ceiling or peak < 1e-6:
        return samples
    return np.tanh(samples * (ceiling / peak)) * ceiling
