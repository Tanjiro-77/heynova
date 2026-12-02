"""Chrome / Microsoft Edge DevTools Protocol (CDP) bridge for reliable web DOM & multi-tab automation."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import aiohttp
import httpx

from heynova.config import get_data_dir
from heynova.live_visuals import emit_visual_event, is_visual_actions_enabled
from heynova.uia_tools import is_blocked_ui_action


_WEB_COPILOT_JS = r"""
(() => {
    if (window.__heynovaVis) return window.__heynovaVis;
    const ensure = () => {
        let root = document.getElementById('__heynova_copilot_layer__');
        if (root) return root;
        root = document.createElement('div');
        root.id = '__heynova_copilot_layer__';
        root.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647;font-family:Segoe UI,system-ui,sans-serif;';
        root.innerHTML = `
            <div id="__heynova_web_hud__" style="position:fixed;top:14px;right:16px;max-width:360px;background:rgba(10,15,28,0.92);color:#F8FAFC;border:1.5px solid #38BDF8;border-radius:14px;padding:10px 14px;box-shadow:0 10px 30px rgba(0,0,0,0.45);backdrop-filter:blur(8px);transition:opacity .3s ease,border-color .2s ease;">
                <div style="display:flex;align-items:center;gap:7px;font-size:12px;font-weight:700;">
                    <span id="__heynova_web_dot__" style="width:8px;height:8px;border-radius:50%;background:#22D3EE;display:inline-block;"></span>
                    <span id="__heynova_web_tag__" style="color:#38BDF8;">DOING:</span>
                    <span id="__heynova_web_doing__" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Ready</span>
                </div>
                <div id="__heynova_web_not__" style="margin-top:4px;font-size:11px;color:#94A3B8;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">NOT DOING: Waiting safely</div>
            </div>
            <div id="__heynova_web_ring__" style="position:fixed;left:0;top:0;width:0;height:0;opacity:0;border:2.5px solid #38BDF8;border-radius:10px;background:rgba(56,189,248,0.10);box-shadow:0 0 18px rgba(56,189,248,0.45);transition:opacity .2s ease,border-color .2s ease;"></div>
            <div id="__heynova_web_ripple__" style="position:fixed;left:0;top:0;width:20px;height:20px;margin:-10px 0 0 -10px;border-radius:50%;border:2.5px solid #22D3EE;opacity:0;transform:scale(0.5);pointer-events:none;"></div>
            <div id="__heynova_web_cursor__" style="position:fixed;left:50%;top:80px;opacity:0;transform:translate(-2px,-2px);transition:opacity .2s ease;filter:drop-shadow(0 4px 10px rgba(34,211,238,0.55));">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
                    <path d="M4 2L20 11.5L12.2 13.8L8.4 21L4 2Z" fill="#22D3EE" stroke="#FFFFFF" stroke-width="1.8" stroke-linejoin="round"/>
                </svg>
                <div id="__heynova_web_clabel__" style="position:absolute;left:22px;top:18px;white-space:nowrap;background:rgba(10,15,28,0.92);color:#F8FAFC;border:1px solid #38BDF8;border-radius:8px;padding:3px 8px;font-size:11px;font-weight:600;"></div>
            </div>
        `;
        (document.body || document.documentElement).appendChild(root);
        return root;
    };
    const setHud = (doing, notDoing, mode = 'acting') => {
        ensure();
        const hud = document.getElementById('__heynova_web_hud__');
        const dot = document.getElementById('__heynova_web_dot__');
        const tag = document.getElementById('__heynova_web_tag__');
        const dEl = document.getElementById('__heynova_web_doing__');
        const nEl = document.getElementById('__heynova_web_not__');
        const colors = {acting: ['#22D3EE', '#38BDF8', 'DOING:'], typing: ['#818CF8', '#818CF8', 'TYPING:'], blocked: ['#F59E0B', '#F59E0B', 'BLOCKED:'], idle: ['#22C55E', '#94A3B8', 'IDLE:']};
        const [dc, bc, tg] = colors[mode] || colors.acting;
        clearTimeout(window.__heynovaHideT);
        hud.style.opacity = '1';
        hud.style.borderColor = bc;
        dot.style.background = dc;
        tag.style.color = bc;
        tag.textContent = tg;
        dEl.textContent = String(doing || '').slice(0, 80);
        nEl.textContent = 'NOT DOING: ' + String(notDoing || 'Not touching other items').slice(0, 80);
    };
    const moveCursor = (tx, ty, label = '', durMs = 420) => new Promise((resolve) => {
        ensure();
        const cur = document.getElementById('__heynova_web_cursor__');
        const clbl = document.getElementById('__heynova_web_clabel__');
        const st = window.__heynovaCur || {x: window.innerWidth * 0.5, y: 90};
        const sx = st.x, sy = st.y;
        cur.style.opacity = '1';
        clbl.textContent = String(label || '').slice(0, 36);
        clbl.style.display = label ? 'block' : 'none';
        const t0 = performance.now();
        const step = (now) => {
            const p = Math.min(1, (now - t0) / Math.max(80, durMs));
            const e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
            const cx = sx + (tx - sx) * e;
            const cy = sy + (ty - sy) * e;
            cur.style.left = cx + 'px';
            cur.style.top = cy + 'px';
            window.__heynovaCur = {x: cx, y: cy};
            if (p < 1) requestAnimationFrame(step);
            else resolve({x: tx, y: ty});
        };
        requestAnimationFrame(step);
    });
    const highlightEl = (el, blocked = false) => {
        ensure();
        const ring = document.getElementById('__heynova_web_ring__');
        if (!el) { ring.style.opacity = '0'; return; }
        const r = el.getBoundingClientRect();
        ring.style.left = (r.left - 5) + 'px';
        ring.style.top = (r.top - 5) + 'px';
        ring.style.width = (r.width + 10) + 'px';
        ring.style.height = (r.height + 10) + 'px';
        ring.style.borderColor = blocked ? '#F59E0B' : '#38BDF8';
        ring.style.background = blocked ? 'rgba(245,158,11,0.14)' : 'rgba(56,189,248,0.10)';
        ring.style.opacity = '1';
    };
    const ripple = (cx, cy, blocked = false) => {
        ensure();
        const rp = document.getElementById('__heynova_web_ripple__');
        rp.style.left = cx + 'px';
        rp.style.top = cy + 'px';
        rp.style.borderColor = blocked ? '#F59E0B' : '#22D3EE';
        rp.style.transition = 'none';
        rp.style.opacity = '0.95';
        rp.style.transform = 'scale(0.5)';
        requestAnimationFrame(() => {
            rp.style.transition = 'transform .42s ease-out, opacity .42s ease-out';
            rp.style.transform = 'scale(2.8)';
            rp.style.opacity = '0';
        });
    };
    const clearSoon = (doneMsg = 'Done — Control is yours', notMsg = 'Not moving cursor or typing') => {
        setHud(doneMsg, notMsg, 'idle');
        const cur = document.getElementById('__heynova_web_cursor__');
        const ring = document.getElementById('__heynova_web_ring__');
        window.__heynovaHideT = setTimeout(() => {
            const hud = document.getElementById('__heynova_web_hud__');
            if (hud) hud.style.opacity = '0';
            if (cur) cur.style.opacity = '0';
            if (ring) ring.style.opacity = '0';
        }, 2600);
    };
    window.__heynovaVis = {ensure, setHud, moveCursor, highlightEl, ripple, clearSoon};
    return window.__heynovaVis;
})()
"""



def _find_browser_exe(prefer: str = "edge") -> str | None:
    cands_edge = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    cands_chrome = [
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
    ]
    ordered = (cands_chrome + cands_edge) if "chrome" in prefer.lower() else (cands_edge + cands_chrome)
    for c in ordered:
        if c and Path(c).is_file():
            return str(c)
    return None


def is_cdp_available(port: int = 9222) -> bool:
    try:
        with httpx.Client(timeout=0.6) as client:
            r = client.get(f"http://127.0.0.1:{int(port)}/json/version")
            return r.status_code == 200
    except Exception:
        return False


def launch_browser_with_cdp(browser: str = "edge", port: int = 9222, url: str = "") -> dict[str, object]:
    """Launch Edge or Chrome with remote debugging enabled on a dedicated copilot profile."""
    if is_cdp_available(port):
        if url:
            return open_tab(url, port=port)
        return {"ok": True, "port": port, "message": f"Browser CDP already active on port {port}."}

    exe = _find_browser_exe(browser)
    if not exe:
        return {"ok": False, "error": "Microsoft Edge or Google Chrome executable not found."}

    profile_dir = get_data_dir() / "browser_copilot_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        exe,
        f"--remote-debugging-port={int(port)}",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
    ]
    if url:
        cmd.append(url)
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {
            "ok": True,
            "port": port,
            "executable": exe,
            "message": f"Launched {Path(exe).stem} with live DOM Copilot enabled on port {port}.",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def list_tabs(port: int = 9222) -> dict[str, object]:
    try:
        with httpx.Client(timeout=1.2) as client:
            r = client.get(f"http://127.0.0.1:{int(port)}/json/list")
            if r.status_code != 200:
                return {"ok": False, "error": f"CDP returned HTTP {r.status_code}"}
            raw = r.json()
        tabs = [
            {
                "id": str(t.get("id", "")),
                "title": str(t.get("title", "")),
                "url": str(t.get("url", "")),
                "ws_url": str(t.get("webSocketDebuggerUrl", "")),
            }
            for t in raw
            if isinstance(t, dict) and t.get("type") == "page" and t.get("webSocketDebuggerUrl")
        ]
        return {"ok": True, "tabs": tabs}
    except Exception as exc:
        return {
            "ok": False,
            "tabs": [],
            "error": f"No CDP browser on port {port} ({exc}). Call browser_launch_copilot first.",
        }


def _pick_tab(tab_query: str = "", port: int = 9222) -> dict[str, str] | None:
    res = list_tabs(port=port)
    tabs = list(res.get("tabs") or [])
    if not tabs:
        return None
    q = tab_query.strip().lower()
    if q:
        for t in tabs:
            if q in t["title"].lower() or q in t["url"].lower():
                return t
    return tabs[0]


async def _cdp_eval_async(ws_url: str, expression: str) -> object:
    async with aiohttp.ClientSession() as session:
        async with session.ws_connect(ws_url, timeout=14.0) as ws:
            req = {
                "id": 1,
                "method": "Runtime.evaluate",
                "params": {
                    "expression": expression,
                    "returnByValue": True,
                    "awaitPromise": True,
                },
            }
            await ws.send_json(req)
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    data = json.loads(msg.data)
                    if data.get("id") == 1:
                        res = (data.get("result") or {}).get("result") or {}
                        return res.get("value")
                elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                    break
    return None


def _cdp_eval(ws_url: str, expression: str) -> object:
    return asyncio.run(_cdp_eval_async(ws_url, expression))


def open_tab(url: str, port: int = 9222) -> dict[str, object]:
    clean_url = url.strip()
    if "://" not in clean_url:
        clean_url = f"https://{clean_url}"
    emit_visual_event(
        "acting",
        status="acting",
        doing=f"Opening webpage {clean_url[:48]}",
        not_doing="Not clicking or submitting anything yet",
    )
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.put(f"http://127.0.0.1:{int(port)}/json/new?{clean_url}")
            if r.status_code in (200, 201):
                data = r.json()
                return {"ok": True, "title": data.get("title", ""), "url": data.get("url", clean_url)}
    except Exception:
        pass
    tab = _pick_tab("", port=port)
    if not tab:
        return launch_browser_with_cdp(port=port, url=clean_url)
    try:
        _cdp_eval(tab["ws_url"], f"window.location.href = {json.dumps(clean_url)}; true;")
        return {"ok": True, "url": clean_url}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def read_tab_dom(tab_query: str = "", port: int = 9222, max_chars: int = 6000) -> dict[str, object]:
    tab = _pick_tab(tab_query, port=port)
    if not tab:
        return {"ok": False, "error": f"No active CDP browser tabs found on port {port}."}
    show_vis = is_visual_actions_enabled()
    vis_prefix = (_WEB_COPILOT_JS + "; window.__heynovaVis.setHud('Reading page controls...', 'Read-only scan — NOT clicking or typing', 'acting');") if show_vis else ""
    if show_vis:
        emit_visual_event(
            "acting",
            status="acting",
            doing=f"Reading webpage: {tab.get('title', '')[:36] or 'Active Tab'}",
            not_doing="Read-only scan — NOT clicking or editing",
        )
    js = f"""
    (() => {{
        {vis_prefix}
        const vis = (el) => {{
            if (el.closest && el.closest('#__heynova_copilot_layer__')) return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
        }};
        const interactives = Array.from(document.querySelectorAll('a,button,input,textarea,select,[role="button"]'))
            .filter(vis)
            .slice(0, 45)
            .map((el) => ({{
                tag: el.tagName.toLowerCase(),
                type: el.type || '',
                text: (el.innerText || el.value || el.placeholder || el.getAttribute('aria-label') || '').trim().slice(0, 80),
                href: el.href ? el.href.slice(0, 120) : '',
                id: el.id || '',
                name: el.name || ''
            }}))
            .filter(x => x.text || x.id || x.name);
        return {{
            title: document.title || '',
            url: location.href,
            text: (document.body ? document.body.innerText : '').slice(0, {int(max_chars)}),
            elements: interactives
        }};
    }})()
    """
    try:
        val = _cdp_eval(tab["ws_url"], js)
        if isinstance(val, dict):
            return {"ok": True, **val}
        return {"ok": False, "error": "Empty DOM evaluation result."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def click_tab_element(query: str, tab_query: str = "", port: int = 9222, visual: bool | None = None) -> dict[str, object]:
    show_vis = is_visual_actions_enabled() if visual is None else bool(visual)
    blocked = is_blocked_ui_action(query)
    if blocked:
        emit_visual_event(
            "blocked",
            status="blocked",
            doing=f"Stopped before '{query[:32]}'",
            not_doing=f"NOT clicking '{blocked}' button (Safety Guard)",
        )
        tab = _pick_tab(tab_query, port=port)
        if tab and show_vis:
            try:
                msg_js = _WEB_COPILOT_JS + f"; window.__heynovaVis.setHud('Blocked: ' + {json.dumps(query)}, 'NOT clicking protected button (' + {json.dumps(blocked)} + ')', 'blocked');"
                _cdp_eval(tab["ws_url"], msg_js)
            except Exception:
                pass
        return {"ok": False, "blocked": True, "reason": blocked}

    tab = _pick_tab(tab_query, port=port)
    if not tab:
        return {"ok": False, "error": f"No active CDP browser tabs found on port {port}."}

    q_json = json.dumps(query.strip())
    if show_vis:
        emit_visual_event(
            "acting",
            status="acting",
            doing=f"Moving browser cursor to '{query[:32]}'",
            not_doing="Not touching checkout/delete controls",
        )

    locate_and_glide_js = _WEB_COPILOT_JS + f""";
    (async () => {{
        const vis = window.__heynovaVis;
        const q = {q_json};
        const ql = q.toLowerCase();
        let target = null;
        try {{
            if (/^[#.\\[]/.test(q) || q.includes('>')) target = document.querySelector(q);
        }} catch(e) {{}}
        if (!target) {{
            const cands = Array.from(document.querySelectorAll('a,button,[role="button"],input[type="submit"],input[type="button"]'))
                .filter(el => !(el.closest && el.closest('#__heynova_copilot_layer__')));
            target = cands.find(el => ((el.innerText || el.value || el.getAttribute('aria-label') || '').toLowerCase().includes(ql)));
        }}
        if (!target) return {{ok: false, error: 'Element not found: ' + q}};
        window.__heynovaLastTarget = target;
        const label = (target.innerText || target.value || target.getAttribute('aria-label') || q).trim().slice(0, 80);
        target.scrollIntoView({{behavior: {json.dumps('smooth' if show_vis else 'auto')}, block: 'center'}});
        if ({json.dumps(show_vis)}) {{
            vis.setHud('Moving to "' + label.slice(0, 32) + '"', 'Hovering only — verifying safety before click', 'acting');
            await new Promise(r => setTimeout(r, 240));
            const r = target.getBoundingClientRect();
            const cx = r.left + r.width / 2;
            const cy = r.top + r.height / 2;
            vis.highlightEl(target, false);
            await vis.moveCursor(cx, cy, 'Click: ' + label.slice(0, 26), 400);
            return {{ok: true, label, cx, cy}};
        }}
        return {{ok: true, label, cx: 0, cy: 0}};
    }})()
    """
    try:
        loc_val = _cdp_eval(tab["ws_url"], locate_and_glide_js)
        if not isinstance(loc_val, dict) or not loc_val.get("ok"):
            return loc_val if isinstance(loc_val, dict) else {"ok": False, "error": "Element lookup failed."}
        label = str(loc_val.get("label") or query)
        blk2 = is_blocked_ui_action(query, label)
        if blk2:
            emit_visual_event(
                "blocked",
                status="blocked",
                doing=f"Stopped at '{label[:32]}'",
                not_doing=f"NOT clicking '{blk2}' action (Safety Guard)",
            )
            if show_vis:
                try:
                    blk_js = _WEB_COPILOT_JS + f"; if (window.__heynovaLastTarget) window.__heynovaVis.highlightEl(window.__heynovaLastTarget, true); window.__heynovaVis.ripple({float(loc_val.get('cx', 0))}, {float(loc_val.get('cy', 0))}, true); window.__heynovaVis.setHud('BLOCKED: ' + {json.dumps(label)}, 'NOT clicking protected button — manual click needed', 'blocked');"
                    _cdp_eval(tab["ws_url"], blk_js)
                except Exception:
                    pass
            return {"ok": False, "blocked": True, "reason": blk2}

        click_js = _WEB_COPILOT_JS + f""";
        (() => {{
            const t = window.__heynovaLastTarget;
            if (!t) return {{ok: false, error: 'Target disappeared'}};
            if ({json.dumps(show_vis)}) {{
                const vis = window.__heynovaVis;
                vis.ripple({float(loc_val.get('cx', 0))}, {float(loc_val.get('cy', 0))}, false);
                vis.setHud('Clicked "' + {json.dumps(label[:36])} + '"', 'Other links & buttons untouched', 'acting');
            }}
            t.click();
            return {{ok: true, clicked: {json.dumps(label)}}};
        }})()
        """
        val = _cdp_eval(tab["ws_url"], click_js)
        return val if isinstance(val, dict) else {"ok": False, "error": "Click failed."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fill_tab_input(field_query: str, value: str, tab_query: str = "", port: int = 9222, visual: bool | None = None) -> dict[str, object]:
    show_vis = is_visual_actions_enabled() if visual is None else bool(visual)
    blocked = is_blocked_ui_action(field_query)
    if blocked:
        emit_visual_event(
            "blocked",
            status="blocked",
            doing=f"Refused to fill '{field_query[:30]}'",
            not_doing=f"NOT typing into protected '{blocked}' field",
        )
        return {"ok": False, "blocked": True, "reason": blocked}
    tab = _pick_tab(tab_query, port=port)
    if not tab:
        return {"ok": False, "error": f"No active CDP browser tabs found on port {port}."}
    if show_vis:
        emit_visual_event(
            "typing_start",
            status="typing",
            doing=f"Moving to '{field_query[:26]}' & typing in browser",
            not_doing="Typing only — NOT submitting form automatically",
        )
    fq_json = json.dumps(field_query.strip())
    val_json = json.dumps(value)
    js = _WEB_COPILOT_JS + f""";
    (async () => {{
        const vis = window.__heynovaVis;
        const fq = {fq_json};
        const fql = fq.toLowerCase();
        const val = {val_json};
        const showVis = {json.dumps(show_vis)};
        let el = null;
        try {{
            if (/^[#.\\[]/.test(fq)) el = document.querySelector(fq);
        }} catch(e) {{}}
        if (!el) {{
            const inputs = Array.from(document.querySelectorAll('input,textarea,[contenteditable="true"]'))
                .filter(i => !(i.closest && i.closest('#__heynova_copilot_layer__')));
            el = inputs.find(i => (
                (i.placeholder || '').toLowerCase().includes(fql) ||
                (i.name || '').toLowerCase().includes(fql) ||
                (i.id || '').toLowerCase().includes(fql) ||
                (i.getAttribute('aria-label') || '').toLowerCase().includes(fql)
            ));
        }}
        if (!el) return {{ok: false, error: 'Input not found: ' + fq}};
        const fname = el.placeholder || el.name || el.id || fq;
        el.scrollIntoView({{behavior: showVis ? 'smooth' : 'auto', block: 'center'}});
        if (showVis) {{
            vis.setHud('Moving cursor to "' + fname.slice(0, 28) + '"', 'Not submitting form until asked', 'acting');
            await new Promise(r => setTimeout(r, 220));
            const r = el.getBoundingClientRect();
            const cx = r.left + Math.min(r.width * 0.35, 60);
            const cy = r.top + r.height / 2;
            vis.highlightEl(el, false);
            await vis.moveCursor(cx, cy, 'Type in ' + fname.slice(0, 22), 380);
            vis.ripple(cx, cy, false);
        }}
        el.focus();
        const setNative = (txt) => {{
            if (el.isContentEditable) {{
                el.innerText = txt;
            }} else {{
                const proto = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value');
                if (proto && proto.set) proto.set.call(el, txt);
                else el.value = txt;
            }}
        }};
        if (showVis && val.length > 0) {{
            const stepSize = val.length <= 45 ? 1 : Math.max(2, Math.ceil(val.length / 45));
            const totalSteps = Math.ceil(val.length / stepSize);
            const delayMs = Math.max(18, Math.min(55, Math.floor(1900 / Math.max(1, totalSteps))));
            for (let end = stepSize; end <= val.length + stepSize - 1; end += stepSize) {{
                const cur = val.slice(0, Math.min(val.length, end));
                el.dispatchEvent(new KeyboardEvent('keydown', {{bubbles: true, key: cur.slice(-1)}}));
                setNative(cur);
                el.dispatchEvent(new Event('input', {{bubbles: true}}));
                el.dispatchEvent(new KeyboardEvent('keyup', {{bubbles: true, key: cur.slice(-1)}}));
                vis.setHud('Typing: "' + cur.slice(-26) + '|"', 'NOT submitting or clicking outside field', 'typing');
                if (end < val.length) await new Promise(r => setTimeout(r, delayMs));
            }}
            setNative(val);
            el.dispatchEvent(new Event('input', {{bubbles: true}}));
            el.dispatchEvent(new Event('change', {{bubbles: true}}));
            vis.setHud('Typed into "' + fname.slice(0, 28) + '"', 'NOT submitting form — waiting for next step', 'acting');
        }} else {{
            setNative(val);
            el.dispatchEvent(new Event('input', {{bubbles: true}}));
            el.dispatchEvent(new Event('change', {{bubbles: true}}));
        }}
        return {{ok: true, field: fname}};
    }})()
    """
    try:
        val = _cdp_eval(tab["ws_url"], js)
        return val if isinstance(val, dict) else {"ok": False, "error": "Fill failed."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def scroll_tab(direction: str = "down", amount: int = 480, tab_query: str = "", port: int = 9222) -> dict[str, object]:
    tab = _pick_tab(tab_query, port=port)
    if not tab:
        return {"ok": False, "error": f"No active CDP browser tabs found on port {port}."}
    dy = -abs(int(amount)) if "up" in direction.lower() else abs(int(amount))
    show_vis = is_visual_actions_enabled()
    vis_line = (_WEB_COPILOT_JS + f"; window.__heynovaVis.setHud('Scrolling {direction.lower()}...', 'Read & scroll only — NOT clicking links', 'acting');") if show_vis else ""
    if show_vis:
        emit_visual_event(
            "acting",
            status="acting",
            doing=f"Scrolling webpage {direction.lower()}",
            not_doing="Not clicking links while scrolling",
        )
    js = f"(() => {{ {vis_line} window.scrollBy({{top: {dy}, behavior: 'smooth'}}); return {{ok: true, scrolled: {dy}}}; }})()"
    try:
        val = _cdp_eval(tab["ws_url"], js)
        return val if isinstance(val, dict) else {"ok": True, "scrolled": dy}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def clear_tab_visuals(note: str = "Done — Control returned to you", tab_query: str = "", port: int = 9222) -> None:
    tab = _pick_tab(tab_query, port=port)
    if not tab:
        return
    try:
        js = f"if (window.__heynovaVis) window.__heynovaVis.clearSoon({json.dumps(note)}, 'Not moving cursor or clicking anymore');"
        _cdp_eval(tab["ws_url"], js)
    except Exception:
        pass
