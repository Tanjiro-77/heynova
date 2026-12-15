"""Local Ollama discovery, streaming chat, tool-calling, and runtime tuning."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable


DEFAULT_OLLAMA_V1_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_ROOT_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "llama3.2:3b"
DEFAULT_NUM_CTX = 8192

_TAGS_CACHE_LOCK = threading.Lock()
_TAGS_CACHE: dict[str, Any] = {"ts": 0.0, "root": "", "payload": None}
_CPU_SAFE_MODE = False


def normalize_ollama_root(base_url: str | None = None) -> str:
    """Return the Ollama HTTP root URL (without `/v1` or `/api` suffix)."""
    raw = str(base_url or DEFAULT_OLLAMA_ROOT_URL).strip().rstrip("/")
    for suffix in ("/v1/chat/completions", "/api/chat", "/api/tags", "/v1", "/api"):
        if raw.lower().endswith(suffix):
            raw = raw[: -len(suffix)].rstrip("/")
    return raw or DEFAULT_OLLAMA_ROOT_URL


def normalize_ollama_v1(base_url: str | None = None) -> str:
    """Return the OpenAI-compatible `/v1` URL for the Ollama server."""
    return f"{normalize_ollama_root(base_url)}/v1"


def _http_json(
    url: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: float = 3.0,
) -> dict[str, Any]:
    data = None
    headers = {"Accept": "application/json"}
    method = "GET"
    if payload is not None:
        method = "POST"
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return json.loads(raw) if raw.strip() else {}


def pick_best_installed_model(
    configured_model: str | None,
    installed_names: list[str],
) -> str:
    """Pick `configured_model` if installed, else prefer local Ollama chat/tool models."""
    cfg = str(configured_model or "").strip()
    names = [str(n).strip() for n in (installed_names or []) if str(n).strip()]
    if not names:
        return cfg or DEFAULT_OLLAMA_MODEL

    if cfg in names:
        return cfg
    if cfg and ":" not in cfg and f"{cfg}:latest" in names:
        return f"{cfg}:latest"
    lowered = {n.lower(): n for n in names}
    if cfg and cfg.lower() in lowered:
        return lowered[cfg.lower()]

    for pref in ("llama3.2:3b", "llama3.2", "llama3.1", "qwen2.5:7b", "qwen2.5", "mistral"):
        for n in names:
            if n.lower() == pref or n.lower().startswith(pref):
                return n
    return names[0]


def query_ollama_tags(
    base_url: str | None = None,
    *,
    timeout: float = 2.0,
    use_cache: bool = True,
    cache_ttl_sec: float = 3.0,
) -> dict[str, Any]:
    """Query Ollama `/api/tags` (and `/api/ps`) and normalize installed model metadata."""
    root = normalize_ollama_root(base_url)
    now = time.monotonic()
    if use_cache:
        with _TAGS_CACHE_LOCK:
            cached = _TAGS_CACHE.get("payload")
            if (
                isinstance(cached, dict)
                and _TAGS_CACHE.get("root") == root
                and (now - float(_TAGS_CACHE.get("ts") or 0.0)) < cache_ttl_sec
            ):
                return dict(cached)

    result: dict[str, Any] = {
        "online": False,
        "root_url": root,
        "v1_url": f"{root}/v1",
        "models": [],
        "model_names": [],
        "running_models": [],
        "error": "",
    }
    try:
        data = _http_json(f"{root}/api/tags", timeout=timeout)
        models_raw = data.get("models") if isinstance(data, dict) else []
        parsed_models: list[dict[str, Any]] = []
        names: list[str] = []
        for entry in models_raw or []:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or entry.get("model") or "").strip()
            if not name:
                continue
            details = entry.get("details") if isinstance(entry.get("details"), dict) else {}
            size_bytes = int(entry.get("size") or 0)
            parsed_models.append(
                {
                    "name": name,
                    "size_bytes": size_bytes,
                    "size_gb": round(size_bytes / (1024 ** 3), 2) if size_bytes else 0.0,
                    "family": str(details.get("family") or ""),
                    "parameter_size": str(details.get("parameter_size") or ""),
                    "quantization": str(details.get("quantization_level") or ""),
                    "format": str(details.get("format") or ""),
                }
            )
            names.append(name)
        result["online"] = True
        result["models"] = parsed_models
        result["model_names"] = names
    except Exception as exc:
        result["error"] = str(exc)

    if result["online"]:
        try:
            ps_data = _http_json(f"{root}/api/ps", timeout=min(timeout, 1.5))
            result["running_models"] = [
                str(m.get("name") or m.get("model") or "")
                for m in (ps_data.get("models") or [])
                if isinstance(m, dict) and (m.get("name") or m.get("model"))
            ]
        except Exception:
            pass

    with _TAGS_CACHE_LOCK:
        _TAGS_CACHE["ts"] = now
        _TAGS_CACHE["root"] = root
        _TAGS_CACHE["payload"] = dict(result)
    return result


def get_ollama_model_info(
    model: str,
    base_url: str | None = None,
    *,
    timeout: float = 2.5,
) -> dict[str, Any]:
    """Fetch `/api/show` details (context length, capabilities) for a local Ollama model."""
    root = normalize_ollama_root(base_url)
    try:
        data = _http_json(f"{root}/api/show", {"model": model}, timeout=timeout)
    except Exception as exc:
        return {"ok": False, "model": model, "error": str(exc), "context_length": 0, "capabilities": []}

    model_info = data.get("model_info") if isinstance(data.get("model_info"), dict) else {}
    ctx_len = 0
    for key, val in model_info.items():
        if str(key).endswith(".context_length") and isinstance(val, (int, float)):
            ctx_len = int(val)
            break
    caps = [str(c) for c in (data.get("capabilities") or [])]
    return {
        "ok": True,
        "model": model,
        "context_length": ctx_len,
        "capabilities": caps,
        "details": data.get("details") if isinstance(data.get("details"), dict) else {},
    }


def _convert_messages_for_ollama(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize OpenAI-style messages into Ollama `/api/chat` messages."""
    converted: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "user")
        content = msg.get("content")
        item: dict[str, Any] = {"role": role}
        if isinstance(content, list):
            text_parts: list[str] = []
            images: list[str] = []
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text":
                    text_parts.append(str(part.get("text") or ""))
                elif part.get("type") == "image_url":
                    img = part.get("image_url") or {}
                    url = str(img.get("url") or "") if isinstance(img, dict) else str(img)
                    if url.startswith("data:image/") and "," in url:
                        images.append(url.split(",", 1)[1])
            item["content"] = "\n".join(text_parts)
            if images:
                item["images"] = images
        else:
            item["content"] = "" if content is None else str(content)

        if msg.get("tool_calls"):
            item["tool_calls"] = msg["tool_calls"]
        if role == "tool" and msg.get("name"):
            item["tool_name"] = str(msg["name"])
        converted.append(item)
    return converted


def _normalize_tool_calls(raw_calls: list[Any] | None) -> list[dict[str, Any]]:
    """Normalize Ollama tool_calls into OpenAI-compatible `{id, type, function}` objects."""
    normalized: list[dict[str, Any]] = []
    for idx, call in enumerate(raw_calls or []):
        if not isinstance(call, dict):
            continue
        fn = call.get("function") if isinstance(call.get("function"), dict) else {}
        name = str(fn.get("name") or call.get("name") or "").strip()
        if not name:
            continue
        args = fn.get("arguments") if "arguments" in fn else call.get("arguments", {})
        if isinstance(args, dict):
            args_str = json.dumps(args)
        elif isinstance(args, str):
            args_str = args
        else:
            args_str = "{}"
        normalized.append(
            {
                "id": str(call.get("id") or f"ollama_call_{idx}"),
                "type": "function",
                "function": {"name": name, "arguments": args_str},
            }
        )
    return normalized


def ollama_chat_stream(
    *,
    base_url: str | None = None,
    model: str = DEFAULT_OLLAMA_MODEL,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.35,
    max_tokens: int = 1024,
    num_ctx: int = DEFAULT_NUM_CTX,
    num_gpu: int | None = None,
    timeout: float = 60.0,
    stop_event: threading.Event | None = None,
    on_delta: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Stream a chat completion from native Ollama `/api/chat` with context & CPU-safe fallback."""
    global _CPU_SAFE_MODE
    root = normalize_ollama_root(base_url)
    url = f"{root}/api/chat"
    req_ctx = int(num_ctx or DEFAULT_NUM_CTX)
    attempts: list[tuple[int, int | None]] = []
    if num_gpu is not None:
        attempts.append((req_ctx, int(num_gpu)))
    elif _CPU_SAFE_MODE:
        attempts.append((req_ctx, 0))
        if req_ctx > 4096:
            attempts.append((4096, 0))
    else:
        attempts.append((req_ctx, None))
        attempts.append((min(req_ctx, 4096), 0))
        attempts.append((2048, 0))

    last_err = ""
    ollama_msgs = _convert_messages_for_ollama(messages)

    for ctx_val, gpu_val in attempts:
        options: dict[str, Any] = {
            "num_ctx": int(ctx_val),
            "temperature": float(temperature),
            "num_predict": int(max_tokens),
        }
        if gpu_val is not None:
            options["num_gpu"] = int(gpu_val)

        body: dict[str, Any] = {
            "model": model,
            "messages": ollama_msgs,
            "stream": True,
            "keep_alive": "15m",
            "options": options,
        }
        if tools:
            body["tools"] = tools

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        content_parts: list[str] = []
        collected_calls: list[dict[str, Any]] = []
        done_reason = ""
        prompt_eval_count = 0
        eval_count = 0

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                for raw_line in resp:
                    if stop_event is not None and stop_event.is_set():
                        break
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise RuntimeError(str(chunk["error"]))
                    msg = chunk.get("message") if isinstance(chunk.get("message"), dict) else {}
                    delta = str(msg.get("content") or "")
                    if delta:
                        content_parts.append(delta)
                        if on_delta is not None:
                            try:
                                on_delta(delta)
                            except Exception:
                                pass
                    if msg.get("tool_calls"):
                        collected_calls.extend(_normalize_tool_calls(msg.get("tool_calls")))
                    if chunk.get("done"):
                        done_reason = str(chunk.get("done_reason") or "stop")
                        prompt_eval_count = int(chunk.get("prompt_eval_count") or 0)
                        eval_count = int(chunk.get("eval_count") or 0)
                        break

            if gpu_val == 0:
                _CPU_SAFE_MODE = True
            return {
                "ok": True,
                "model": model,
                "content": "".join(content_parts),
                "tool_calls": collected_calls,
                "done_reason": done_reason,
                "num_ctx": int(ctx_val),
                "prompt_eval_count": prompt_eval_count,
                "eval_count": eval_count,
            }
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            last_err = f"HTTP {exc.code}: {err_body or exc.reason}"
            low_err = last_err.lower()
            if exc.code >= 500 or any(k in low_err for k in ("0xe06d7363", "terminated", "llama-server", "memory", "vram", "runner", "cuda", "vulkan")):
                continue
            break
        except Exception as exc:
            last_err = str(exc)
            low_err = last_err.lower()
            if any(k in low_err for k in ("0xe06d7363", "terminated", "memory", "cuda", "vram", "runner")):
                continue
            break

    return {
        "ok": False,
        "model": model,
        "content": "",
        "tool_calls": [],
        "error": last_err or "Ollama request failed",
    }
