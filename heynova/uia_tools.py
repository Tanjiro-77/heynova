"""Windows UI Automation on-screen clicking, form filling, and visual spotlight ring."""

from __future__ import annotations

import ctypes
import json
import math
import re
import subprocess
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

_DANGEROUS_UI_TOKENS = (
    "buy",
    "pay",
    "purchase",
    "checkout",
    "place order",
    "complete order",
    "submit payment",
    "confirm payment",
    "send",
    "delete",
    "remove",
    "erase",
    "format",
    "uninstall",
    "transfer",
    "wire",
    "shut down",
    "restart",
    "sign out",
    "log out",
)

_INTERACTIVE_TYPES = {
    "Button",
    "CheckBox",
    "RadioButton",
    "MenuItem",
    "TabItem",
    "Hyperlink",
    "ListItem",
    "ComboBox",
    "Edit",
    "SplitButton",
    "TreeItem",
}


@dataclass
class UIElementInfo:
    name: str
    control_type: str
    x: int
    y: int
    w: int
    h: int
    automation_id: str = ""
    score: float = 0.0


def is_blocked_ui_action(query: str, matched_name: str = "") -> str | None:
    """Return the matched dangerous keyword if an action should never be auto-clicked."""
    combined = f" {query} {matched_name} ".lower()
    for kw in _DANGEROUS_UI_TOKENS:
        if re.search(rf"\b{re.escape(kw)}\b", combined):
            return kw
    return None


def _ps_quote(text: str) -> str:
    return text.replace("'", "''")


def _foreground_hwnd_excluding_self() -> int:
    try:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetForegroundWindow.argtypes = []
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        hwnd = int(user32.GetForegroundWindow() or 0)
        if hwnd <= 0:
            return 0
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 256)
        title = buf.value.strip().lower()
        if title in {"heynova", "heynova hub", "heynova preferences"}:
            return 0
        return hwnd
    except Exception:
        return 0


def find_ui_elements(hwnd: int = 0, limit: int = 120) -> tuple[bool, list[UIElementInfo], str]:
    """Inspect interactive UIA elements in the target (or foreground) window."""
    target_hwnd = hwnd or _foreground_hwnd_excluding_self()
    if target_hwnd <= 0:
        try:
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.GetForegroundWindow.argtypes = []
            user32.GetForegroundWindow.restype = wintypes.HWND
            target_hwnd = int(user32.GetForegroundWindow() or 0)
        except Exception:
            target_hwnd = 0
    if target_hwnd <= 0:
        return False, [], "No active foreground window found."

    ps = rf"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$hwnd = [IntPtr]{int(target_hwnd)}
$root = [System.Windows.Automation.AutomationElement]::FromHandle($hwnd)
if ($null -eq $root) {{ Write-Output '[]'; exit 0 }}
$cond = [System.Windows.Automation.Condition]::TrueCondition
$all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
$out = New-Object System.Collections.Generic.List[object]
$max = {int(limit)}
for ($i = 0; $i -lt $all.Count -and $out.Count -lt $max; $i++) {{
    $el = $all.Item($i)
    try {{
        $cur = $el.Current
        if ($cur.IsOffscreen) {{ continue }}
        $r = $cur.BoundingRectangle
        if ($r.IsEmpty -or $r.Width -lt 4 -or $r.Height -lt 4) {{ continue }}
        $ct = $cur.ControlType.ProgrammaticName -replace '^ControlType\.', ''
        $name = [string]$cur.Name
        $aid = [string]$cur.AutomationId
        if ([string]::IsNullOrWhiteSpace($name) -and [string]::IsNullOrWhiteSpace($aid)) {{ continue }}
        $out.Add([PSCustomObject]@{{
            name = $name.Trim()
            type = $ct
            x = [int][Math]::Round($r.X)
            y = [int][Math]::Round($r.Y)
            w = [int][Math]::Round($r.Width)
            h = [int][Math]::Round($r.Height)
            aid = $aid.Trim()
        }})
    }} catch {{}}
}}
$out | ConvertTo-Json -Compress
"""
    try:
        res = subprocess.run(
            ["powershell", "-STA", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        raw = (res.stdout or "").strip()
        if not raw:
            return True, [], ""
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        elements = [
            UIElementInfo(
                name=str(d.get("name") or ""),
                control_type=str(d.get("type") or ""),
                x=int(d.get("x") or 0),
                y=int(d.get("y") or 0),
                w=int(d.get("w") or 0),
                h=int(d.get("h") or 0),
                automation_id=str(d.get("aid") or ""),
            )
            for d in (data if isinstance(data, list) else [])
        ]
        return True, elements, ""
    except Exception as exc:
        return False, [], f"UI inspection failed: {exc}"


def _score_match(query: str, el: UIElementInfo, preferred_types: set[str] | None = None) -> float:
    q = re.sub(r"\s+", " ", query.strip().lower())
    q = re.sub(r"^(?:the|a|an)\s+", "", q)
    q = re.sub(r"\s+(?:button|link|checkbox|box|field|input|tab|option|menu|filter)$", "", q)
    if not q:
        return 0.0

    cand = el.name.lower()
    aid = el.automation_id.lower()
    score = 0.0
    if cand == q or aid == q:
        score = 100.0
    elif cand.startswith(q) or q.startswith(cand) and len(cand) >= 3:
        score = 84.0
    elif re.search(rf"\b{re.escape(q)}\b", cand):
        score = 76.0
    elif q in cand or (aid and q in aid):
        score = 62.0
    else:
        q_words = [w for w in re.findall(r"[a-z0-9]+", q) if len(w) >= 2]
        if q_words:
            hits = sum(1 for w in q_words if w in cand or w in aid)
            if hits:
                score = 48.0 * (hits / len(q_words))

    if score <= 0.0:
        return 0.0
    if preferred_types and el.control_type in preferred_types:
        score += 12.0
    elif el.control_type in _INTERACTIVE_TYPES:
        score += 6.0
    return score


def locate_ui_element(
    query: str,
    *,
    hwnd: int = 0,
    preferred_types: set[str] | None = None,
) -> tuple[bool, UIElementInfo | None, str]:
    """Find the best matching visible UIA control in the target window."""
    ok, elements, err = find_ui_elements(hwnd=hwnd)
    if not ok:
        return False, None, err
    if not elements:
        return False, None, "No readable UI controls found in the active window."

    best: UIElementInfo | None = None
    best_score = 0.0
    for el in elements:
        sc = _score_match(query, el, preferred_types=preferred_types)
        if sc > best_score:
            best_score = sc
            best = el
            best.score = sc

    if best is None or best_score < 28.0:
        return False, None, f'Could not find a control matching "{query}" in the front window.'
    return True, best, ""


def _click_screen_point(px: int, py: int, label: str = "Clicking control") -> None:
    from heynova.live_visuals import smooth_click_at

    smooth_click_at(
        int(px),
        int(py),
        label=label,
        not_doing="Not touching checkout/delete controls",
    )


def click_ui_element(query: str, hwnd: int = 0) -> dict[str, object]:
    """Safely locate and click/toggle a named UI control in the foreground window."""
    blocked_kw = is_blocked_ui_action(query)
    if blocked_kw:
        from heynova.live_visuals import emit_visual_event

        ok, el, _err = locate_ui_element(query, hwnd=hwnd)
        res: dict[str, object] = {
            "ok": False,
            "blocked": True,
            "reason": f'Blocked auto-click on "{blocked_kw}" action for your safety. Please click it yourself.',
        }
        if ok and el is not None:
            res["element"] = {"name": el.name, "type": el.control_type, "x": el.x, "y": el.y, "w": el.w, "h": el.h}
            emit_visual_event(
                "blocked",
                x=el.x + max(1, el.w // 2),
                y=el.y + max(1, el.h // 2),
                status="blocked",
                doing=f"Stopped at '{el.name[:28]}'",
                not_doing=f"NOT clicking '{blocked_kw}' (Safety Guard)",
            )
        else:
            emit_visual_event(
                "blocked",
                status="blocked",
                doing=f"Refused '{query[:28]}'",
                not_doing=f"NOT clicking '{blocked_kw}' (Safety Guard)",
            )
        return res

    ok, el, err = locate_ui_element(query, hwnd=hwnd)
    if not ok or el is None:
        return {"ok": False, "blocked": False, "reason": err}

    blocked_match = is_blocked_ui_action(query, el.name)
    if blocked_match:
        from heynova.live_visuals import emit_visual_event

        emit_visual_event(
            "blocked",
            x=el.x + max(1, el.w // 2),
            y=el.y + max(1, el.h // 2),
            status="blocked",
            doing=f"Stopped at '{el.name[:28]}'",
            not_doing=f"NOT clicking '{blocked_match}' (Safety Guard)",
        )
        return {
            "ok": False,
            "blocked": True,
            "reason": f'Matched "{el.name}" contains protected "{blocked_match}" action. Highlighted it instead so you can click safely.',
            "element": {"name": el.name, "type": el.control_type, "x": el.x, "y": el.y, "w": el.w, "h": el.h},
        }

    cx = el.x + max(1, el.w // 2)
    cy = el.y + max(1, el.h // 2)
    _click_screen_point(cx, cy, label=f"Click: {(el.name or query)[:28]}")
    return {
        "ok": True,
        "blocked": False,
        "clicked": el.name or el.automation_id,
        "control_type": el.control_type,
        "element": {"name": el.name, "type": el.control_type, "x": el.x, "y": el.y, "w": el.w, "h": el.h},
    }


def fill_ui_element(field_query: str, value: str, hwnd: int = 0) -> dict[str, object]:
    """Locate an input field in the active window and fill it cleanly via UIA ValuePattern or paste."""
    blocked_kw = is_blocked_ui_action(field_query)
    if blocked_kw:
        return {
            "ok": False,
            "blocked": True,
            "reason": f'Refused to fill protected "{blocked_kw}" field automatically.',
        }

    ok, el, err = locate_ui_element(field_query, hwnd=hwnd, preferred_types={"Edit", "ComboBox", "Document"})
    if not ok or el is None:
        return {"ok": False, "blocked": False, "reason": err}

    target_hwnd = hwnd or _foreground_hwnd_excluding_self()
    ps_ok = False
    if target_hwnd > 0 and el.name:
        q_name = _ps_quote(el.name)
        q_val = _ps_quote(value)
        ps = rf"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]{int(target_hwnd)})
if ($null -ne $root) {{
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, '{q_name}')
    $found = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
    if ($null -ne $found) {{
        $vp = $null
        if ($found.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)) {{
            $vp.SetValue('{q_val}')
            Write-Output 'VALUE_SET'
        }}
    }}
}}
"""
        try:
            r = subprocess.run(
                ["powershell", "-STA", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            ps_ok = "VALUE_SET" in (r.stdout or "")
        except Exception:
            ps_ok = False

    if not ps_ok:
        from heynova.live_visuals import is_visual_actions_enabled, type_text_live
        from heynova.win_target import _send_ctrl_key, insert_text_safely

        cx = el.x + max(1, el.w // 2)
        cy = el.y + max(1, el.h // 2)
        _click_screen_point(cx, cy, label=f"Focus: {(el.name or field_query)[:26]}")
        _send_ctrl_key(ord("A"))
        if is_visual_actions_enabled() and len(value) <= 140:
            type_text_live(
                value,
                label=f"Typing in {(el.name or field_query)[:24]}",
                not_doing="Not submitting or pressing Enter",
            )
        else:
            insert_text_safely(value)
    else:
        from heynova.live_visuals import smooth_move_cursor

        cx = el.x + max(1, el.w // 2)
        cy = el.y + max(1, el.h // 2)
        smooth_move_cursor(
            cx,
            cy,
            label=f"Filled '{(el.name or field_query)[:24]}'",
            not_doing="Not submitting form",
            duration_s=0.25,
        )

    return {
        "ok": True,
        "field": el.name or el.automation_id,
        "value": value,
        "method": "uia_value" if ps_ok else "focus_paste",
        "element": {"name": el.name, "type": el.control_type, "x": el.x, "y": el.y, "w": el.w, "h": el.h},
    }


class HighlightRingOverlay(QWidget):
    """Click-through glowing spotlight ring to show users where a UI control is on screen."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._label = ""
        self._phase = 0.0
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.stop)

    def show_target(self, x: int, y: int, w: int, h: int, label: str = "", duration_ms: int = 3800) -> None:
        self._label = label[:40]
        self._phase = 0.0

        # Convert physical UIA coordinates into logical Qt screen coordinates
        dpr = 1.0
        for scr in QGuiApplication.screens():
            g = scr.geometry()
            s_dpr = scr.devicePixelRatio() or 1.0
            if g.x() * s_dpr <= x <= (g.x() + g.width()) * s_dpr and g.y() * s_dpr <= y <= (g.y() + g.height()) * s_dpr:
                dpr = s_dpr
                break

        pad = 16
        lx = int(round(x / dpr)) - pad
        ly = int(round(y / dpr)) - pad
        lw = max(44, int(round(w / dpr)) + pad * 2)
        lh = max(34, int(round(h / dpr)) + pad * 2 + (22 if self._label else 0))

        self.setGeometry(lx, ly, lw, lh)
        self.show()
        self.raise_()
        self._anim_timer.start(16)
        self._hide_timer.start(duration_ms)

    def stop(self) -> None:
        self._anim_timer.stop()
        self._hide_timer.stop()
        self.hide()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.14) % (math.tau * 8)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pad = 12.0
        bottom_extra = 22.0 if self._label else 0.0
        ring_rect = QRectF(pad, pad, self.width() - pad * 2.0, self.height() - pad * 2.0 - bottom_extra)

        pulse = 0.5 + 0.5 * math.sin(self._phase)
        outer = ring_rect.adjusted(-3.0 - pulse * 2.5, -3.0 - pulse * 2.5, 3.0 + pulse * 2.5, 3.0 + pulse * 2.5)

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(56, 189, 248, int(80 + 90 * pulse)), 4.5))
        p.drawRoundedRect(outer, 12, 12)

        p.setPen(QPen(QColor("#38BDF8"), 2.4))
        p.setBrush(QColor(56, 189, 248, 22))
        p.drawRoundedRect(ring_rect, 9, 9)

        if self._label:
            lbl_rect = QRectF(pad, ring_rect.bottom() + 4.0, max(90.0, ring_rect.width()), 18.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(9, 11, 18, 225))
            p.drawRoundedRect(lbl_rect, 6, 6)
            p.setPen(QColor("#F8FAFC"))
            f = p.font()
            f.setPointSize(8)
            f.setBold(True)
            p.setFont(f)
            p.drawText(lbl_rect, Qt.AlignmentFlag.AlignCenter, self._label)
