"""Hybrid React/Three.js UI host using PySide6 QWebEngineView, QWebChannel, and authenticated loopback HTTP."""

from __future__ import annotations

import datetime as dt
import functools
import http.server
import json
import mimetypes
import platform
import secrets
import socketserver
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QEventLoop, QFile, QIODevice, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QVBoxLayout, QWidget

from heynova.config import HeyNovaConfig
from heynova.show_me_overlay import ShowMeDemoOverlay
from heynova.cockpit_theme import get_cockpit_palette
from heynova.startup import register_start_menu_shortcut, set_startup_enabled
from heynova.storage import LocalStore
from heynova.voice import VoicePlayer

FRONTEND_DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def _inject_qwebchannel(web: QWebEngineView) -> None:
    """Inject PySide6's bundled qwebchannel.js at DocumentCreation so window.QWebChannel exists."""
    qf = QFile(":/qtwebchannel/qwebchannel.js")
    if qf.open(QIODevice.OpenModeFlag.ReadOnly):
        js_bytes = bytes(qf.readAll())
        qf.close()
        script = QWebEngineScript()
        script.setName("qwebchannel_boot")
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(False)
        script.setSourceCode(js_bytes.decode("utf-8", errors="ignore"))
        web.page().scripts().insert(script)


class _ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _make_handler(bridge_ref: "WebUIBridge", dist_dir: Path, token: str):
    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

        def _check_auth(self) -> bool:
            auth = self.headers.get("Authorization", "")
            if auth == f"Bearer {token}":
                return True
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if qs.get("token", [""])[0] == token:
                return True
            self.send_error(401, "Unauthorized")
            return False

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/state":
                if not self._check_auth():
                    return
                body = json.dumps(bridge_ref.snapshot()).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            candidate = (dist_dir / rel).resolve()
            try:
                candidate.relative_to(dist_dir.resolve())
            except ValueError:
                self.send_error(403)
                return
            if not candidate.is_file():
                candidate = dist_dir / "index.html"
            if not candidate.is_file():
                self.send_error(404, "Frontend dist not built")
                return

            ctype, _ = mimetypes.guess_type(str(candidate))
            if str(candidate).endswith(".webm"):
                ctype = "video/webm"
            data = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/action":
                self.send_error(404)
                return
            if not self._check_auth():
                return
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(min(length, 1024 * 1024))
            try:
                req = json.loads(raw.decode("utf-8"))
            except Exception:
                self.send_error(400, "Invalid JSON")
                return
            res = bridge_ref.dispatch_action(str(req.get("action", "")), dict(req.get("payload") or {}))
            body = json.dumps(res).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return _Handler


class WebUIBridge(QObject):
    """QWebChannel-exposed bridge holding live React state and dispatching Qt signals."""

    stateUpdated = Signal(str)
    actionTriggered = Signal(str, dict)

    def __init__(self, cfg: HeyNovaConfig, store: LocalStore | None = None, view_mode: str = "cockpit") -> None:
        super().__init__()
        self.cfg = cfg
        self.store = store
        self.view_mode = view_mode
        self._thinking = False
        self._status = "idle"
        self._status_label = "READY"
        self._audio_level = 0.0
        self._voice_emotion = "neutral"
        self._voice_backend = "local-piper-stonic"
        self._requested_panel: str | None = None
        self._ollama_info: dict[str, Any] = {"online": False, "models": [], "model_names": []}
        self._ollama_last_probe = 0.0
        self._media = {"active": False, "title": "", "artist": "", "lyric": "", "progress": 0.0}
        self._active_window = {"category": "desktop", "label": "HeyNova Cockpit"}
        self._stream: list[dict[str, Any]] = [
            {
                "id": "boot-1",
                "role": "HEYNOVA",
                "body": 'Desktop Cockpit online. Press START AI, say "Hey Nova", or type an instruction below.',
                "timestamp": dt.datetime.now().strftime("%H:%M"),
            }
        ]
        self._stream_buf = ""
        self._stream_id = ""
        self._lock = threading.RLock()

    def _refresh_ollama_info(self, force: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        if not force and (now - self._ollama_last_probe) < 5.0 and self._ollama_last_probe > 0:
            return self._ollama_info
        try:
            from heynova.ollama_service import query_ollama_tags

            self._ollama_info = query_ollama_tags(self.cfg.llm_base_url, timeout=0.9, use_cache=not force)
            self._ollama_last_probe = now
        except Exception:
            pass
        return self._ollama_info

    def push_state(self) -> None:
        self.stateUpdated.emit(json.dumps(self.snapshot()))

    def snapshot(self) -> dict[str, Any]:
        ollama = self._refresh_ollama_info(force=False)
        with self._lock:
            tasks_cnt = 0
            mem_cnt = 0
            notes_cnt = 0
            headlines: list[str] = []
            notes_list: list[dict[str, Any]] = []
            if self.store is not None:
                try:
                    tasks = self.store.list_tasks(include_done=False)
                    tasks_cnt = len(tasks)
                    headlines.extend([f"Task: {t['title']}" for t in tasks[:3]])
                    notes = self.store.list_moment_notes(limit=15)
                    notes_cnt = len(notes)
                    notes_list = notes
                    mem_cnt = len(self.store.list_memories(limit=50))
                except Exception:
                    pass
            if not headlines:
                headlines = [
                    f"Ollama Local Brain ({self.cfg.llm_model or 'llama3.2:3b'}) · num_ctx {getattr(self.cfg, 'num_ctx', 8192)}",
                    "Unified Stonic + ULTRON + HeyNova Tool Engine active",
                    "Local Neural Piper + Stonic Emotion Voice Engine ready",
                ]

            return {
                "view": self.view_mode,
                "config": {
                    "setup_completed": bool(self.cfg.setup_completed),
                    "cockpit_theme": (self.cfg.cockpit_theme or "cyan").lower(),
                    "operator_name": self.cfg.operator_name or "Arnav",
                    "assistant_name": self.cfg.assistant_name or "Nova",
                    "avatar_gender": self.cfg.avatar_gender or "female",
                    "avatar_hair": self.cfg.avatar_hair or "bob",
                    "avatar_persona": self.cfg.avatar_persona or "nova",
                    "assistant_age": self.cfg.assistant_age or "24",
                    "user_title": self.cfg.user_title or "",
                    "language": self.cfg.language or "auto",
                    "ai_provider": self.cfg.ai_provider or "local",
                    "gemini_model": self.cfg.gemini_model or "gemini-3.5-flash-lite",
                    "llm_model": self.cfg.llm_model or "llama3.2:3b",
                    "num_ctx": int(getattr(self.cfg, "num_ctx", 8192)),
                    "cloud_fallback_enabled": bool(getattr(self.cfg, "cloud_fallback_enabled", False)),
                    "ollama_online": bool(ollama.get("online", False)),
                    "ollama_models": list(ollama.get("models") or []),
                    "gemini_api_key_set": bool(self.cfg.gemini_api_key),
                    "voice_enabled": bool(self.cfg.voice_enabled),
                    "wake_word_enabled": bool(self.cfg.wake_word_enabled),
                    "startup_enabled": False,
                },
                "telemetry": {
                    "status": self._status,
                    "status_label": self._status_label,
                    "audio_level": self._audio_level,
                    "voice_emotion": self._voice_emotion,
                    "voice_backend": self._voice_backend,
                    "requested_panel": self._requested_panel,
                    "thinking": self._thinking,
                    "tasks_count": tasks_cnt,
                    "memories_count": mem_cnt,
                    "notes_count": notes_cnt,
                    "headlines": headlines,
                    "notes": notes_list,
                    "media": dict(self._media),
                    "active_window": dict(self._active_window),
                    "mic_devices": [{"index": None, "name": "System Default Microphone"}],
                    "mic_level": 0.0,
                    "ram_gb": 12,
                    "cpu_label": platform.processor().split(" ")[0] or "Desktop CPU",
                },
                "stream": list(self._stream[-40:]),
            }

    def dispatch_action(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        if action == "set_theme" and payload.get("theme"):
            self.cfg.cockpit_theme = str(payload["theme"]).lower()
            try:
                self.cfg.save()
            except Exception:
                pass
            self.push_state()
        elif action == "switch_model" and payload.get("model"):
            self.cfg.llm_model = str(payload["model"]).strip()
            self.cfg.ai_provider = "local"
            try:
                self.cfg.save()
            except Exception:
                pass
            self.push_state()
        elif action == "toggle_cloud_fallback":
            cur = bool(getattr(self.cfg, "cloud_fallback_enabled", False))
            self.cfg.cloud_fallback_enabled = bool(payload.get("enabled", not cur))
            try:
                self.cfg.save()
            except Exception:
                pass
            self.push_state()
        elif action == "refresh_models":
            self._refresh_ollama_info(force=True)
            self.push_state()
        elif action == "toggle_thinking":
            self._thinking = bool(payload.get("enabled", not self._thinking))
            self.push_state()
        elif action == "refresh_state":
            self._refresh_ollama_info(force=False)
            self.push_state()
        elif action == "clear_requested_panel":
            self._requested_panel = None
        elif action in {"memory_list", "memory_read", "memory_save", "memory_consolidate"}:
            from heynova.tool_registry import handle_soul_memory

            act = {"memory_list": "list", "memory_read": "read", "memory_save": "write", "memory_consolidate": "consolidate"}[action]
            res = handle_soul_memory({"action": act, **payload})
            self.actionTriggered.emit(action, payload)
            return res
        elif action in {"skills_list", "skills_read", "skills_save", "skills_delete"}:
            from heynova.tool_registry import handle_manage_skills

            act = action.removeprefix("skills_")
            res = handle_manage_skills({"action": act, **payload})
            self.actionTriggered.emit(action, payload)
            return res
        elif action == "discover_tools":
            from heynova.agent import TOOL_DECLARATIONS
            from heynova.tool_registry import discover_tools

            return discover_tools(TOOL_DECLARATIONS, str(payload.get("query") or ""), int(payload.get("limit") or 20))
        elif action == "routines_action":
            from heynova.tool_registry import handle_routine

            return handle_routine(payload)
        elif action == "world_brief":
            from heynova.agent import TOOL_DECLARATIONS
            from heynova.tool_registry import dispatch_merged_tool

            return dispatch_merged_tool("world_briefing", payload, all_declarations=TOOL_DECLARATIONS) or {"ok": False}
        elif action == "test_connection":
            from heynova.ollama_service import query_ollama_tags

            tags = query_ollama_tags(self.cfg.llm_base_url, timeout=2.0, use_cache=False)
            if tags.get("online"):
                models = ", ".join(tags.get("model_names") or []) or "none"
                return {"ok": True, "online": True, "message": f"Ollama online ({models})"}
            return {"ok": False, "online": False, "message": f"Ollama offline or unreachable: {tags.get('error', '')}"}
        elif action == "save_settings":
            for key in (
                "operator_name",
                "assistant_name",
                "avatar_persona",
                "avatar_gender",
                "avatar_hair",
                "language",
                "llm_model",
                "ai_provider",
                "gemini_api_key",
            ):
                if key in payload and payload[key] is not None:
                    setattr(self.cfg, key, str(payload[key]).strip())
            if "num_ctx" in payload:
                self.cfg.num_ctx = max(2048, int(payload["num_ctx"]))
            if "voice_enabled" in payload:
                self.cfg.voice_enabled = bool(payload["voice_enabled"])
            if "wake_word_enabled" in payload:
                self.cfg.wake_word_enabled = bool(payload["wake_word_enabled"])
            try:
                self.cfg.save()
            except Exception:
                pass
            self.push_state()
        self.actionTriggered.emit(action, payload)
        return {"ok": True}

    @Slot(str, str, result=str)
    def invokeAction(self, action: str, payload_json: str) -> str:  # noqa: N802
        try:
            payload = json.loads(payload_json or "{}")
        except Exception:
            payload = {}
        return json.dumps(self.dispatch_action(action, payload))


class LoopbackStaticServer:
    """Thread-safe authenticated static + JSON server for QWebEngineView."""

    def __init__(self, bridge: WebUIBridge, dist_dir: Path = FRONTEND_DIST_DIR) -> None:
        self.token = secrets.token_urlsafe(24)
        self.dist_dir = dist_dir
        handler_cls = _make_handler(bridge, dist_dir, self.token)
        self._httpd = _ThreadedHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def build_url(self, view: str = "cockpit", **extra: str) -> str:
        params = [f"api_port={self.port}", f"token={self.token}", f"view={view}"]
        for k, v in extra.items():
            params.append(f"{k}={v}")
        return f"http://127.0.0.1:{self.port}/?{'&'.join(params)}"

    def shutdown(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:
            pass


class StonicWebCockpitWindow(QMainWindow):
    """PySide6 QWebEngineView hosting Stonic's real React + Three.js Cockpit UI."""

    command_submitted = Signal(str)
    voice_requested = Signal()
    dictate_requested = Signal()
    write_requested = Signal()
    magic_paste_requested = Signal()
    meeting_requested = Signal()
    pocket_requested = Signal()
    open_memory_requested = Signal()
    open_skills_requested = Signal()
    open_soul_requested = Signal()
    open_settings_requested = Signal()
    open_xray_requested = Signal()
    open_teach_requested = Signal()
    open_canvas_requested = Signal()
    open_dashboard_requested = Signal()
    open_tour_requested = Signal()
    open_feedback_requested = Signal()
    new_chat_requested = Signal()
    overlay_demo_requested = Signal()
    theme_changed = Signal(str)
    thinking_toggled = Signal(bool)
    model_switched = Signal(str)
    cloud_fallback_toggled = Signal(bool)
    settings_updated = Signal()
    voice_test_requested = Signal(str)

    def __init__(self, cfg: HeyNovaConfig, store: LocalStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.store = store
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowTitle("HeyNova")
        from heynova.tray import _load_tray_icon
        from heynova.config import ASSETS_DIR

        self.setWindowIcon(_load_tray_icon(ASSETS_DIR))
        self.setMinimumSize(1180, 720)
        self.resize(1340, 820)

        self.bridge = WebUIBridge(cfg, store, view_mode="cockpit")
        self.bridge.actionTriggered.connect(self._on_web_action)
        self._server = LoopbackStaticServer(self.bridge)

        self.web = QWebEngineView(self)
        self.web.page().setBackgroundColor(QColor("#000000"))
        _inject_qwebchannel(self.web)
        self._channel = QWebChannel(self.web.page())
        self._channel.registerObject("novaHost", self.bridge)
        self.web.page().setWebChannel(self._channel)
        self.web.load(QUrl(self._server.build_url("cockpit")))

        root = QWidget(self)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.web)
        self.setCentralWidget(root)

    def _on_web_action(self, action: str, payload: dict[str, Any]) -> None:
        signal_map = {
            "toggle_voice": self.voice_requested,
            "toggle_dictate": self.dictate_requested,
            "toggle_write": self.write_requested,
            "magic_paste": self.magic_paste_requested,
            "toggle_meeting": self.meeting_requested,
            "toggle_pocket": self.pocket_requested,
            "open_memory": self.open_memory_requested,
            "open_skills": self.open_skills_requested,
            "open_soul": self.open_soul_requested,
            "open_settings": self.open_settings_requested,
            "open_xray": self.open_xray_requested,
            "open_teach": self.open_teach_requested,
            "open_canvas": self.open_canvas_requested,
            "open_dashboard": self.open_dashboard_requested,
            "open_first_contact": self.open_tour_requested,
            "open_feedback": self.open_feedback_requested,
            "new_chat": self.new_chat_requested,
            "overlay_demo": self.overlay_demo_requested,
        }
        if action == "submit_command" and payload.get("text"):
            txt = str(payload["text"]).strip()
            self.append_user_message(txt)
            self.command_submitted.emit(txt)
        elif action == "set_theme" and payload.get("theme"):
            self.theme_changed.emit(str(payload["theme"]).lower())
        elif action == "switch_model" and payload.get("model"):
            self.model_switched.emit(str(payload["model"]).strip())
        elif action == "toggle_cloud_fallback":
            self.cloud_fallback_toggled.emit(bool(getattr(self.cfg, "cloud_fallback_enabled", False)))
        elif action == "toggle_thinking":
            self.thinking_toggled.emit(bool(payload.get("enabled", False)))
        elif action == "save_settings":
            self.settings_updated.emit()
        elif action == "test_expressive_voice" and payload.get("text"):
            self.voice_test_requested.emit(str(payload["text"]))
        elif action == "window_minimize":
            self.showMinimized()
        elif action == "window_maximize":
            self.showNormal() if self.isMaximized() else self.showMaximized()
        elif action == "window_close":
            self.hide()
        elif action == "run_show_me_demo":
            self._launch_native_show_me(payload)
        elif action in signal_map:
            signal_map[action].emit()

    def _launch_native_show_me(self, payload: dict[str, Any]) -> None:
        pal = get_cockpit_palette(str(payload.get("theme") or self.cfg.cockpit_theme or "cyan"))
        ov = ShowMeDemoOverlay(
            palette=pal,
            assistant_name=str(payload.get("assistant_name") or self.cfg.assistant_name or "Nova"),
            operator_name=str(payload.get("operator_name") or self.cfg.operator_name or "Arnav"),
            gender=str(payload.get("gender") or self.cfg.avatar_gender or "female"),
            hair=str(payload.get("hair") or self.cfg.avatar_hair or "bob"),
        )
        ov.start()

    def set_status(self, mode: str, text: str, badge_state: str) -> None:
        self.bridge._status = (badge_state or "idle").lower()
        self.bridge._status_label = (text or badge_state or "READY").upper()
        self.bridge.push_state()

    def set_audio_level(self, level: float) -> None:
        self.bridge._audio_level = float(level)
        self.bridge.push_state()

    def set_voice_emotion(self, emotion: str, backend: str = "local-piper-stonic") -> None:
        self.bridge._voice_emotion = str(emotion or "neutral").strip().lower()
        self.bridge._voice_backend = backend
        self.bridge.push_state()

    def open_panel(self, panel_id: str) -> None:
        self.bridge._requested_panel = panel_id
        self.bridge.push_state()
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def append_user_message(self, text: str) -> None:
        if text.strip():
            self.bridge._stream.append(
                {
                    "id": f"u-{time.time_ns()}",
                    "role": "OPERATOR",
                    "body": text.strip(),
                    "timestamp": dt.datetime.now().strftime("%H:%M"),
                }
            )
            self.bridge.push_state()

    def show_reply(self, text: str) -> None:
        if text.strip():
            self.bridge._stream.append(
                {
                    "id": f"r-{time.time_ns()}",
                    "role": "HEYNOVA",
                    "body": text.strip(),
                    "timestamp": dt.datetime.now().strftime("%H:%M"),
                }
            )
            self.bridge.push_state()

    def stream_reply_start(self) -> None:
        self.bridge._stream_buf = ""
        self.bridge._stream_id = f"s-{time.time_ns()}"
        self.bridge._stream.append(
            {
                "id": self.bridge._stream_id,
                "role": "HEYNOVA",
                "body": "...",
                "timestamp": dt.datetime.now().strftime("%H:%M"),
            }
        )
        self.bridge.push_state()

    def stream_reply_chunk(self, piece: str) -> None:
        self.bridge._stream_buf += piece
        if self.bridge._stream:
            self.bridge._stream[-1]["body"] = self.bridge._stream_buf
            self.bridge.push_state()

    def stream_reply_finish(self) -> None:
        self.bridge._stream_id = ""

    def append_tool_step(self, step: int, total: int, label: str) -> None:
        self.bridge._stream.append(
            {
                "id": f"a-{time.time_ns()}",
                "role": "ACTION",
                "toolName": f"Step {step}/{total}" if total else f"Step {step}",
                "inputJson": label,
                "timestamp": dt.datetime.now().strftime("%H:%M"),
            }
        )
        self.bridge.push_state()

    def update_media(self, active: bool, title: str, artist: str, lyric: str, progress: float) -> None:
        self.bridge._media = {
            "active": bool(active),
            "title": title,
            "artist": artist,
            "lyric": lyric,
            "progress": float(progress),
        }
        self.bridge.push_state()

    def set_foreground_context(self, category: str, short_label: str) -> None:
        self.bridge._active_window = {"category": category, "label": short_label or "Desktop"}
        self.bridge.push_state()

    def set_cockpit_theme(self, theme_id: str) -> None:
        self.cfg.cockpit_theme = theme_id
        self.bridge.push_state()

    def sync_from_config(self) -> None:
        self.bridge.push_state()

    def shutdown_ui(self) -> None:
        self._server.shutdown()


class StonicWebFirstContactDialog(QDialog):
    """Frameless QWebEngineView First Contact 9-step cinema onboarding dialog."""

    def __init__(
        self,
        cfg: HeyNovaConfig,
        parent: QWidget | None = None,
        *,
        initial_query: dict[str, str] | None = None,
    ) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._demo_overlay: ShowMeDemoOverlay | None = None
        self._voice = VoicePlayer(
            enabled=bool(cfg.voice_enabled),
            language=cfg.language or "auto",
            gemini_api_key=cfg.gemini_api_key or "",
            avatar_gender=cfg.avatar_gender or "female",
            avatar_persona=cfg.avatar_persona or "nova",
        )
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setWindowTitle("HeyNova · First Contact")
        from heynova.tray import _load_tray_icon
        from heynova.config import ASSETS_DIR

        self.setWindowIcon(_load_tray_icon(ASSETS_DIR))
        scr = QApplication.primaryScreen()
        tw, th = 1160, 690
        if scr is not None:
            avail = scr.availableGeometry()
            tw = min(1160, max(880, avail.width() - 40))
            th = min(690, max(580, avail.height() - 40))
        self.setFixedSize(tw, th)

        self.bridge = WebUIBridge(cfg, store=None, view_mode="first_contact")
        self.bridge.actionTriggered.connect(self._on_action)
        self._server = LoopbackStaticServer(self.bridge)

        self.web = QWebEngineView(self)
        self.web.page().setBackgroundColor(QColor("#02060a"))
        _inject_qwebchannel(self.web)
        self._channel = QWebChannel(self.web.page())
        self._channel.registerObject("novaHost", self.bridge)
        self.web.page().setWebChannel(self._channel)
        self.web.load(QUrl(self._server.build_url("first_contact", **(initial_query or {}))))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.web)

    def _on_action(self, action: str, payload: dict[str, Any]) -> None:
        if action == "window_minimize":
            self.showMinimized()
        elif action == "window_close":
            self._voice.stop()
            self._server.shutdown()
            self.reject()
        elif action == "speak":
            text = str(payload.get("text") or "").strip()
            if text:
                if payload.get("gender"):
                    self._voice.avatar_gender = str(payload["gender"])
                if payload.get("persona"):
                    self._voice.avatar_persona = str(payload["persona"])
                self._voice.speak_text(text)
        elif action == "run_show_me_demo":
            pal = get_cockpit_palette(str(payload.get("theme") or self.cfg.cockpit_theme or "cyan"))
            self._demo_overlay = ShowMeDemoOverlay(
                palette=pal,
                assistant_name=str(payload.get("assistant_name") or "Nova"),
                operator_name=str(payload.get("operator_name") or "Arnav"),
                gender=str(payload.get("gender") or "female"),
                hair=str(payload.get("hair") or "bob"),
            )
            self._demo_overlay.start()
        elif action == "finish_first_contact":
            self.cfg.operator_name = str(payload.get("operator_name") or self.cfg.operator_name)
            self.cfg.assistant_name = str(payload.get("assistant_name") or "Nova")
            self.cfg.avatar_gender = str(payload.get("avatar_gender") or "female")
            self.cfg.avatar_hair = str(payload.get("avatar_hair") or "bob")
            self.cfg.avatar_persona = str(payload.get("avatar_persona") or "nova")
            self.cfg.assistant_age = str(payload.get("assistant_age") or "24")
            self.cfg.user_title = str(payload.get("user_title") or "")
            self.cfg.language = str(payload.get("language") or "auto")
            self.cfg.ai_provider = str(payload.get("ai_provider") or "auto")
            if payload.get("gemini_api_key"):
                self.cfg.gemini_api_key = str(payload["gemini_api_key"]).strip()
            self.cfg.gemini_model = str(payload.get("gemini_model") or self.cfg.gemini_model)
            self.cfg.llm_model = str(payload.get("llm_model") or self.cfg.llm_model)
            self.cfg.voice_enabled = bool(payload.get("voice_enabled", True))
            self.cfg.wake_word_enabled = bool(payload.get("wake_word_enabled", True))
            self.cfg.cockpit_theme = str(payload.get("cockpit_theme") or "cyan")
            self.cfg.accepted_eula = True
            self.cfg.setup_completed = True
            try:
                self.cfg.save()
                if payload.get("startup_enabled") is not None:
                    set_startup_enabled(bool(payload["startup_enabled"]))
                threading.Thread(target=register_start_menu_shortcut, daemon=True).start()
            except Exception:
                pass
            self._server.shutdown()
            self.accept()

    def closeEvent(self, event) -> None:
        self._server.shutdown()
        super().closeEvent(event)


def web_frontend_ready() -> bool:
    """Return True when the compiled Vite/React/Three.js bundle is available."""
    return (FRONTEND_DIST_DIR / "index.html").is_file()


def create_cockpit_window(cfg: HeyNovaConfig, store: LocalStore, parent: QWidget | None = None):
    """Instantiate the real WebGL/React Cockpit when built, else fallback to QPainter Cockpit."""
    if web_frontend_ready():
        return StonicWebCockpitWindow(cfg, store, parent=parent)
    from heynova.cockpit_ui import HeyNovaCockpitWindow
    return HeyNovaCockpitWindow(cfg, store, parent=parent)


def create_first_contact_dialog(cfg: HeyNovaConfig, parent: QWidget | None = None):
    """Instantiate the real WebGL/React First Contact experience when built, else QPainter fallback."""
    if web_frontend_ready():
        return StonicWebFirstContactDialog(cfg, parent=parent)
    from heynova.setup_wizard import SetupWizardDialog
    return SetupWizardDialog(cfg, parent=parent)


def run_headless_api_server(port: int = 18790, token: str = "") -> None:
    """Run HeyNova's authenticated HTTP backend + Local Ollama Agent + Piper Voice for Electron UI."""
    cfg = HeyNovaConfig.load()
    store = LocalStore()
    initial_view = "cockpit" if cfg.setup_completed else "first_contact"
    bridge = WebUIBridge(cfg, store=store, view_mode=initial_view)

    from heynova.agent import NovaAgent
    from heynova.llm import LocalLLM
    from heynova.voice import VoicePlayer

    llm = LocalLLM(
        base_url=cfg.llm_base_url,
        model=cfg.llm_model,
        provider=cfg.ai_provider,
        gemini_api_key=cfg.gemini_api_key,
        num_ctx=getattr(cfg, "num_ctx", 8192),
        cloud_fallback_enabled=getattr(cfg, "cloud_fallback_enabled", False),
    )
    voice = VoicePlayer(
        enabled=cfg.voice_enabled,
        language=cfg.language,
        gemini_api_key=cfg.gemini_api_key,
        cloud_tts_fallback=getattr(cfg, "cloud_fallback_enabled", False),
        emotion_enabled=getattr(cfg, "voice_emotion_enabled", True),
        avatar_gender=cfg.avatar_gender,
        avatar_persona=cfg.avatar_persona,
        on_speaking_level=lambda lvl: setattr(bridge, "_audio_level", float(lvl)),
        on_emotion_changed=lambda emo: setattr(bridge, "_voice_emotion", str(emo)),
    )
    agent = NovaAgent(llm=llm, store=store, cfg=cfg)
    history: list[dict[str, str]] = []

    server = LoopbackStaticServer(bridge)
    if token:
        server.token = token
    if port and server.port != port:
        try:
            server._httpd.shutdown()
            from http.server import ThreadingHTTPServer

            server._httpd = ThreadingHTTPServer(("127.0.0.1", int(port)), _make_handler(bridge, FRONTEND_DIST_DIR, server.token))
            server.port = int(server._httpd.server_address[1])
            threading.Thread(target=server._httpd.serve_forever, daemon=True).start()
        except Exception:
            pass

    def _on_action(act: str, payload: dict[str, Any]) -> None:
        if act == "switch_model" and payload.get("model"):
            llm.model = str(payload["model"]).strip()
            llm.provider = "local"
        elif act == "toggle_cloud_fallback":
            llm.cloud_fallback_enabled = bool(getattr(cfg, "cloud_fallback_enabled", False))
            voice.cloud_tts_fallback = llm.cloud_fallback_enabled
        elif act == "save_settings":
            llm.model = cfg.llm_model
            llm.num_ctx = getattr(cfg, "num_ctx", 8192)
            voice.enabled = cfg.voice_enabled
            voice.avatar_gender = cfg.avatar_gender
            voice.avatar_persona = cfg.avatar_persona
        elif act in {"speak", "test_expressive_voice"} and payload.get("text"):
            voice.speak_text(str(payload["text"]))
        elif act == "finish_first_contact":
            cfg.operator_name = str(payload.get("operator_name") or cfg.operator_name)
            cfg.assistant_name = str(payload.get("assistant_name") or "Nova")
            cfg.avatar_gender = str(payload.get("avatar_gender") or "female")
            cfg.avatar_hair = str(payload.get("avatar_hair") or "bob")
            cfg.avatar_persona = str(payload.get("avatar_persona") or "nova")
            cfg.ai_provider = str(payload.get("ai_provider") or "local")
            cfg.llm_model = str(payload.get("llm_model") or "llama3.2:3b")
            cfg.cockpit_theme = str(payload.get("cockpit_theme") or "cyan")
            cfg.setup_completed = True
            cfg.accepted_eula = True
            cfg.save()
            bridge.view_mode = "cockpit"
            bridge.push_state()
        elif act == "open_first_contact":
            bridge.view_mode = "first_contact"
            bridge.push_state()
        elif act == "submit_command" and payload.get("text"):
            user_txt = str(payload["text"]).strip()
            bridge._stream.append(
                {"id": f"u-{time.time_ns()}", "role": "OPERATOR", "body": user_txt, "timestamp": dt.datetime.now().strftime("%H:%M")}
            )
            bridge._status = "thinking"
            bridge._status_label = "THINKING"
            bridge.push_state()

            def _worker() -> None:
                from heynova.voice_engine.local_expressive_tts import ReplyChunkAggregator

                agg = ReplyChunkAggregator(first_min_chars=80, next_min_chars=200)
                streamed = 0

                def _on_delta(tok: str) -> None:
                    nonlocal streamed
                    for s in agg.feed(tok):
                        if voice.speak_text(s):
                            streamed += 1

                reply = agent.run(user_txt, history=history[-12:], language=cfg.language, on_delta=_on_delta) or "Done."
                history.append({"role": "user", "content": user_txt})
                history.append({"role": "assistant", "content": reply})
                if streamed == 0:
                    voice.speak_text(reply)
                else:
                    rem = agg.flush()
                    if rem:
                        voice.speak_text(rem)
                bridge._stream.append(
                    {"id": f"r-{time.time_ns()}", "role": "HEYNOVA", "body": reply, "timestamp": dt.datetime.now().strftime("%H:%M")}
                )
                bridge._status = "idle"
                bridge._status_label = "READY"
                bridge.push_state()

            threading.Thread(target=_worker, daemon=True).start()

    bridge.actionTriggered.connect(_on_action)
    print(json.dumps({"event": "ready", "port": server.port, "token": server.token, "url": server.build_url(initial_view)}), flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="HeyNova Stonic Web/Electron Backend Host")
    parser.add_argument("--api-only", action="store_true")
    parser.add_argument("--port", type=int, default=18790)
    parser.add_argument("--token", type=str, default="")
    args = parser.parse_args()
    run_headless_api_server(port=args.port, token=args.token)
