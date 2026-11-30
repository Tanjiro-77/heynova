"""Configuration and path management for HeyNova."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_NAME = "HeyNova"
APP_VERSION = "1.2.3"
WAKE_PHRASE = "hey nova"

SUPPORTED_LANGUAGES: list[tuple[str, str]] = [
    ("auto", "Auto-Detect (Any Language)"),
    ("en", "English"),
    ("hi", "Hindi (हिन्दी)"),
    ("ja", "Japanese (日本語)"),
    ("es", "Spanish (Español)"),
    ("fr", "French (Français)"),
    ("de", "German (Deutsch)"),
    ("ko", "Korean (한국어)"),
    ("zh-CN", "Chinese (中文)"),
    ("ar", "Arabic (العربية)"),
    ("pt", "Portuguese (Português)"),
    ("ru", "Russian (Русский)"),
    ("it", "Italian (Italiano)"),
    ("bn", "Bengali (বাংলা)"),
    ("ta", "Tamil (தமிழ்)"),
    ("te", "Telugu (తెలుగు)"),
    ("mr", "Marathi (मराठी)"),
]

if getattr(sys, "frozen", False):
    PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent

ASSETS_DIR = PROJECT_ROOT / "assets"
VOICE_DIR = ASSETS_DIR / "voice"
MODELS_DIR = PROJECT_ROOT / "models"
DOCS_DIR = PROJECT_ROOT / "docs"
RUNTIME_DIR = PROJECT_ROOT / "runtime"


def get_data_dir() -> Path:
    """Return the per-user mutable data directory under %LOCALAPPDATA%\\HeyNova."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    data_dir = base / APP_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


@dataclass
class HotkeyConfig:
    command: str = "Ctrl+Alt+Space"
    dictate: str = "Ctrl+Alt+D"
    write: str = "Ctrl+Alt+W"
    type_bar: str = "Ctrl+Alt+K"


@dataclass
class HeyNovaConfig:
    assistant_name: str = APP_NAME
    setup_completed: bool = False
    accepted_eula: bool = False
    user_title: str = ""  # "" | "sir" | "maam"
    wake_word_enabled: bool = True
    wake_phrase: str = WAKE_PHRASE
    language: str = "auto"  # "auto" | ISO code ("en", "hi", "ja", "es", ...)
    auto_follow_up: bool = False
    voice_enabled: bool = True
    dictation_mode: str = "clean"  # "exact" | "clean" | "polished"
    stt_mode: str = "gemini"  # "gemini" (lightweight) | "local" (onnx-asr)
    stt_model: str = "nemo-parakeet-tdt-0.6b-v3"
    vad_threshold: float = 0.50
    noise_gate: float = 0.004
    high_pass_filter: bool = True
    silence_ms: int = 1000
    mic_device: int | None = None
    pill_opacity: float = 0.94
    pill_x: int | None = None
    pill_y: int | None = None
    idle_tuck_line: bool = True
    hide_in_fullscreen: bool = True
    notch_shape: str = "notch"  # "notch" | "island"
    notch_color: str = "#000000"
    eye_color: str = "#FFFFFF"
    song_bar_style: str = "wave"  # "wave" | "line" | "pixels" | "bars" | "spark" | "hearts"
    in_bar_style: str = "bars"  # "bars" | "dots" | "off"
    behind_music: str = "album"  # "album" | "plain"
    llm_base_url: str = "http://127.0.0.1:8080/v1"
    llm_model: str = "local-model"
    llm_timeout_s: float = 18.0
    ai_provider: str = "gemini"  # "gemini" | "local"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    hotkeys: HotkeyConfig = field(default_factory=HotkeyConfig)

    @classmethod
    def config_path(cls) -> Path:
        return get_data_dir() / "config.json"

    @classmethod
    def load(cls) -> HeyNovaConfig:
        path = cls.config_path()
        if not path.exists():
            cfg = cls()
            cfg.save()
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            hk_raw = raw.pop("hotkeys", {})
            cfg = cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})
            if isinstance(hk_raw, dict):
                cfg.hotkeys = HotkeyConfig(
                    **{k: v for k, v in hk_raw.items() if k in HotkeyConfig.__dataclass_fields__}
                )
            if cfg.stt_model in {"whisper-tiny", "whisper-base"}:
                cfg.stt_model = "nemo-parakeet-tdt-0.6b-v3"
            if cfg.noise_gate > 0.015:
                cfg.noise_gate = 0.008
            return cfg
        except Exception:
            return cls()

    def save(self) -> None:
        path = self.config_path()
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
