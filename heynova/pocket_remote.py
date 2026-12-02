"""HeyNova Pocket Remote: PIN/QR-paired mobile Wi-Fi companion for remote commands, clicker & beaming."""

from __future__ import annotations

import asyncio
import base64
import html
import json
import secrets
import socket
import threading
from pathlib import Path
from typing import Callable

from aiohttp import web

from heynova import pro_tools
from heynova.screen import capture_screen_png_b64


def _local_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


_MOBILE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1" />
<title>HeyNova Pocket Remote</title>
<style>
  :root { color-scheme: dark; }
  body { margin:0; font-family: system-ui, -apple-system, sans-serif; background:#07090f; color:#f8fafc; padding:16px; }
  .wrap { max-width:480px; margin:0 auto; display:flex; flex-direction:column; gap:14px; }
  .card { background:#111623; border:1px solid #243047; border-radius:18px; padding:14px; }
  h1 { margin:0; font-size:20px; display:flex; align-items:center; justify-content:space-between; }
  .badge { font-size:11px; color:#38bdf8; background:#0d253d; padding:4px 10px; border-radius:99px; }
  input, textarea { width:100%; box-sizing:border-box; background:#090d16; color:#fff; border:1px solid #334155; border-radius:12px; padding:11px; font-size:15px; }
  button { background:#1e293b; color:#f8fafc; border:1px solid #334155; border-radius:12px; padding:11px 14px; font-size:14px; font-weight:600; cursor:pointer; }
  button.primary { background:#38bdf8; color:#041019; border:none; }
  .grid { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }
  .row { display:flex; gap:8px; margin-top:8px; }
  .log { font-size:13px; color:#cbd5e1; white-space:pre-wrap; min-height:42px; }
  img#peekImg { width:100%; border-radius:12px; margin-top:8px; display:none; border:1px solid #263147; }
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>HeyNova Pocket <span class="badge">Wi-Fi Paired</span></h1>
    <div class="row" style="margin-top:10px;">
      <input id="pin" placeholder="Enter 6-digit PIN" value="__PIN_VALUE__" />
    </div>
  </div>
  <div class="card">
    <input id="cmd" placeholder="Command your PC (e.g. 'daily briefing')..." />
    <div class="row">
      <button class="primary" style="flex:1" onclick="sendCmd()">Send Command</button>
      <button onclick="beamClip()">Beam to Clipboard</button>
    </div>
    <div id="status" class="log" style="margin-top:8px;">Ready.</div>
  </div>
  <div class="card">
    <div style="font-size:12px;color:#94a3b8;margin-bottom:8px;font-weight:700;">MEDIA &amp; PRESENTATION CLICKER</div>
    <div class="grid">
      <button onclick="act('prev')">⏮ Prev</button>
      <button onclick="act('play_pause')">⏯ Play/Pause</button>
      <button onclick="act('next')">⏭ Next</button>
      <button onclick="act('slide_prev')">⬅ Slide Back</button>
      <button onclick="act('vol_down')">🔉 Vol -</button>
      <button onclick="act('slide_next')">➡ Next Slide</button>
      <button onclick="act('vol_up')">🔊 Vol +</button>
      <button onclick="act('mute')">🔇 Mute</button>
      <button onclick="peekScreen()">👁 Screen Peek</button>
    </div>
    <img id="peekImg" alt="PC Screen Peek" />
  </div>
</div>
<script>
async function post(path, body) {
  const pin = document.getElementById('pin').value.trim();
  const r = await fetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Nova-Pin': pin},
    body: JSON.stringify(body || {})
  });
  return await r.json();
}
async function sendCmd() {
  const txt = document.getElementById('cmd').value.trim();
  if (!txt) return;
  document.getElementById('status').innerText = 'Running on PC...';
  const res = await post('/api/command', {text: txt});
  document.getElementById('status').innerText = res.ok ? 'Sent: ' + txt : (res.error || 'Error');
  if (res.ok) document.getElementById('cmd').value = '';
}
async function beamClip() {
  const txt = document.getElementById('cmd').value.trim();
  if (!txt) return;
  const res = await post('/api/clipboard', {text: txt});
  document.getElementById('status').innerText = res.ok ? 'Beamed to PC clipboard!' : (res.error || 'Error');
}
async function act(name) {
  const res = await post('/api/action', {action: name});
  document.getElementById('status').innerText = res.ok ? 'Triggered: ' + name : (res.error || 'Error');
}
async function peekScreen() {
  const res = await post('/api/peek', {});
  if (res.ok && res.png_b64) {
    const img = document.getElementById('peekImg');
    img.src = 'data:image/png;base64,' + res.png_b64;
    img.style.display = 'block';
  }
}
</script>
</body>
</html>
"""


class PocketRemoteServer:
    """PIN/QR-authenticated mobile companion server running in a background asyncio thread."""

    def __init__(
        self,
        *,
        port: int = 8766,
        pin: str = "",
        on_command: Callable[[str], None] | None = None,
        on_action: Callable[[str], None] | None = None,
        on_clipboard: Callable[[str], None] | None = None,
    ) -> None:
        self.port = int(port)
        self.pin = pin.strip() or f"{secrets.randbelow(900000) + 100000}"
        self.on_command = on_command
        self.on_action = on_action
        self.on_clipboard = on_clipboard
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._runner: web.AppRunner | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def url(self) -> str:
        return f"http://{_local_lan_ip()}:{self.port}/?pin={self.pin}"

    def _auth_ok(self, request: web.Request) -> bool:
        hdr = request.headers.get("X-Nova-Pin", "").strip()
        qry = request.query.get("pin", "").strip()
        return secrets.compare_digest(hdr or qry, self.pin)

    def start(self) -> dict[str, object]:
        if self._running:
            return {"ok": True, "url": self.url, "pin": self.pin, "port": self.port}
        ready_ev = threading.Event()
        err_box: dict[str, str] = {}

        def _worker() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop

            app = web.Application()

            async def _index(req: web.Request) -> web.Response:
                pin_q = html.escape(req.query.get("pin", ""))
                return web.Response(
                    text=_MOBILE_HTML.replace("__PIN_VALUE__", pin_q),
                    content_type="text/html",
                )

            async def _cmd(req: web.Request) -> web.Response:
                if not self._auth_ok(req):
                    return web.json_response({"ok": False, "error": "Invalid PIN"}, status=401)
                data = await req.json()
                txt = str(data.get("text") or "").strip()
                if txt and self.on_command is not None:
                    self.on_command(txt)
                return web.json_response({"ok": bool(txt)})

            async def _act(req: web.Request) -> web.Response:
                if not self._auth_ok(req):
                    return web.json_response({"ok": False, "error": "Invalid PIN"}, status=401)
                data = await req.json()
                action = str(data.get("action") or "").strip()
                if action and self.on_action is not None:
                    self.on_action(action)
                return web.json_response({"ok": bool(action)})

            async def _clip(req: web.Request) -> web.Response:
                if not self._auth_ok(req):
                    return web.json_response({"ok": False, "error": "Invalid PIN"}, status=401)
                data = await req.json()
                txt = str(data.get("text") or "")
                if txt and self.on_clipboard is not None:
                    self.on_clipboard(txt)
                return web.json_response({"ok": bool(txt)})

            async def _peek(req: web.Request) -> web.Response:
                if not self._auth_ok(req):
                    return web.json_response({"ok": False, "error": "Invalid PIN"}, status=401)
                try:
                    b64, _w, _h = capture_screen_png_b64(max_width=900)
                    return web.json_response({"ok": True, "png_b64": b64})
                except Exception as exc:
                    return web.json_response({"ok": False, "error": str(exc)})

            app.router.add_get("/", _index)
            app.router.add_post("/api/command", _cmd)
            app.router.add_post("/api/action", _act)
            app.router.add_post("/api/clipboard", _clip)
            app.router.add_post("/api/peek", _peek)

            async def _boot() -> None:
                runner = web.AppRunner(app)
                await runner.setup()
                site = web.TCPSite(runner, "0.0.0.0", self.port)
                await site.start()
                self._runner = runner
                self._running = True
                ready_ev.set()

            try:
                loop.run_until_complete(_boot())
                loop.run_forever()
            except Exception as exc:
                err_box["err"] = str(exc)
                ready_ev.set()
            finally:
                self._running = False
                if self._runner is not None:
                    loop.run_until_complete(self._runner.cleanup())
                loop.close()

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()
        ready_ev.wait(timeout=3.0)
        if not self._running:
            return {"ok": False, "error": err_box.get("err", "Could not bind Pocket Remote port.")}

        qr_res = pro_tools.create_qr_code(self.url, "heynova_pocket_qr.png")
        return {
            "ok": True,
            "url": self.url,
            "pin": self.pin,
            "port": self.port,
            "qr_path": qr_res.get("saved_to", "") if qr_res.get("ok") else "",
        }

    def stop(self) -> None:
        self._running = False
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
