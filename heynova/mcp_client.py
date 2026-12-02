"""MCP Client Manager (stdio & HTTP JSON-RPC 2.0) + native Windows Outlook COM connectors."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

import httpx

from heynova.config import get_data_dir

_SENSITIVE_KEYWORDS = ("delete", "remove", "send", "pay", "purchase", "charge", "drop", "truncate", "close_issue")


class McpClientManager:
    """Connects HeyNova to external MCP servers (GitHub, Calendar, Gmail, Notion, Slack, etc.)."""

    def __init__(self, servers_cfg: dict[str, dict[str, object]] | None = None) -> None:
        self._servers: dict[str, dict[str, object]] = dict(servers_cfg or {})
        self._lock = threading.Lock()
        self._load_file_config()

    def _config_file(self) -> Path:
        return get_data_dir() / "mcp_servers.json"

    def _load_file_config(self) -> None:
        p = self._config_file()
        if p.is_file():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged = dict(raw)
                    merged.update(self._servers)
                    self._servers = merged
            except Exception:
                pass

    def set_servers(self, servers_cfg: dict[str, dict[str, object]]) -> None:
        with self._lock:
            self._servers = dict(servers_cfg or {})
            try:
                self._config_file().write_text(json.dumps(self._servers, indent=2), encoding="utf-8")
            except OSError:
                pass

    def list_servers(self) -> list[dict[str, object]]:
        with self._lock:
            out: list[dict[str, object]] = []
            for name, cfg in self._servers.items():
                if not isinstance(cfg, dict):
                    continue
                out.append(
                    {
                        "name": name,
                        "enabled": bool(cfg.get("enabled", True)),
                        "transport": "http" if cfg.get("url") else "stdio",
                        "target": str(cfg.get("url") or cfg.get("command") or ""),
                    }
                )
            return out

    def add_server(
        self,
        name: str,
        *,
        command: str = "",
        args: list[str] | None = None,
        url: str = "",
        env: dict[str, str] | None = None,
    ) -> dict[str, object]:
        clean = name.strip()
        if not clean:
            return {"ok": False, "error": "Server name is required."}
        entry: dict[str, object] = {"enabled": True}
        if url.strip():
            entry["url"] = url.strip()
        elif command.strip():
            entry["command"] = command.strip()
            entry["args"] = list(args or [])
            if env:
                entry["env"] = dict(env)
        else:
            return {"ok": False, "error": "Provide either a stdio command or an HTTP URL."}
        with self._lock:
            self._servers[clean] = entry
            try:
                self._config_file().write_text(json.dumps(self._servers, indent=2), encoding="utf-8")
            except OSError:
                pass
        return {"ok": True, "server": clean, **entry}

    def remove_server(self, name: str) -> bool:
        with self._lock:
            removed = self._servers.pop(name.strip(), None) is not None
            try:
                self._config_file().write_text(json.dumps(self._servers, indent=2), encoding="utf-8")
            except OSError:
                pass
            return removed

    def _rpc_stdio(self, cfg: dict[str, object], method: str, params: dict[str, object]) -> dict[str, object]:
        cmd_str = str(cfg.get("command") or "").strip()
        args = [str(a) for a in (cfg.get("args") or [])]
        if not cmd_str:
            return {"error": "Missing command for stdio MCP server."}
        env = dict(os.environ)
        for k, v in (cfg.get("env") or {}).items():
            env[str(k)] = str(v)

        proc = subprocess.Popen(
            [cmd_str, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            assert proc.stdin is not None and proc.stdout is not None
            init_req = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "HeyNova", "version": "2.0.0"},
                },
            }
            notif = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
            call_req = {"jsonrpc": "2.0", "id": 2, "method": method, "params": params}
            payload = "\n".join(json.dumps(m) for m in (init_req, notif, call_req)) + "\n"
            out_txt, _err_txt = proc.communicate(input=payload, timeout=18)
            for line in out_txt.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                    if isinstance(msg, dict) and msg.get("id") == 2:
                        return msg
                except Exception:
                    continue
            return {"error": "No JSON-RPC response from MCP server."}
        except subprocess.TimeoutExpired:
            proc.kill()
            return {"error": "MCP server timed out."}
        except Exception as exc:
            return {"error": str(exc)}

    def _rpc_http(self, cfg: dict[str, object], method: str, params: dict[str, object]) -> dict[str, object]:
        url = str(cfg.get("url") or "").strip()
        headers = {"Content-Type": "application/json"}
        for k, v in (cfg.get("headers") or {}).items():
            headers[str(k)] = str(v)
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.post(
                    url,
                    headers=headers,
                    json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                )
                if r.status_code != 200:
                    return {"error": f"HTTP {r.status_code}: {r.text[:160]}"}
                return r.json()
        except Exception as exc:
            return {"error": str(exc)}

    def _rpc(self, server_name: str, method: str, params: dict[str, object]) -> dict[str, object]:
        with self._lock:
            cfg = self._servers.get(server_name)
        if not isinstance(cfg, dict) or not cfg.get("enabled", True):
            return {"error": f"MCP server '{server_name}' not found or disabled."}
        if cfg.get("url"):
            return self._rpc_http(cfg, method, params)
        return self._rpc_stdio(cfg, method, params)

    def discover_tools(self, server_name: str = "") -> dict[str, object]:
        names = [server_name] if server_name else [s["name"] for s in self.list_servers() if s["enabled"]]
        tools_by_server: dict[str, object] = {}
        for s_name in names:
            resp = self._rpc(str(s_name), "tools/list", {})
            if "result" in resp:
                tools = (resp["result"] or {}).get("tools") or []
                tools_by_server[str(s_name)] = [
                    {"name": t.get("name"), "description": str(t.get("description") or "")[:140]}
                    for t in tools
                    if isinstance(t, dict)
                ]
            else:
                tools_by_server[str(s_name)] = {"error": resp.get("error", "Failed to list tools")}
        return {"ok": True, "servers": tools_by_server}

    def call_tool(
        self,
        server_name: str,
        tool_name: str,
        arguments: dict[str, object] | None = None,
        confirm_cb: Callable[[str, str], bool] | None = None,
    ) -> dict[str, object]:
        low = tool_name.lower()
        if any(k in low for k in _SENSITIVE_KEYWORDS):
            if confirm_cb is not None:
                ok = confirm_cb(
                    "Confirm External MCP Action",
                    f"Allow MCP server '{server_name}' to run '{tool_name}'?",
                )
                if not ok:
                    return {"ok": False, "cancelled": True, "error": "Cancelled by user."}
        resp = self._rpc(server_name, "tools/call", {"name": tool_name, "arguments": arguments or {}})
        if "result" in resp:
            return {"ok": True, "result": resp["result"]}
        return {"ok": False, "error": resp.get("error", "MCP tool call failed.")}


def outlook_list_upcoming_events(days: int = 3) -> dict[str, object]:
    """Read upcoming Outlook desktop calendar appointments via Windows COM (no OAuth login needed)."""
    if sys.platform != "win32":
        return {"ok": False, "error": "Outlook COM integration is Windows-only."}
    days = max(1, min(14, int(days)))
    ps = (
        f"$ol = New-Object -ComObject Outlook.Application; "
        f"$ns = $ol.GetNamespace('MAPI'); "
        f"$cal = $ns.GetDefaultFolder(9); "
        f"$items = $cal.Items; $items.IncludeRecurrences = $true; $items.Sort('[Start]'); "
        f"$start = (Get-Date).ToString('g'); "
        f"$end = (Get-Date).AddDays({days}).ToString('g'); "
        f"$restricted = $items.Restrict(\"[Start] >= '$start' AND [Start] <= '$end'\"); "
        f"$out = @(); "
        f"foreach ($it in $restricted) {{ $out += [pscustomobject]@{{ Subject=$it.Subject; Start=$it.Start.ToString('s'); Location=$it.Location }}; if ($out.Count -ge 15) {{ break }} }}; "
        f"$out | ConvertTo-Json -Compress"
    )
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if r.returncode != 0:
            return {"ok": False, "error": r.stderr.strip() or "Outlook is not configured on this PC."}
        raw = r.stdout.strip()
        if not raw:
            return {"ok": True, "events": []}
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        return {"ok": True, "events": data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def outlook_send_email(
    to_addr: str,
    subject: str,
    body: str,
    confirm_cb: Callable[[str, str], bool] | None = None,
) -> dict[str, object]:
    """Send or open draft email via Windows Outlook COM after explicit user confirmation."""
    if sys.platform != "win32":
        return {"ok": False, "error": "Outlook COM integration is Windows-only."}
    if confirm_cb is None or not confirm_cb("Confirm Email Send", f"Send email via Outlook to '{to_addr}'?\nSubject: {subject}"):
        return {"ok": False, "cancelled": True, "error": "Email send cancelled by user."}

    def _q(s: str) -> str:
        return "'" + s.replace("'", "''") + "'"

    ps = (
        "$ol = New-Object -ComObject Outlook.Application; "
        "$mail = $ol.CreateItem(0); "
        f"$mail.To = {_q(to_addr)}; "
        f"$mail.Subject = {_q(subject)}; "
        f"$mail.Body = {_q(body)}; "
        "$mail.Send();"
    )
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if r.returncode == 0:
            return {"ok": True, "sent_to": to_addr, "subject": subject}
        return {"ok": False, "error": r.stderr.strip() or "Could not send via Outlook."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
