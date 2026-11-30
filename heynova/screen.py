"""Screen capture helpers for screenshots and local vision Q&A."""

from __future__ import annotations

import base64
import datetime as dt
import io
from pathlib import Path

from PIL import Image, ImageGrab


def save_screenshot() -> Path:
    """Capture the primary screen and save it to Pictures\\Screenshots."""
    shots_dir = Path.home() / "Pictures" / "Screenshots"
    shots_dir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = shots_dir / f"HeyNova_{ts}.png"
    img = ImageGrab.grab()
    img.save(dest, format="PNG")
    return dest


def capture_screen_png_b64(max_width: int = 1280) -> str:
    """Capture and resize the screen to a base64 PNG string for local vision models."""
    img = ImageGrab.grab()
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")
