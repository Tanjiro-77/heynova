"""Configuration and path management for HeyNova."""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from heynova.security import (
    SecretDecryptionError,
    decrypt_secret,
    encrypt_secret,
    is_encrypted_secret,
)

APP_NAME = "HeyNova"
APP_VERSION = "2.0.0"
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

if getattr(sys, "frozen", False) and "__compiled__" not in globals():
    BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    APP_DIR = Path(sys.executable).resolve().parent
elif "__compiled__" in globals():
    BUNDLE_ROOT = Path(__file__).resolve().parent.parent
    _nuitka_bin = os.environ.get("NUITKA_ONEFILE_BINARY", "").strip()
    APP_DIR = Path(_nuitka_bin).resolve().parent if _nuitka_bin else Path(sys.executable).resolve().parent
else:
    BUNDLE_ROOT = Path(__file__).resolve().parent.parent
    APP_DIR = BUNDLE_ROOT

PROJECT_ROOT = BUNDLE_ROOT
ASSETS_DIR = BUNDLE_ROOT / "assets"
VOICE_DIR = ASSETS_DIR / "voice"
MODELS_DIR = (APP_DIR / "models") if (APP_DIR / "models").exists() else (BUNDLE_ROOT / "models")
DOCS_DIR = BUNDLE_ROOT / "docs"
RUNTIME_DIR = APP_DIR / "runtime"


def get_data_dir() -> Path:
    """Return the per-user mutable data directory (Win/macOS/Linux)."""
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    data_dir = base / APP_NAME
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


@dataclass
class HotkeyConfig:
    command: str = "Ctrl+Alt+Space"
    dictate: str = "Ctrl+Alt+D"
    write: str = "Ctrl+Alt+W"
    type_bar: str = "Ctrl+Alt+K"
    magic_paste: str = "Ctrl+Alt+V"
    xray_hud: str = "Ctrl+Alt+X"
    jarvis_call: str = "Ctrl+Alt+J"


SECRET_STR_FIELDS: tuple[str, ...] = (
    "openai_api_key",
    "anthropic_api_key",
    "deepseek_api_key",
    "grok_api_key",
    "mistral_api_key",
    "perplexity_api_key",
    "gemini_api_key",
    "openrouter_api_key",
    "pocket_remote_pin",
)
SECRET_LIST_FIELDS: tuple[str, ...] = ("gemini_fallback_keys",)
_NESTED_SECRET_CONTAINER_KEYS = ("env", "headers")
_NESTED_SECRET_NAME_TOKENS = ("key", "token", "secret", "password", "auth", "pin")


def _is_nested_secret_key(key: str) -> bool:
    low = key.lower()
    return any(tok in low for tok in _NESTED_SECRET_NAME_TOKENS)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        with contextlib.suppress(OSError):
            tmp_path.unlink(missing_ok=True)
        raise


def _protect_mcp_servers(servers: object) -> dict[str, dict[str, object]]:
    if not isinstance(servers, dict):
        return {}
    out: dict[str, dict[str, object]] = {}
    for srv_name, srv_cfg in servers.items():
        if not isinstance(srv_cfg, dict):
            continue
        cloned: dict[str, object] = {}
        for k, v in srv_cfg.items():
            if k in _NESTED_SECRET_CONTAINER_KEYS and isinstance(v, dict):
                cloned[k] = {
                    sub_k: (encrypt_secret(sub_v) if isinstance(sub_v, str) and sub_v.strip() else sub_v)
                    for sub_k, sub_v in v.items()
                }
            elif isinstance(v, str) and v.strip() and _is_nested_secret_key(str(k)):
                cloned[k] = encrypt_secret(v)
            else:
                cloned[k] = v
        out[str(srv_name)] = cloned
    return out


def _unprotect_mcp_servers(servers: object, *, log: logging.Logger) -> tuple[dict[str, dict[str, object]], bool]:
    if not isinstance(servers, dict):
        return {}, False
    out: dict[str, dict[str, object]] = {}
    saw_plaintext = False
    for srv_name, srv_cfg in servers.items():
        if not isinstance(srv_cfg, dict):
            continue
        cloned: dict[str, object] = {}
        for k, v in srv_cfg.items():
            if k in _NESTED_SECRET_CONTAINER_KEYS and isinstance(v, dict):
                sub_out: dict[object, object] = {}
                for sub_k, sub_v in v.items():
                    if isinstance(sub_v, str) and sub_v.strip():
                        if is_encrypted_secret(sub_v):
                            try:
                                sub_out[sub_k] = decrypt_secret(sub_v)
                            except SecretDecryptionError:
                                log.error("Failed to decrypt MCP secret '%s.%s.%s'; clearing value.", srv_name, k, sub_k)
                                sub_out[sub_k] = ""
                        else:
                            saw_plaintext = True
                            sub_out[sub_k] = sub_v
                    else:
                        sub_out[sub_k] = sub_v
                cloned[k] = sub_out
            elif isinstance(v, str) and v.strip() and _is_nested_secret_key(str(k)):
                if is_encrypted_secret(v):
                    try:
                        cloned[k] = decrypt_secret(v)
                    except SecretDecryptionError:
                        log.error("Failed to decrypt MCP secret '%s.%s'; clearing value.", srv_name, k)
                        cloned[k] = ""
                else:
                    saw_plaintext = True
                    cloned[k] = v
            else:
                cloned[k] = v
        out[str(srv_name)] = cloned
    return out, saw_plaintext


@dataclass
class HeyNovaConfig:
    assistant_name: str = APP_NAME
    operator_name: str = ""
    avatar_gender: str = "female"  # "female" | "male"
    avatar_hair: str = "bob"       # "straight" | "bob" | "wavy"
    avatar_persona: str = "nova"
    assistant_age: str = "24"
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
    ui_theme: str = "system"  # "system" | "light" | "dark"
    cockpit_theme: str = "cyan"  # "cyan" | "emerald" | "crimson"
    show_cockpit_on_launch: bool = True
    notch_shape: str = "notch"  # "notch" | "island"
    notch_color: str = "#000000"
    eye_color: str = "#FFFFFF"
    notch_outfit: str = "none"  # "none" | "headphones" | "shades" | "glasses" | "bow"
    seasonal_looks: bool = True
    song_bar_style: str = "wave"  # "wave" | "line" | "pixels" | "bars" | "spark" | "hearts"
    in_bar_style: str = "bars"  # "bars" | "dots" | "off"
    behind_music: str = "album"  # "album" | "plain"
    app_dictation_styles: dict[str, str] = field(default_factory=dict)
    llm_base_url: str = "http://127.0.0.1:11434/v1"
    llm_model: str = "qwen2.5:7b"
    llm_timeout_s: float = 45.0
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    claude_model: str = "claude-3-7-sonnet-latest"
    deepseek_api_key: str = ""
    deepseek_model: str = "deepseek-reasoner"
    grok_api_key: str = ""
    grok_model: str = "grok-3-mini"
    mistral_api_key: str = ""
    mistral_model: str = "mistral-small-latest"
    perplexity_api_key: str = ""
    perplexity_model: str = "sonar-pro"
    ai_provider: str = "auto"  # "auto" | "gemini" | "openai" | "claude" | "deepseek" | "grok" | "mistral" | "perplexity" | "local"
    reasoning_effort: str = "standard"  # "standard" | "high" | "deep"
    active_work_mode: str = "assistant"  # "assistant" | "work" | "code" | "autopilot"
    active_project_id: int | None = None
    active_gem_id: str = "general"
    local_auto_fallback: bool = True
    stt_auto_fallback: bool = True
    gemini_api_key: str = ""
    gemini_fallback_keys: list[str] = field(default_factory=list)
    gemini_model: str = "gemini-3.5-flash-lite"
    openrouter_api_key: str = ""
    # Screen control / visual grounding (Run 2)
    screen_aim: str = "off"  # "off" | "claude" | "uitars"
    uitars_model: str = "bytedance/ui-tars-1.5-7b"
    uitars_url: str = "https://openrouter.ai/api/v1"
    uitars_timeout_secs: float = 20.0
    # Multi-monitor / DPI (Run 3)
    screen_max_dim: int = 1366
    screen_aim_max_dim: int = 1920
    screen_jpeg_quality: int = 85
    screen_settle_ms: int = 600
    screen_between_ms: int = 120
    screen_hold_after_ms: int = 1000
    screen_screens: str = "all"  # "all" | "main"
    screen_max_wide_looks: int = 3
    streaming_replies: bool = True
    show_text_replies: bool = False
    live_visual_actions: bool = True
    browser_cdp_port: int = 9222
    rag_folders: list[str] = field(default_factory=list)
    mcp_servers: dict[str, dict[str, object]] = field(default_factory=dict)
    pocket_remote_enabled: bool = False
    pocket_remote_port: int = 8766
    pocket_remote_pin: str = ""
    auto_check_updates: bool = True
    auto_update_last_checked_ts: float = 0.0
    hotkeys: HotkeyConfig = field(default_factory=HotkeyConfig)

    @classmethod
    def config_path(cls) -> Path:
        return get_data_dir() / "config.json"

    @classmethod
    def load(cls) -> HeyNovaConfig:
        log = logging.getLogger("heynova.config")
        path = cls.config_path()
        if not path.exists():
            cfg = cls()
            cfg.save()
            return cfg
        try:
            raw_text = path.read_text(encoding="utf-8")
            raw = json.loads(raw_text)
            if not isinstance(raw, dict):
                return cls()
            hk_raw = raw.pop("hotkeys", {})
            cfg = cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})
            if isinstance(hk_raw, dict):
                cfg.hotkeys = HotkeyConfig(
                    **{k: v for k, v in hk_raw.items() if k in HotkeyConfig.__dataclass_fields__}
                )
            if cfg.stt_model in {"whisper-tiny", "whisper-base"}:
                cfg.stt_model = "nemo-parakeet-tdt-0.6b-v3"
            if not isinstance(cfg.gemini_fallback_keys, list):
                cfg.gemini_fallback_keys = []

            saw_plaintext = False
            for field_name in SECRET_STR_FIELDS:
                val = getattr(cfg, field_name, "")
                if not isinstance(val, str) or not val.strip():
                    setattr(cfg, field_name, "")
                    continue
                if is_encrypted_secret(val):
                    try:
                        setattr(cfg, field_name, decrypt_secret(val))
                    except SecretDecryptionError:
                        log.error("Failed to decrypt config field '%s'; clearing value.", field_name)
                        setattr(cfg, field_name, "")
                else:
                    saw_plaintext = True

            clean_fallbacks: list[str] = []
            for idx, item in enumerate(cfg.gemini_fallback_keys):
                if not isinstance(item, str) or not item.strip():
                    continue
                if is_encrypted_secret(item):
                    try:
                        dec = decrypt_secret(item)
                        if dec:
                            clean_fallbacks.append(dec)
                    except SecretDecryptionError:
                        log.error("Failed to decrypt gemini_fallback_keys[%d]; skipping entry.", idx)
                else:
                    saw_plaintext = True
                    clean_fallbacks.append(item)
            cfg.gemini_fallback_keys = clean_fallbacks

            cfg.mcp_servers, mcp_plaintext = _unprotect_mcp_servers(cfg.mcp_servers, log=log)
            saw_plaintext = saw_plaintext or mcp_plaintext

            if saw_plaintext:
                backup_path = path.with_name(f"{path.name}.pre-dpapi.bak")
                if not backup_path.exists():
                    _atomic_write_text(backup_path, raw_text)
                cfg.save()

            return cfg
        except Exception:
            return cls()

    def save(self) -> None:
        path = self.config_path()
        payload = asdict(self)
        for field_name in SECRET_STR_FIELDS:
            val = payload.get(field_name, "")
            payload[field_name] = encrypt_secret(val) if isinstance(val, str) and val.strip() else ""
        fallbacks = payload.get("gemini_fallback_keys") or []
        payload["gemini_fallback_keys"] = [
            encrypt_secret(item) for item in fallbacks if isinstance(item, str) and item.strip()
        ]
        payload["mcp_servers"] = _protect_mcp_servers(payload.get("mcp_servers"))
        _atomic_write_text(path, json.dumps(payload, indent=2))
