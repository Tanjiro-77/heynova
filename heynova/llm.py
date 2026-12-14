"""Unified AI client supporting Gemini (multi-key + model rotation) and unlimited Local AI (Ollama / llama-server)."""

from __future__ import annotations

import base64
import ctypes
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave
import webbrowser
from collections.abc import Callable
from pathlib import Path

import httpx
import numpy as np

from heynova.config import MODELS_DIR, RUNTIME_DIR

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash")
LOCAL_AI_CANDIDATES: tuple[tuple[str, str], ...] = (
    ("Ollama", "http://127.0.0.1:11434/v1"),
    ("llama-server", "http://127.0.0.1:8080/v1"),
    ("LM Studio", "http://127.0.0.1:1234/v1"),
)


def parse_api_keys(raw: str | list[str] | None) -> list[str]:
    """Split single or multi-line/comma-separated API keys into a deduplicated ordered list."""
    if not raw:
        return []
    chunks = raw if isinstance(raw, list) else re.split(r"[\r\n,;]+", raw)
    keys: list[str] = []
    seen: set[str] = set()
    for part in chunks:
        cleaned = str(part).strip().strip('"').strip("'")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            keys.append(cleaned)
    return keys


def find_ollama_exe() -> str | None:
    """Locate Ollama executable if installed on Windows."""
    found = shutil.which("ollama")
    if found:
        return found
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    prog_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    for cand in (
        local_app / "Programs" / "Ollama" / "ollama.exe",
        prog_files / "Ollama" / "ollama.exe",
    ):
        if cand.is_file():
            return str(cand)
    return None


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("sullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def get_pc_ai_specs() -> dict[str, object]:
    """Read Windows physical & available RAM, free disk space, CPU cores, VC++ runtime, and optional NVIDIA VRAM."""
    ram_gb = 0.0
    avail_ram_gb = 0.0
    try:
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            ram_gb = round(stat.ullTotalPhys / (1024**3), 1)
            avail_ram_gb = round(stat.ullAvailPhys / (1024**3), 1)
    except Exception:
        pass

    disk_target = Path(os.environ.get("OLLAMA_MODELS") or Path.home())
    while not disk_target.exists() and disk_target.parent != disk_target:
        disk_target = disk_target.parent
    free_disk_gb = 0.0
    try:
        free_disk_gb = round(shutil.disk_usage(disk_target).free / (1024**3), 1)
    except Exception:
        pass

    gpu_name = ""
    vram_gb = 0.0
    nvsmi = shutil.which("nvidia-smi") or r"C:\Windows\System32\nvidia-smi.exe"
    if nvsmi and Path(nvsmi).is_file():
        try:
            res = subprocess.run(
                [nvsmi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=2,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and res.stdout.strip():
                parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
                gpu_name = parts[0] if parts else ""
                if len(parts) > 1:
                    vram_gb = round(float(parts[1]) / 1024.0, 1)
        except Exception:
            pass

    vcpp_ok = Path(r"C:\Windows\System32\vcruntime140_1.dll").is_file()
    return {
        "ram_gb": ram_gb,
        "avail_ram_gb": avail_ram_gb,
        "free_disk_gb": free_disk_gb,
        "cpu_cores": os.cpu_count() or 4,
        "gpu_name": gpu_name,
        "vram_gb": vram_gb,
        "vcpp_ok": vcpp_ok,
        "ollama_installed": bool(find_ollama_exe()),
    }


def _safe_ollama_env(force_cpu: bool = True) -> dict[str, str]:
    env = os.environ.copy()
    if force_cpu:
        env["OLLAMA_NUM_GPU"] = "0"
    env.setdefault("OLLAMA_FLASH_ATTENTION", "0")
    env.setdefault("OLLAMA_MAX_LOADED_MODELS", "1")
    env.setdefault("OLLAMA_NUM_PARALLEL", "1")
    return env


def restart_ollama_cpu_safe(base_url: str = "http://127.0.0.1:11434/v1") -> bool:
    """Restart Ollama in conservative CPU-safe mode (OLLAMA_NUM_GPU=0) after a runner crash (0xe06d7363)."""
    ollama_exe = find_ollama_exe()
    if not ollama_exe:
        return False
    for proc_name in ("ollama_llama_server.exe", "ollama app.exe", "ollama.exe"):
        try:
            subprocess.run(
                ["taskkill", "/IM", proc_name, "/F"],
                capture_output=True,
                timeout=3,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception:
            pass
    time.sleep(0.45)
    try:
        subprocess.Popen(
            [ollama_exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_safe_ollama_env(force_cpu=True),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception:
        return False
    for _ in range(16):
        time.sleep(0.4)
        ok, _ = probe_openai_models(base_url, timeout_s=0.8)
        if ok:
            return True
    return False


def _is_ollama_runner_crash(status_code: int, body: str) -> bool:
    low = (body or "").lower()
    if any(
        k in low
        for k in (
            "0xe06d7363",
            "runner process has terminated",
            "unable to allocate",
            "out of memory",
            "ggml",
            "vulkan",
            "cuda error",
            "directml",
        )
    ):
        return True
    return status_code >= 500


def diagnose_ollama_crash(model: str, raw_err: str) -> str:
    """Turn raw Ollama 500 / 0xe06d7363 C++ runner crashes into clear diagnosis + fix."""
    specs = get_pc_ai_specs()
    avail = float(specs.get("avail_ram_gb") or 0.0)
    tot = float(specs.get("ram_gb") or 0.0)
    vcpp_ok = bool(specs.get("vcpp_ok", True))
    low = (raw_err or "").lower()
    if not vcpp_ok:
        return (
            f"Ollama runner crashed (0xe06d7363) loading {model}: missing vcruntime140_1.dll. "
            "Install Microsoft Visual C++ 2015-2022 Redistributable (x64) and retry."
        )
    if "0xe06d7363" in low or "runner" in low or "allocate" in low or "memory" in low:
        return (
            f"Ollama runner crashed (0xe06d7363) loading '{model}' "
            f"(free RAM: {avail:.1f}/{tot:.1f} GB). "
            "Try closing heavy apps or switch Local Model to lighter 'qwen2.5:1.5b' and click Install Local AI."
        )
    return f"Local AI error for '{model}': {raw_err[:150]}"


def recommend_ai_setup(
    preferred_url: str = "", specs: dict[str, object] | None = None
) -> dict[str, object]:
    """Inspect PC specs + Ollama status and return recommended AI mode and local model."""
    hw = specs or get_pc_ai_specs()
    ram_gb = float(hw.get("ram_gb") or 0.0)
    avail_ram_gb = float(hw.get("avail_ram_gb") or 0.0)
    free_gb = float(hw.get("free_disk_gb") or 0.0)
    vram_gb = float(hw.get("vram_gb") or 0.0)
    gpu_name = str(hw.get("gpu_name") or "")
    ollama_installed = bool(hw.get("ollama_installed"))

    srv_label, srv_url, installed_models = detect_local_ai_server(preferred_url)
    hw_bits = [f"{ram_gb:.1f} GB RAM ({avail_ram_gb:.1f} GB free)" if avail_ram_gb > 0 else f"{ram_gb:.1f} GB RAM", f"{free_gb:.0f} GB disk"]
    if gpu_name and vram_gb > 0:
        hw_bits.append(f"{gpu_name} ({vram_gb:.1f} GB VRAM)")
    hw_summary = " • ".join(hw_bits)

    if ram_gb < 6.0 or free_gb < 4.0:
        return {
            **hw,
            "hw_summary": hw_summary,
            "can_run_local": False,
            "model_ready": False,
            "installed_models": installed_models,
            "server_label": srv_label or "",
            "server_url": srv_url or "",
            "recommended_provider": "gemini",
            "recommended_model": "",
            "approx_size_gb": 0.0,
            "headline": f"PC Specs ({hw_summary}) → Gemini Cloud AI Recommended",
            "detail": "Local AI models require at least 6 GB RAM and 4 GB free disk space. Gemini keeps HeyNova fast on this laptop.",
        }

    if (ram_gb >= 15.0 or vram_gb >= 6.0) and (avail_ram_gb == 0.0 or avail_ram_gb >= 5.2) and free_gb >= 8.0:
        rec_model, size_gb, tier = "qwen2.5:7b", 4.7, "Full Power Local AI"
    elif ram_gb >= 7.5 and (avail_ram_gb == 0.0 or avail_ram_gb >= 3.2) and free_gb >= 5.0:
        rec_model, size_gb, tier = "llama3.2:3b", 2.0, "Balanced Fast Local AI"
    else:
        rec_model, size_gb, tier = "qwen2.5:1.5b", 1.0, "Ultra-Light Local AI"

    model_ready = bool(installed_models) or bool(srv_url and ":8080" in srv_url)
    active_model = rec_model if (rec_model in installed_models or not installed_models) else installed_models[0]

    if model_ready:
        headline = f"PC Specs ({hw_summary}) → Local AI Ready ({active_model})"
        detail = f"{srv_label or 'Local AI'} is already running with {', '.join(installed_models[:3]) or active_model}."
    elif ollama_installed:
        headline = f"PC Specs ({hw_summary}) → Recommended: {rec_model} (~{size_gb:.1f} GB)"
        detail = f"Ollama is installed ({tier}). Click 'Install Local AI' to download {rec_model} for unlimited offline use."
    else:
        headline = f"PC Specs ({hw_summary}) → Recommended: {rec_model} (~{size_gb:.1f} GB)"
        detail = f"Ollama is not installed ({tier}). Click 'Install Local AI' to auto-install Ollama + {rec_model}, or use Gemini anytime."

    return {
        **hw,
        "hw_summary": hw_summary,
        "can_run_local": True,
        "model_ready": model_ready,
        "installed_models": installed_models,
        "server_label": srv_label or "",
        "server_url": srv_url or "http://127.0.0.1:11434/v1",
        "recommended_provider": "auto",
        "recommended_model": active_model,
        "approx_size_gb": size_gb,
        "headline": headline,
        "detail": detail,
    }


def probe_openai_models(
    base_url: str, api_key: str = "", timeout_s: float = 0.7
) -> tuple[bool, list[str]]:
    """Query an OpenAI-compatible `/models` endpoint and return (online, model_ids)."""
    url = base_url.strip().rstrip("/")
    if not url:
        return False, []
    headers: dict[str, str] = {}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    try:
        with httpx.Client(timeout=timeout_s) as client:
            r = client.get(f"{url}/models", headers=headers)
            if r.status_code != 200:
                return False, []
            data = r.json()
            models = [
                str(m["id"])
                for m in (data.get("data") or [])
                if isinstance(m, dict) and m.get("id")
            ]
            return True, models
    except Exception:
        return False, []


def detect_local_ai_server(
    preferred_url: str = "",
) -> tuple[str | None, str | None, list[str]]:
    """Probe preferred URL and common local AI servers concurrently (Ollama, llama-server, LM Studio)."""
    from concurrent.futures import ThreadPoolExecutor

    candidates: list[tuple[str, str]] = []
    pref = preferred_url.strip().rstrip("/")
    if pref:
        candidates.append(("Custom Local", pref))
    for label, url in LOCAL_AI_CANDIDATES:
        if url != pref:
            candidates.append((label, url))

    with ThreadPoolExecutor(max_workers=max(1, len(candidates))) as pool:
        futs = [pool.submit(probe_openai_models, url, "", 0.45) for _lbl, url in candidates]
        for (label, url), fut in zip(candidates, futs):
            try:
                online, models = fut.result(timeout=0.65)
                if online:
                    return label, url, models
            except Exception:
                continue
    return None, None, []


def detect_local_ai_summary(
    preferred_url: str = "", desired_model: str = "qwen2.5:7b"
) -> tuple[bool, str, str | None, list[str]]:
    """Return (ready, status_message, detected_url, model_ids) for Settings/Wizard UI."""
    label, url, models = detect_local_ai_server(preferred_url)
    target_model = (desired_model or "qwen2.5:7b").strip()
    if url and models:
        return (
            True,
            f"● Detected {label} ({', '.join(models[:3])}) — Unlimited Offline AI",
            url,
            models,
        )
    if url and (label == "llama-server" or ":8080" in url):
        return (True, f"● Connected to {label} at {url} — Unlimited Offline AI", url, models)
    if url:
        return (
            False,
            f"{label} is running with no models yet. Click 'Setup Ollama' to pull {target_model}.",
            url,
            [],
        )
    if find_ollama_exe():
        return (
            False,
            f"Ollama is installed. Click 'Setup Ollama' to start & pull {target_model}.",
            "http://127.0.0.1:11434/v1",
            [],
        )
    return (
        False,
        "No local AI running. Click 'Setup Ollama' to install free unlimited offline AI.",
        preferred_url or "http://127.0.0.1:11434/v1",
        [],
    )


def open_ollama_setup(model: str = "qwen2.5:7b") -> str:
    """Guide user to install Ollama or pull a local model in PowerShell cleanly."""
    clean_model = model.strip() or "qwen2.5:7b"
    if not re.fullmatch(r"[A-Za-z0-9._:/-]+", clean_model) or clean_model == "local-model":
        clean_model = "qwen2.5:7b"

    ollama_exe = find_ollama_exe()
    if ollama_exe:
        online, _ = probe_openai_models("http://127.0.0.1:11434/v1", timeout_s=0.6)
        if not online:
            try:
                subprocess.Popen(
                    [ollama_exe, "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except Exception:
                pass
        try:
            subprocess.Popen(
                ["powershell", "-NoExit", "-Command", f"& '{ollama_exe}' pull {clean_model}"],
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
            return f"Downloading '{clean_model}' in PowerShell. Click Auto-Detect once finished!"
        except Exception:
            return f"Run in PowerShell: ollama pull {clean_model}"

    webbrowser.open("https://ollama.com/download")
    return f"Opened ollama.com/download (or run: winget install Ollama.Ollama && ollama pull {clean_model})."


def install_ollama_and_model(
    model: str = "qwen2.5:7b",
    on_progress: Callable[[int, str], None] | None = None,
) -> tuple[bool, str, list[str]]:
    """Install Ollama silently if absent, start service, and pull model with live progress."""

    def _emit(pct: int, msg: str) -> None:
        if on_progress is not None:
            on_progress(pct, msg)

    clean_model = model.strip() or "qwen2.5:7b"
    if not re.fullmatch(r"[A-Za-z0-9._:/-]+", clean_model) or clean_model == "local-model":
        clean_model = "qwen2.5:7b"

    ollama_exe = find_ollama_exe()
    if not ollama_exe:
        installer_path = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
        _emit(2, "Downloading official Ollama installer...")
        try:
            with httpx.stream(
                "GET",
                "https://ollama.com/download/OllamaSetup.exe",
                follow_redirects=True,
                timeout=60.0,
            ) as resp:
                if resp.status_code != 200:
                    return False, f"Could not download Ollama installer (HTTP {resp.status_code}).", []
                total = int(resp.headers.get("content-length") or 0)
                downloaded = 0
                with open(installer_path, "wb") as fh:
                    for chunk in resp.iter_bytes(chunk_size=131072):
                        if not chunk:
                            continue
                        fh.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(40, max(2, int((downloaded / total) * 40)))
                            mb_done = downloaded / (1024 * 1024)
                            mb_tot = total / (1024 * 1024)
                            _emit(pct, f"Downloading Ollama ({mb_done:.0f}/{mb_tot:.0f} MB)...")
        except Exception as exc:
            return False, f"Failed to download Ollama installer: {exc}", []

        _emit(42, "Installing Ollama on Windows...")
        try:
            res = subprocess.run(
                [str(installer_path), "/SP-", "/SILENT", "/NORESTART"],
                capture_output=True,
                timeout=300,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            for _ in range(10):
                ollama_exe = find_ollama_exe()
                if ollama_exe:
                    break
                time.sleep(0.5)
            if not ollama_exe and res.returncode != 0:
                subprocess.Popen([str(installer_path)])
                return False, "Complete the Ollama setup window, then click Auto-Detect.", []
        except Exception as exc:
            return False, f"Ollama installation failed: {exc}", []
        finally:
            try:
                installer_path.unlink(missing_ok=True)
            except OSError:
                pass

    if not ollama_exe:
        return False, "Ollama installed, but executable was not found. Restart HeyNova or click Auto-Detect.", []

    _emit(46, "Starting local Ollama service...")
    online, existing_models = probe_openai_models("http://127.0.0.1:11434/v1", timeout_s=0.8)
    if not online:
        try:
            specs = get_pc_ai_specs()
            no_vram = float(specs.get("vram_gb") or 0.0) <= 0.0
            subprocess.Popen(
                [ollama_exe, "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=_safe_ollama_env(force_cpu=no_vram),
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception as exc:
            return False, f"Could not start Ollama service: {exc}", []
        for _ in range(24):
            time.sleep(0.5)
            online, existing_models = probe_openai_models("http://127.0.0.1:11434/v1", timeout_s=0.8)
            if online:
                break

    if not online:
        return False, "Ollama service did not start in time. Open Ollama once and retry.", []

    if clean_model in existing_models:
        _emit(100, f"● {clean_model} is already installed and ready!")
        return True, f"● {clean_model} is ready for Unlimited Local AI!", existing_models

    _emit(50, f"Downloading {clean_model} (this runs locally once)...")
    try:
        with httpx.Client(timeout=None) as client:
            with client.stream(
                "POST",
                "http://127.0.0.1:11434/api/pull",
                json={"name": clean_model, "stream": True},
            ) as r:
                if r.status_code != 200:
                    return False, f"Ollama pull error ({r.status_code}).", existing_models
                for line in r.iter_lines():
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    if obj.get("error"):
                        return False, f"Ollama pull failed: {obj['error']}", existing_models
                    status = str(obj.get("status") or "downloading")
                    completed = int(obj.get("completed") or 0)
                    total = int(obj.get("total") or 0)
                    if total > 0:
                        dl_pct = int((completed / total) * 100)
                        overall = min(99, 50 + int((completed / total) * 49))
                        gb_done = completed / (1024**3)
                        gb_tot = total / (1024**3)
                        _emit(
                            overall,
                            f"Downloading {clean_model}: {dl_pct}% ({gb_done:.2f}/{gb_tot:.2f} GB)",
                        )
                    else:
                        _emit(-1, f"{clean_model}: {status}...")
    except Exception as exc:
        return False, f"Failed downloading {clean_model}: {exc}", existing_models

    ok, models = probe_openai_models("http://127.0.0.1:11434/v1", timeout_s=1.5)
    if ok and models:
        _emit(100, f"● {clean_model} installed — Unlimited Local AI Ready!")
        return True, f"● {clean_model} installed — Unlimited Local AI Ready!", models
    return False, f"Finished pulling {clean_model}, click Auto-Detect to verify.", models


class LocalLLM:
    """Hybrid Zero-Limit AI client with Gemini rotation and seamless Local AI fallback."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434/v1",
        model: str = "llama3.2:3b",
        timeout_s: float = 45.0,
        provider: str = "local",
        gemini_api_key: str = "",
        gemini_model: str = "gemini-3.5-flash-lite",
        gemini_fallback_keys: list[str] | None = None,
        local_auto_fallback: bool = True,
        cloud_fallback_enabled: bool = False,
        num_ctx: int = 8192,
        openai_api_key: str = "",
        openai_model: str = "gpt-4o-mini",
        anthropic_api_key: str = "",
        claude_model: str = "claude-3-7-sonnet-latest",
        deepseek_api_key: str = "",
        deepseek_model: str = "deepseek-reasoner",
        grok_api_key: str = "",
        grok_model: str = "grok-3-mini",
        mistral_api_key: str = "",
        mistral_model: str = "mistral-small-latest",
        perplexity_api_key: str = "",
        perplexity_model: str = "sonar-pro",
        reasoning_effort: str = "standard",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.provider = provider
        self.gemini_api_key = gemini_api_key
        self.gemini_fallback_keys = list(gemini_fallback_keys or [])
        self.gemini_model = gemini_model
        self.local_auto_fallback = local_auto_fallback
        self.cloud_fallback_enabled = bool(cloud_fallback_enabled)
        self.num_ctx = max(2048, int(num_ctx or 8192))
        self.openai_api_key = openai_api_key
        self.openai_model = openai_model
        self.anthropic_api_key = anthropic_api_key
        self.claude_model = claude_model
        self.deepseek_api_key = deepseek_api_key
        self.deepseek_model = deepseek_model
        self.grok_api_key = grok_api_key
        self.grok_model = grok_model
        self.mistral_api_key = mistral_api_key
        self.mistral_model = mistral_model
        self.perplexity_api_key = perplexity_api_key
        self.perplexity_model = perplexity_model
        self.reasoning_effort = (reasoning_effort or "standard").strip().lower()
        self.last_error: str | None = None
        self.last_thinking_trace: str = ""
        self.active_backend: str = ""
        self._proc: subprocess.Popen | None = None
        self._ollama_started = False
        self._ollama_cpu_safe_mode = False
        self._http_lock = threading.Lock()
        self._client = httpx.Client(timeout=max(self.timeout_s, 60.0))
        self._key_cooldown_until: dict[str, float] = {}

    def _all_gemini_keys(self) -> list[str]:
        combined = [
            *parse_api_keys(self.gemini_api_key),
            *parse_api_keys(self.gemini_fallback_keys),
            *parse_api_keys(os.environ.get("GEMINI_API_KEY", "")),
            *parse_api_keys(os.environ.get("GEMINI_API_KEYS", "")),
        ]
        return parse_api_keys(combined)

    def _active_gemini_keys(self) -> list[str]:
        now = time.monotonic()
        keys = self._all_gemini_keys()
        ready = [k for k in keys if self._key_cooldown_until.get(k, 0.0) <= now]
        return ready

    def _effective_gemini_key(self) -> str:
        keys = self._active_gemini_keys() or self._all_gemini_keys()
        return keys[0] if keys else ""

    def _gemini_models(self) -> list[str]:
        primary = (self.gemini_model or "gemini-3.5-flash-lite").strip()
        ordered = [primary, *GEMINI_FALLBACK_MODELS]
        seen: set[str] = set()
        result: list[str] = []
        for m in ordered:
            if m and m not in seen:
                seen.add(m)
                result.append(m)
        return result

    def _allow_local_fallback(self) -> bool:
        return self.provider == "local" or (self.local_auto_fallback and self.provider != "gemini")

    def _effective_max_tokens(self, max_tokens: int) -> int:
        eff = (self.reasoning_effort or "standard").lower()
        if eff == "deep":
            return max(max_tokens, 2200)
        if eff == "high":
            return max(max_tokens, 1100)
        return max_tokens

    def _cloud_provider_targets(self) -> list[tuple[str, str, str, str, str]]:
        """Return ordered configured cloud endpoints: (id, kind, base_url, key, model)."""
        targets: list[tuple[str, str, str, str, str]] = []
        oai_k = (self.openai_api_key or os.environ.get("OPENAI_API_KEY", "")).strip()
        if oai_k:
            targets.append(("openai", "openai_compat", "https://api.openai.com/v1", oai_k, self.openai_model or "gpt-4o-mini"))
        ant_k = (self.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY", "")).strip()
        if ant_k:
            targets.append(("claude", "anthropic", "https://api.anthropic.com/v1", ant_k, self.claude_model or "claude-3-7-sonnet-latest"))
        ds_k = (self.deepseek_api_key or os.environ.get("DEEPSEEK_API_KEY", "")).strip()
        if ds_k:
            targets.append(("deepseek", "openai_compat", "https://api.deepseek.com/v1", ds_k, self.deepseek_model or "deepseek-reasoner"))
        grok_k = (self.grok_api_key or os.environ.get("XAI_API_KEY", "")).strip()
        if grok_k:
            targets.append(("grok", "openai_compat", "https://api.x.ai/v1", grok_k, self.grok_model or "grok-3-mini"))
        mis_k = (self.mistral_api_key or os.environ.get("MISTRAL_API_KEY", "")).strip()
        if mis_k:
            targets.append(("mistral", "openai_compat", "https://api.mistral.ai/v1", mis_k, self.mistral_model or "mistral-small-latest"))
        pplx_k = (self.perplexity_api_key or os.environ.get("PERPLEXITY_API_KEY", "")).strip()
        if pplx_k:
            targets.append(("perplexity", "openai_compat", "https://api.perplexity.ai", pplx_k, self.perplexity_model or "sonar-pro"))
        pref = (self.provider or "auto").strip().lower()
        if pref in {"openai", "claude", "deepseek", "grok", "mistral", "perplexity"}:
            targets.sort(key=lambda t: 0 if t[0] == pref else 1)
        return targets

    def _call_cloud_target(
        self,
        target: tuple[str, str, str, str, str],
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int,
    ) -> str | None:
        pid, kind, url, key, model = target
        eff_tokens = self._effective_max_tokens(max_tokens)
        eff = (self.reasoning_effort or "standard").lower()
        try:
            if kind == "anthropic":
                payload: dict[str, object] = {
                    "model": model,
                    "max_tokens": eff_tokens,
                    "system": system_prompt,
                    "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
                }
                if eff in {"high", "deep"}:
                    payload["thinking"] = {"type": "enabled", "budget_tokens": 2048 if eff == "deep" else 1024}
                r = self._client.post(
                    f"{url}/messages",
                    headers={
                        "x-api-key": key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if r.status_code != 200:
                    self.last_error = f"Claude error ({r.status_code}): {r.text[:140]}"
                    return None
                data = r.json()
                thoughts: list[str] = []
                texts: list[str] = []
                for blk in data.get("content") or []:
                    if not isinstance(blk, dict):
                        continue
                    if blk.get("type") == "thinking" and blk.get("thinking"):
                        thoughts.append(str(blk["thinking"]))
                    elif blk.get("type") == "text" and blk.get("text"):
                        texts.append(str(blk["text"]))
                self.last_thinking_trace = "\n".join(thoughts).strip()
                out = "\n".join(texts).strip()
                if out:
                    self.active_backend = f"Claude ({model})"
                    self.last_error = None
                    return out
                return None

            # OpenAI-compatible cloud endpoints (OpenAI, DeepSeek, Grok, Mistral, Perplexity)
            full_msgs = [{"role": "system", "content": system_prompt}, *messages]
            payload = {
                "model": model,
                "messages": full_msgs,
                "max_tokens": eff_tokens,
            }
            if pid == "openai" and eff in {"high", "deep"} and (model.startswith("o") or "gpt-5" in model):
                payload["reasoning_effort"] = "high" if eff == "deep" else "medium"
            r = self._client.post(
                f"{url}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
            if r.status_code != 200:
                self.last_error = f"{pid.title()} error ({r.status_code}): {r.text[:140]}"
                return None
            data = r.json()
            msg = ((data.get("choices") or [{}])[0].get("message") or {})
            content = str(msg.get("content") or "").strip()
            rc = str(msg.get("reasoning_content") or "").strip()
            if "<think>" in content and "</think>" in content:
                t_start = content.find("<think>") + 7
                t_end = content.find("</think>")
                rc = (rc + "\n" + content[t_start:t_end]).strip()
                content = content[t_end + 8:].strip()
            self.last_thinking_trace = rc
            if content:
                self.active_backend = f"{pid.title()} ({model})"
                self.last_error = None
                return content
        except Exception as exc:
            self.last_error = f"{pid.title()} request failed: {exc}"
        return None

    def list_installed_ollama_models(self, refresh: bool = False) -> dict[str, object]:
        """Return installed Ollama model metadata from `/api/tags`."""
        from heynova.ollama_service import pick_best_installed_model, query_ollama_tags

        tags = query_ollama_tags(self.base_url, use_cache=not refresh)
        names = list(tags.get("model_names") or [])
        active = pick_best_installed_model(self.model, names) if names else (self.model or "llama3.2:3b")
        return {**tags, "active_model": active}

    def _resolve_local_target(self) -> tuple[str, str] | None:
        from heynova.ollama_service import pick_best_installed_model, query_ollama_tags

        online, models = probe_openai_models(self.base_url, self.openai_api_key)
        target_url = self.base_url
        if not online and not self.openai_api_key.strip():
            tags = query_ollama_tags(self.base_url, timeout=1.5, use_cache=True)
            if tags.get("online") and tags.get("model_names"):
                target_url = str(tags["v1_url"])
                models = list(tags["model_names"])
                online = True
        if not online and not self.openai_api_key.strip():
            self.try_autostart_llama_server()
            self.try_autostart_ollama()
            _lbl, detected_url, detected_models = detect_local_ai_server(self.base_url)
            if detected_url:
                target_url = detected_url
                models = detected_models
                online = True

        if not online:
            return None

        req_model = (self.model or "").strip()
        if models:
            chosen = pick_best_installed_model(req_model, models)
        else:
            chosen = req_model or "llama3.2:3b"
        return target_url, chosen

    def is_local_online(self) -> bool:
        online, models = probe_openai_models(self.base_url, self.openai_api_key)
        if online:
            return True if self.openai_api_key.strip() else bool(models or "llama" in self.base_url or "8080" in self.base_url)
        if not self.openai_api_key.strip():
            _lbl, detected_url, detected_models = detect_local_ai_server(self.base_url)
            return bool(detected_url and (detected_models or "8080" in detected_url))
        return False

    def is_online(self) -> bool:
        if self.provider == "local":
            return self.is_local_online()
        has_gem = bool(self._active_gemini_keys())
        if self.provider == "gemini":
            return has_gem or (self.local_auto_fallback and self.is_local_online())
        return has_gem or self.is_local_online()

    def status_text(self) -> str:
        gem_total = len(self._all_gemini_keys())
        gem_ready = len(self._active_gemini_keys())
        local_target = None
        online, models = probe_openai_models(self.base_url, self.openai_api_key, timeout_s=1.0)
        if online and (models or self.openai_api_key.strip() or "8080" in self.base_url):
            local_target = (self.base_url, models[0] if models else self.model)
        elif not self.openai_api_key.strip():
            lbl, url, d_models = detect_local_ai_server(self.base_url)
            if url and (d_models or "8080" in url):
                local_target = (lbl or url, d_models[0] if d_models else self.model)

        if self.provider == "local":
            if local_target:
                return f"Local Unlimited Ready ({local_target[1]})"
            return "Local AI Offline (install/start Ollama or llama-server)"

        if gem_ready > 0 and local_target:
            return f"Hybrid Unlimited: Gemini ({gem_ready} key{'s' if gem_ready > 1 else ''}) + Local ({local_target[1]})"
        if gem_ready > 0:
            return f"Gemini Ready ({self.gemini_model}, {gem_ready} key{'s' if gem_ready > 1 else ''})"
        if gem_total > 0 and local_target:
            return f"Gemini Limit Reached -> Using Local Unlimited ({local_target[1]})"
        if local_target:
            return f"Local Unlimited Active ({local_target[1]})"
        if gem_total > 0:
            return "Gemini key rate-limited/expired (configure Local Ollama for unlimited backup)"
        return "No AI Engine Ready (add Gemini key or start Ollama)"

    def _gemini_post(self, api_key: str, model: str, payload: dict[str, object]) -> tuple[dict | None, int | None, str]:
        url = f"{GEMINI_API_BASE}/{model}:generateContent"
        try:
            with self._http_lock:
                r = self._client.post(
                    url,
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                )
            if r.status_code == 200:
                return r.json(), 200, ""
            try:
                err_msg = r.json().get("error", {}).get("message", r.text[:160])
            except Exception:
                err_msg = r.text[:160]
            return None, r.status_code, err_msg
        except Exception as exc:
            return None, None, str(exc)

    def _gemini_generate_with_rotation(self, payload: dict[str, object]) -> list[dict[str, object]] | None:
        keys = self._active_gemini_keys()
        if not keys:
            if self._all_gemini_keys():
                self.last_error = "All Gemini API keys are currently rate-limited or expired."
            else:
                self.last_error = "Gemini API key is missing."
            return None

        models = self._gemini_models()
        last_err = ""

        for key in keys:
            key_invalid = False
            for model in models:
                data, status, err_msg = self._gemini_post(key, model, payload)
                if data is not None:
                    candidates = data.get("candidates") or []
                    if candidates:
                        first_cand = candidates[0] if isinstance(candidates[0], dict) else {}
                        content = first_cand.get("content")
                        parts = content.get("parts") if isinstance(content, dict) else None
                        if parts:
                            self._key_cooldown_until.pop(key, None)
                            self.last_error = None
                            self.active_backend = f"Gemini ({model})"
                            return list(parts)
                        last_err = f"Gemini ({model}) returned empty content."
                        continue
                    last_err = f"Gemini ({model}) returned no candidates."
                    continue

                last_err = f"Gemini error ({status}): {err_msg}" if status else f"Gemini request failed: {err_msg}"
                low = err_msg.lower()
                if status in (401, 403) or (status == 400 and ("api key" in low or "expired" in low or "invalid" in low)):
                    self._key_cooldown_until[key] = time.monotonic() + 3600.0
                    key_invalid = True
                    break
                if status == 429 or "quota" in low or "rate limit" in low or "resource_exhausted" in low:
                    # Short cooldown allows free-tier RPM recovery while rotating to backup key/model immediately.
                    self._key_cooldown_until[key] = time.monotonic() + 60.0
                    continue
                if status == 404 or "not found" in low or "not supported" in low:
                    continue
            if key_invalid:
                continue

        self.last_error = last_err or "Gemini request failed."
        return None

    def _ollama_native_chat(
        self,
        base_v1_url: str,
        model: str,
        messages: list[dict[str, object]],
        max_tokens: int,
        temperature: float,
        tools: list[dict[str, object]] | None = None,
        num_gpu: int = 0,
        num_ctx: int | None = None,
    ) -> tuple[dict[str, object] | None, str]:
        """Call Ollama native /api/chat with explicit CPU/context options to bypass 0xe06d7363 GPU/VRAM crashes."""
        root_url = base_v1_url.rstrip("/")
        if root_url.endswith("/v1"):
            root_url = root_url[:-3]
        native_url = f"{root_url}/api/chat"
        eff_ctx = int(num_ctx if num_ctx is not None else getattr(self, "num_ctx", 8192))
        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {
                "num_gpu": int(num_gpu),
                "num_ctx": eff_ctx,
                "num_predict": int(max_tokens),
                "temperature": float(temperature),
            },
        }
        if tools:
            payload["tools"] = tools
        try:
            with httpx.Client(timeout=max(self.timeout_s, 90.0)) as client:
                r = client.post(native_url, json=payload)
                if r.status_code != 200:
                    return None, f"HTTP {r.status_code}: {r.text[:200]}"
                data = r.json()
                msg = data.get("message")
                if not isinstance(msg, dict):
                    return None, "Ollama native API returned empty message."
                return dict(msg), ""
        except Exception as exc:
            return None, str(exc)

    def _list_ollama_models_by_size(self, base_v1_url: str) -> list[str]:
        root_url = base_v1_url.rstrip("/")
        if root_url.endswith("/v1"):
            root_url = root_url[:-3]
        try:
            with httpx.Client(timeout=2.0) as client:
                r = client.get(f"{root_url}/api/tags")
                if r.status_code != 200:
                    return []
                raw = (r.json() or {}).get("models") or []
                sorted_m = sorted(
                    [m for m in raw if isinstance(m, dict) and m.get("name")],
                    key=lambda m: int(m.get("size") or 0),
                )
                return [str(m["name"]) for m in sorted_m]
        except Exception:
            return []

    def _openai_chat_completions(
        self,
        messages: list[dict[str, object]],
        max_tokens: int = 450,
        tools: list[dict[str, object]] | None = None,
        temperature: float = 0.3,
    ) -> dict[str, object] | None:
        resolved = self._resolve_local_target()
        if resolved is None:
            if not self.last_error:
                self.last_error = "Local AI server offline (start Ollama or llama-server)."
            return None

        target_url, target_model = resolved
        is_ollama = "11434" in target_url or not self.openai_api_key.strip()
        if self._ollama_cpu_safe_mode and is_ollama:
            msg_cpu, err_cpu = self._ollama_native_chat(
                target_url,
                target_model,
                messages,
                max_tokens=max_tokens,
                temperature=temperature,
                tools=tools,
                num_gpu=0,
                num_ctx=2048,
            )
            if msg_cpu is not None:
                self.last_error = None
                self.active_backend = f"Local CPU-Safe ({target_model})"
                return msg_cpu

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.openai_api_key.strip():
            headers["Authorization"] = f"Bearer {self.openai_api_key.strip()}"

        payload: dict[str, object] = {
            "model": target_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools

        raw_err = ""
        status_code = 0
        try:
            with httpx.Client(timeout=max(self.timeout_s, 60.0)) as client:
                r = client.post(f"{target_url}/chat/completions", headers=headers, json=payload)
                status_code = r.status_code
                if r.status_code == 200:
                    data = r.json()
                    choices = data.get("choices") or []
                    if not choices:
                        self.last_error = "Local AI returned no choices."
                        return None
                    self.last_error = None
                    self.active_backend = f"Local ({target_model})"
                    return dict(choices[0].get("message") or {})
                raw_err = r.text[:240]
        except Exception as exc:
            raw_err = str(exc)

        # Auto-recover from Ollama runner crashes (e.g. NTSTATUS 0xe06d7363 C++ GPU/VRAM/OOM crash)
        if _is_ollama_runner_crash(status_code, raw_err) and is_ollama:
            for ctx_sz in (2048, 1024):
                msg_rec, err_rec = self._ollama_native_chat(
                    target_url,
                    target_model,
                    messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    tools=tools,
                    num_gpu=0,
                    num_ctx=ctx_sz,
                )
                if msg_rec is not None:
                    self._ollama_cpu_safe_mode = True
                    self.last_error = None
                    self.active_backend = f"Local CPU-Safe ({target_model})"
                    return msg_rec
                if err_rec:
                    raw_err = err_rec

            # Try smaller installed models (smallest file size first) if current model exhausted RAM
            for alt_model in self._list_ollama_models_by_size(target_url):
                if alt_model == target_model:
                    continue
                msg_alt, err_alt = self._ollama_native_chat(
                    target_url,
                    alt_model,
                    messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    tools=tools,
                    num_gpu=0,
                    num_ctx=1024,
                )
                if msg_alt is not None:
                    self._ollama_cpu_safe_mode = True
                    self.model = alt_model
                    self.last_error = None
                    self.active_backend = f"Local Light Fallback ({alt_model})"
                    return msg_alt
                if err_alt:
                    raw_err = err_alt

            # Last automatic attempt: restart real local Ollama daemon in pure CPU-safe env
            if "11434" in target_url and restart_ollama_cpu_safe(target_url):
                msg_rs, err_rs = self._ollama_native_chat(
                    target_url,
                    target_model,
                    messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    tools=tools,
                    num_gpu=0,
                    num_ctx=1024,
                )
                if msg_rs is not None:
                    self._ollama_cpu_safe_mode = True
                    self.last_error = None
                    self.active_backend = f"Local CPU-Safe ({target_model})"
                    return msg_rs
                if err_rs:
                    raw_err = err_rs

            self.last_error = diagnose_ollama_crash(target_model, raw_err)
            return None

        self.last_error = (
            f"Local AI error ({status_code}): {raw_err[:160]}"
            if status_code
            else f"Local AI request failed: {raw_err[:160]}"
        )
        return None

    def openai_generate_raw(
        self,
        system_prompt: str,
        messages: list[dict[str, object]],
        tools: list[dict[str, object]] | None = None,
        max_tokens: int = 450,
        on_delta: Callable[[str], None] | None = None,
    ) -> dict[str, object] | None:
        """Call Ollama native streaming `/api/chat` (preferred) or OpenAI-compatible `/chat/completions`."""
        full_msgs: list[dict[str, object]] = [{"role": "system", "content": system_prompt}, *messages]
        resolved = self._resolve_local_target()
        if resolved is not None and not self.openai_api_key.strip() and "11434" in resolved[0]:
            from heynova.ollama_service import ollama_chat_stream

            target_url, target_model = resolved
            res = ollama_chat_stream(
                base_url=target_url,
                model=target_model,
                messages=full_msgs,
                tools=tools,
                temperature=0.25,
                max_tokens=max_tokens,
                num_ctx=getattr(self, "num_ctx", 8192),
                timeout=max(self.timeout_s, 60.0),
                on_delta=on_delta,
            )
            if res.get("ok"):
                self.model = target_model
                self.active_backend = f"Ollama ({target_model})"
                self.last_error = None
                msg: dict[str, object] = {"role": "assistant", "content": str(res.get("content") or "")}
                if res.get("tool_calls"):
                    msg["tool_calls"] = res["tool_calls"]
                return msg
        return self._openai_chat_completions(full_msgs, max_tokens=max_tokens, tools=tools, temperature=0.25)

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 400,
        history: list[dict[str, str]] | None = None,
    ) -> str | None:
        self.last_thinking_trace = ""
        eff_tokens = self._effective_max_tokens(max_tokens)
        eff = (self.reasoning_effort or "standard").lower()
        eff_sys = system_prompt
        if eff in {"high", "deep"} and "reason carefully" not in system_prompt.lower():
            eff_sys = (
                f"{system_prompt}\n\n[Reasoning Effort: {eff.upper()}] "
                "Analyze edge cases, verify facts step-by-step internally, and deliver a thorough, accurate response."
            )

        cloud_msgs: list[dict[str, str]] = [
            {"role": str(t.get("role", "user")), "content": str(t.get("content", ""))} for t in (history or [])
        ]
        cloud_msgs.append({"role": "user", "content": user_prompt})
        pref = (self.provider or "local").strip().lower()
        messages: list[dict[str, object]] = [{"role": "system", "content": eff_sys}, *cloud_msgs]

        # Local-first routing (Ollama primary; cloud only when explicitly selected or cloud_fallback_enabled)
        if pref == "local" or (pref == "auto" and not getattr(self, "cloud_fallback_enabled", False)):
            msg = self._openai_chat_completions(messages, max_tokens=eff_tokens, temperature=0.3)
            if msg:
                text = str(msg.get("content") or "").strip()
                if text:
                    return text
            if not getattr(self, "cloud_fallback_enabled", False):
                return None

        # Explicit non-Gemini cloud provider priority (ChatGPT / Claude / DeepSeek / Grok / Mistral / Perplexity)
        tried_providers: set[str] = set()
        if pref in {"openai", "claude", "deepseek", "grok", "mistral", "perplexity"}:
            for tgt in self._cloud_provider_targets():
                if tgt[0] == pref:
                    tried_providers.add(tgt[0])
                    out = self._call_cloud_target(tgt, eff_sys, cloud_msgs, eff_tokens)
                    if out:
                        return out

        # Gemini primary (or cloud fallback when enabled)
        if pref in {"auto", "gemini", "local"} and self._active_gemini_keys():
            if pref != "local" or getattr(self, "cloud_fallback_enabled", False):
                contents: list[dict[str, object]] = []
                for turn in history or []:
                    role = "model" if turn.get("role") == "assistant" else "user"
                    contents.append({"role": role, "parts": [{"text": turn.get("content", "")}]})
                contents.append({"role": "user", "parts": [{"text": user_prompt}]})
                reply = self._gemini_generate_contents(eff_sys, contents, eff_tokens)
                if reply:
                    return reply

        # Cloud fallback across remaining configured BYOK cloud providers
        if pref in {"auto", "local"} and (pref != "local" or getattr(self, "cloud_fallback_enabled", False)):
            for tgt in self._cloud_provider_targets():
                if tgt[0] in tried_providers:
                    continue
                out = self._call_cloud_target(tgt, eff_sys, cloud_msgs, eff_tokens)
                if out:
                    return out

        if pref != "local" and not self._allow_local_fallback():
            self.last_error = self.last_error or "Configured AI provider key is missing or exhausted."
            return None

        if pref not in {"local", "auto"} or getattr(self, "cloud_fallback_enabled", False):
            msg = self._openai_chat_completions(messages, max_tokens=eff_tokens, temperature=0.3)
            if not msg:
                return None
            text = str(msg.get("content") or "").strip()
            return text or None
        return None

    def chat_stream(
        self,
        system_prompt: str,
        user_prompt: str,
        on_token: Callable[[str], None] | None = None,
        max_tokens: int = 450,
        history: list[dict[str, str]] | None = None,
    ) -> str | None:
        """Stream LLM response tokens in real time (Gemini SSE or local OpenAI/Ollama SSE)."""
        # 1. Gemini SSE stream (skipped when local is primary or user disables cloud fallback)
        pref = (self.provider or "local").strip().lower()
        use_cloud_first = pref == "gemini" or (pref == "auto" and getattr(self, "cloud_fallback_enabled", False))
        if use_cloud_first and self._active_gemini_keys():
            contents: list[dict[str, object]] = []
            for turn in history or []:
                role = "model" if turn.get("role") == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": turn.get("content", "")}]})
            contents.append({"role": "user", "parts": [{"text": user_prompt}]})
            payload: dict[str, object] = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"maxOutputTokens": max_tokens},
            }
            for key in self._active_gemini_keys():
                for model in self._gemini_models():
                    url = f"{GEMINI_API_BASE}/{model}:streamGenerateContent?alt=sse"
                    chunks: list[str] = []
                    try:
                        with self._client.stream(
                            "POST",
                            url,
                            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                            json=payload,
                        ) as r:
                            if r.status_code != 200:
                                continue
                            for line in r.iter_lines():
                                if not line or not line.startswith("data:"):
                                    continue
                                raw_json = line[5:].strip()
                                if raw_json == "[DONE]":
                                    break
                                try:
                                    obj = json.loads(raw_json)
                                except Exception:
                                    continue
                                for cand in obj.get("candidates") or []:
                                    for part in (cand.get("content") or {}).get("parts") or []:
                                        if isinstance(part, dict) and not part.get("thought") and part.get("text"):
                                            tok = str(part["text"])
                                            chunks.append(tok)
                                            if on_token is not None:
                                                on_token(tok)
                        if chunks:
                            self.active_backend = f"Gemini ({model})"
                            self.last_error = None
                            return "".join(chunks).strip()
                    except Exception:
                        continue

        # 2. Local OpenAI / Ollama SSE stream
        if self._allow_local_fallback():
            resolved = self._resolve_local_target()
            if resolved is not None:
                target_url, target_model = resolved
                messages: list[dict[str, object]] = [{"role": "system", "content": system_prompt}]
                for turn in history or []:
                    messages.append({"role": turn.get("role", "user"), "content": turn.get("content", "")})
                messages.append({"role": "user", "content": user_prompt})
                if "11434" in target_url and not self.openai_api_key.strip():
                    from heynova.ollama_service import ollama_chat_stream

                    res = ollama_chat_stream(
                        base_url=target_url,
                        model=target_model,
                        messages=messages,
                        temperature=0.3,
                        max_tokens=max_tokens,
                        num_ctx=getattr(self, "num_ctx", 8192),
                        timeout=max(self.timeout_s, 60.0),
                        on_delta=on_token,
                    )
                    if res.get("ok") and str(res.get("content") or "").strip():
                        self.model = target_model
                        self.active_backend = f"Ollama ({target_model})"
                        self.last_error = None
                        return str(res["content"]).strip()
                headers: dict[str, str] = {"Content-Type": "application/json"}
                if self.openai_api_key.strip():
                    headers["Authorization"] = f"Bearer {self.openai_api_key.strip()}"
                chunks_loc: list[str] = []
                try:
                    with httpx.Client(timeout=max(self.timeout_s, 60.0)) as client:
                        with client.stream(
                            "POST",
                            f"{target_url}/chat/completions",
                            headers=headers,
                            json={
                                "model": target_model,
                                "messages": messages,
                                "temperature": 0.3,
                                "max_tokens": max_tokens,
                                "stream": True,
                            },
                        ) as r:
                            if r.status_code == 200:
                                for line in r.iter_lines():
                                    if not line or not line.startswith("data:"):
                                        continue
                                    raw_json = line[5:].strip()
                                    if raw_json == "[DONE]":
                                        break
                                    try:
                                        obj = json.loads(raw_json)
                                    except Exception:
                                        continue
                                    delta = ((obj.get("choices") or [{}])[0].get("delta") or {}).get("content")
                                    if delta:
                                        tok = str(delta)
                                        chunks_loc.append(tok)
                                        if on_token is not None:
                                            on_token(tok)
                                if chunks_loc:
                                    self.active_backend = f"Local ({target_model})"
                                    self.last_error = None
                                    return "".join(chunks_loc).strip()
                except Exception:
                    pass

        # 3. Seamless non-stream fallback
        full = self.chat(system_prompt, user_prompt, max_tokens=max_tokens, history=history)
        if full and on_token is not None:
            on_token(full)
        return full

    def transcribe_audio(
        self, audio_f32: np.ndarray, sample_rate: int = 16000, language: str = "auto"
    ) -> str | None:
        """Multilingual speech transcription using Gemini inline audio/wav."""
        if audio_f32.size == 0:
            return ""
        if not self._active_gemini_keys():
            return None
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
        return (res or "").strip() or None

    def ask_with_image(self, question: str, png_b64: str, max_tokens: int = 350) -> str | None:
        if self.provider != "local" and self._active_gemini_keys():
            parts = [
                {"text": question},
                {"inline_data": {"mime_type": "image/png", "data": png_b64}},
            ]
            reply = self._gemini_generate(
                "You are HeyNova. Answer concisely based on the user's screen.",
                parts,
                max_tokens,
            )
            if reply:
                return reply
            if not self._allow_local_fallback():
                return None

        if self.provider != "local" and not self._allow_local_fallback():
            return None

        messages: list[dict[str, object]] = [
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
        ]
        msg = self._openai_chat_completions(messages, max_tokens=max_tokens, temperature=0.2)
        if not msg:
            return None
        text = str(msg.get("content") or "").strip()
        return text or None

    def _gemini_generate(
        self, system_prompt: str, parts: list[dict[str, object]], max_tokens: int
    ) -> str | None:
        return self._gemini_generate_contents(
            system_prompt, [{"role": "user", "parts": parts}], max_tokens
        )

    def _gemini_generate_contents(
        self, system_prompt: str, contents: list[dict[str, object]], max_tokens: int
    ) -> str | None:
        payload: dict[str, object] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_tokens},
        }
        resp_parts = self._gemini_generate_with_rotation(payload)
        if not resp_parts:
            return None
        thoughts = [
            str(p.get("text"))
            for p in resp_parts
            if isinstance(p, dict) and p.get("thought") and p.get("text") is not None
        ]
        if thoughts:
            self.last_thinking_trace = "\n".join(thoughts).strip()
        text = "".join(
            str(p.get("text"))
            for p in resp_parts
            if isinstance(p, dict) and not p.get("thought") and p.get("text") is not None
        ).strip()
        if not text:
            self.last_error = "Gemini returned an empty response."
            return None
        return text

    def gemini_generate_raw(
        self,
        system_prompt: str,
        contents: list[dict[str, object]],
        tools: list[dict[str, object]] | None = None,
        max_tokens: int = 450,
    ) -> list[dict[str, object]] | None:
        """Call Gemini generateContent with multi-key/model rotation and return content parts."""
        payload: dict[str, object] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        if tools:
            payload["tools"] = [{"function_declarations": tools}]
        return self._gemini_generate_with_rotation(payload)

    def try_autostart_ollama(self) -> bool:
        """Start local Ollama background service if installed and not already responding."""
        if self._ollama_started:
            return False
        online, _ = probe_openai_models("http://127.0.0.1:11434/v1", timeout_s=0.6)
        if online:
            return False
        ollama_exe = find_ollama_exe()
        if not ollama_exe:
            return False
        self._ollama_started = True
        try:
            specs = get_pc_ai_specs()
            no_vram = float(specs.get("vram_gb") or 0.0) <= 0.0
            subprocess.Popen(
                [ollama_exe, "serve"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=_safe_ollama_env(force_cpu=no_vram),
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            time.sleep(0.9)
            ok, _ = probe_openai_models("http://127.0.0.1:11434/v1", timeout_s=1.0)
            return ok
        except Exception:
            return False

    def try_autostart_llama_server(self) -> bool:
        """Start bundled runtime/llama/llama-server.exe if GGUF model exists."""
        if self._proc is not None and self._proc.poll() is None:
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
