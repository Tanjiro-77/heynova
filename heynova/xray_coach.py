"""X-Ray Vision live screen callout HUD and Cinematic 'Teach Me' interactive spotlight coach."""

from __future__ import annotations

import json
import math
import re
import threading

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heynova import pc_tools, uia_tools
from heynova.screen import capture_screen_png_b64


def _extract_json_array(raw: str) -> list[dict[str, object]]:
    if not raw:
        return []
    m = re.search(r"\[[\s\S]*\]", raw)
    if not m:
        return []
    try:
        arr = json.loads(m.group(0))
        return [x for x in arr if isinstance(x, dict)]
    except Exception:
        return []


def analyze_screen_for_xray(llm, focus_goal: str = "") -> list[dict[str, object]]:
    """Inspect active desktop screen + UI tree to produce X-Ray glass callout annotations."""
    png_b64 = capture_screen_png_b64(max_width=1280)
    ok_ui, els, win_title = uia_tools.find_ui_elements(limit=40)
    ui_hint = ""
    if ok_ui and els:
        sample = [f"{el.name or el.control_type} @({el.x},{el.y})" for el in els[:14] if (el.name or "").strip()]
        ui_hint = "\nVisible UI controls: " + ", ".join(sample)

    goal_line = f"User focus: {focus_goal}\n" if focus_goal else ""
    prompt = (
        f"{goal_line}Analyze the active desktop window ('{win_title or 'Screen'}').{ui_hint}\n"
        "Return ONLY a JSON array (max 5 items) of helpful X-Ray screen annotations.\n"
        "Each object MUST have keys:\n"
        '{"x": <0..1000 int>, "y": <0..1000 int>, "title": "<short 2-5 words>", '
        '"detail": "<1 clear helpful sentence explaining error, formula, translation, or action>", '
        '"kind": "explain|fix|translate|tip", "action_prompt": "<command HeyNova can execute to fix/act on this>"}'
    )
    items: list[dict[str, object]] = []
    if llm is not None and png_b64:
        raw = llm.ask_with_image(prompt, png_b64, max_tokens=900) or ""
        items = _extract_json_array(raw)

    if not items and ok_ui and els:
        # Clean deterministic fallback using foreground UIA coordinates
        scr = QGuiApplication.primaryScreen()
        sw = max(1, (scr.geometry().width() * (scr.devicePixelRatio() or 1.0)) if scr else 1920)
        sh = max(1, (scr.geometry().height() * (scr.devicePixelRatio() or 1.0)) if scr else 1080)
        named = [e for e in els if (e.name or "").strip() and e.w > 12 and e.h > 10][:4]
        for idx, e in enumerate(named):
            nx = max(80, min(920, int((e.x + e.w / 2) * 1000 / sw)))
            ny = max(80, min(920, int((e.y + e.h / 2) * 1000 / sh)))
            items.append(
                {
                    "x": nx,
                    "y": ny,
                    "title": f"{e.control_type}: {e.name[:24]}",
                    "detail": f"Interactive {e.control_type.lower()} in {win_title or 'active window'}.",
                    "kind": "tip",
                    "action_prompt": f"click {e.name}",
                }
            )
    if not items:
        items = [
            {
                "x": 500,
                "y": 360,
                "title": "X-Ray Screen Ready",
                "detail": "Add an AI Vision key (Gemini/OpenAI/Claude) in Settings for live visual bug, formula & translation callouts.",
                "kind": "tip",
                "action_prompt": "inspect screen",
            }
        ]
    return items[:5]


def plan_teach_me_steps(llm, goal: str) -> list[dict[str, object]]:
    """Plan an interactive step-by-step Teach-Me spotlight walkthrough for the active screen."""
    png_b64 = capture_screen_png_b64(max_width=1280)
    ok_ui, els, win_title = uia_tools.find_ui_elements(limit=45)
    ui_hint = ""
    if ok_ui and els:
        ui_hint = "\nDetected UI elements: " + ", ".join(
            f"{el.name} [{el.control_type}]" for el in els[:20] if (el.name or "").strip()
        )
    prompt = (
        f"Teach the user step-by-step how to: {goal}\n"
        f"Active window: {win_title or 'Desktop'}.{ui_hint}\n"
        "Return ONLY a JSON array (2 to 6 steps) where each step has:\n"
        '{"step": 1, "title": "<short step title>", "instruction": "<clear guidance on what to click/type>", '
        '"control_hint": "<exact UI element text if visible else empty>", "x": <0..1000 int>, "y": <0..1000 int>}'
    )
    steps: list[dict[str, object]] = []
    if llm is not None:
        raw = (llm.ask_with_image(prompt, png_b64, max_tokens=950) if png_b64 else None) or llm.chat(
            "You are a clear interactive Windows software instructor. Output JSON only.",
            prompt,
            max_tokens=900,
        )
        steps = _extract_json_array(raw or "")

    if not steps:
        steps = [
            {
                "step": 1,
                "title": "Focus Target App",
                "instruction": f"Make sure the target window for '{goal}' is open and visible.",
                "control_hint": "",
                "x": 500,
                "y": 420,
            },
            {
                "step": 2,
                "title": "Complete Action",
                "instruction": f"Follow the menu or toolbar option related to '{goal}'—or click Auto-Click For Me to ask HeyNova.",
                "control_hint": "",
                "x": 500,
                "y": 540,
            },
        ]

    # Snap coordinates to exact live UIA control center whenever a matching control_hint exists
    scr = QGuiApplication.primaryScreen()
    sw = max(1.0, (scr.geometry().width() * (scr.devicePixelRatio() or 1.0)) if scr else 1920.0)
    sh = max(1.0, (scr.geometry().height() * (scr.devicePixelRatio() or 1.0)) if scr else 1080.0)
    for idx, st in enumerate(steps, 1):
        st["step"] = idx
        hint = str(st.get("control_hint") or "").strip()
        if hint:
            found, el, _ = uia_tools.locate_ui_element(hint)
            if found and el is not None:
                st["x"] = max(40, min(960, int((el.x + el.w / 2) * 1000 / sw)))
                st["y"] = max(40, min(960, int((el.y + el.h / 2) * 1000 / sh)))
                st["box"] = (el.x, el.y, el.w, el.h)
    return steps[:6]


class _XRayCalloutCard(QFrame):
    action_clicked = Signal(str)

    _BADGE_COLORS = {
        "fix": "#F97316",
        "translate": "#A78BFA",
        "explain": "#38BDF8",
        "tip": "#34D399",
    }

    def __init__(self, item: dict[str, object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        kind = str(item.get("kind") or "explain").lower()
        accent = self._BADGE_COLORS.get(kind, "#38BDF8")
        self.setFixedWidth(256)
        self.setStyleSheet(
            f"_XRayCalloutCard {{ background: rgba(10, 14, 24, 232); "
            f"border: 1.5px solid {accent}; border-radius: 14px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(11, 9, 11, 9)
        lay.setSpacing(5)

        hdr = QHBoxLayout()
        tag = QLabel(kind.upper())
        tag.setStyleSheet(
            f"background: {accent}; color: #090D16; border-radius: 5px; padding: 1px 6px; "
            "font-size: 9px; font-weight: 800; border: none;"
        )
        ttl = QLabel(str(item.get("title") or "Callout"))
        ttl.setStyleSheet("color: #F8FAFC; font-size: 12px; font-weight: 700; background: transparent; border: none;")
        ttl.setWordWrap(True)
        hdr.addWidget(tag)
        hdr.addWidget(ttl, 1)
        lay.addLayout(hdr)

        det = QLabel(str(item.get("detail") or ""))
        det.setWordWrap(True)
        det.setStyleSheet("color: #CBD5E1; font-size: 11px; background: transparent; border: none;")
        lay.addWidget(det)

        act = str(item.get("action_prompt") or "").strip()
        if act:
            btn = QPushButton("⚡ Run with Nova")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background: rgba(56,189,248,38); color: #7DD3FC; border: 1px solid rgba(56,189,248,120); "
                "border-radius: 7px; padding: 4px 8px; font-size: 10.5px; font-weight: 700; } "
                "QPushButton:hover { background: rgba(56,189,248,80); color: #FFFFFF; }"
            )
            btn.clicked.connect(lambda: self.action_clicked.emit(act))
            lay.addWidget(btn)


class XRayHudOverlay(QWidget):
    """Full-screen translucent glass X-Ray callout HUD with glowing anchors & clickable actions."""

    action_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._items: list[dict[str, object]] = []
        self._cards: list[tuple[_XRayCalloutCard, QPointF]] = []
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

        self._bar = QFrame(self)
        self._bar.setStyleSheet(
            "QFrame { background: rgba(9, 13, 22, 238); border: 1.5px solid #38BDF8; border-radius: 16px; }"
        )
        bl = QHBoxLayout(self._bar)
        bl.setContentsMargins(14, 7, 10, 7)
        bl.setSpacing(10)
        self._bar_lbl = QLabel("🔍 X-Ray Vision HUD Active — Press Esc or Close to dismiss")
        self._bar_lbl.setStyleSheet("color: #E0F2FE; font-size: 12px; font-weight: 700; background: transparent; border: none;")
        close_btn = QPushButton("Close X-Ray (Esc)")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            "QPushButton { background: rgba(239,68,68,180); color: #FFFFFF; border: none; border-radius: 9px; padding: 4px 10px; font-size: 11px; font-weight: 700; }"
        )
        close_btn.clicked.connect(self.stop)
        bl.addWidget(self._bar_lbl)
        bl.addWidget(close_btn)
        self._bar.adjustSize()

    def show_xray(self, items: list[dict[str, object]]) -> None:
        self.stop()
        scr = QGuiApplication.primaryScreen()
        vg = scr.geometry() if scr else self.geometry()
        self.setGeometry(vg)
        self._items = list(items[:5])

        w, h = max(800, self.width()), max(600, self.height())
        self._bar.adjustSize()
        self._bar.move((w - self._bar.width()) // 2, 18)

        for idx, it in enumerate(self._items):
            nx = max(60, min(940, int(it.get("x") or 500)))
            ny = max(60, min(940, int(it.get("y") or 500)))
            anchor = QPointF(nx * w / 1000.0, ny * h / 1000.0)
            card = _XRayCalloutCard(it, self)
            card.action_clicked.connect(self._on_card_action)
            card.adjustSize()
            cx = int(anchor.x() + 26 if anchor.x() < w - 310 else anchor.x() - card.width() - 26)
            cy = int(max(72, min(h - card.height() - 20, anchor.y() - card.height() / 2 + (idx % 2) * 14)))
            card.move(cx, cy)
            card.show()
            self._cards.append((card, anchor))

        self.show()
        self.raise_()
        self.activateWindow()
        self._timer.start(30)

    def _on_card_action(self, prompt: str) -> None:
        self.stop()
        self.action_requested.emit(prompt)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.16) % (math.tau * 4)
        self.update()

    def stop(self) -> None:
        self._timer.stop()
        for card, _ in self._cards:
            card.deleteLater()
        self._cards.clear()
        self.hide()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.stop()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.stop()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Subtle HUD scan tint across screen
        p.fillRect(self.rect(), QColor(6, 12, 26, 48))

        pulse = 0.5 + 0.5 * math.sin(self._phase)
        for card, anchor in self._cards:
            g = card.geometry()
            edge_x = g.left() if anchor.x() < g.center().x() else g.right()
            edge_pt = QPointF(edge_x, g.center().y())

            p.setPen(QPen(QColor(56, 189, 248, 210), 2.0, Qt.PenStyle.DashLine))
            p.drawLine(anchor, edge_pt)

            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(56, 189, 248, int(90 + 130 * pulse)), 3.0))
            p.drawEllipse(anchor, 11.0 + pulse * 6.0, 11.0 + pulse * 6.0)
            p.setBrush(QColor("#22D3EE"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(anchor, 5.0, 5.0)


class TeachMeOverlay(QWidget):
    """Cinematic dimmed spotlight walkthrough coach showing Step 1..N interactively."""

    auto_click_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._steps: list[dict[str, object]] = []
        self._idx = 0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

        self._card = QFrame(self)
        self._card.setFixedWidth(360)
        self._card.setStyleSheet(
            "QFrame { background: rgba(11, 15, 28, 245); border: 2px solid #22D3EE; border-radius: 16px; }"
        )
        lay = QVBoxLayout(self._card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        self._step_lbl = QLabel("STEP 1")
        self._step_lbl.setStyleSheet("color: #22D3EE; font-size: 10.5px; font-weight: 800; background: transparent; border: none;")
        self._title_lbl = QLabel("")
        self._title_lbl.setStyleSheet("color: #F8FAFC; font-size: 14px; font-weight: 800; background: transparent; border: none;")
        self._desc_lbl = QLabel("")
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setStyleSheet("color: #CBD5E1; font-size: 12px; background: transparent; border: none;")
        lay.addWidget(self._step_lbl)
        lay.addWidget(self._title_lbl)
        lay.addWidget(self._desc_lbl)

        row = QHBoxLayout()
        row.setSpacing(6)
        self._prev_btn = QPushButton("‹ Back")
        self._prev_btn.clicked.connect(self._prev_step)
        self._next_btn = QPushButton("Next Step ›")
        self._next_btn.clicked.connect(self._next_step)
        self._auto_btn = QPushButton("⚡ Auto-Click")
        self._auto_btn.clicked.connect(self._auto_step)
        done_btn = QPushButton("Done")
        done_btn.clicked.connect(self.stop)
        for b, bg in (
            (self._prev_btn, "rgba(255,255,255,22)"),
            (self._next_btn, "#0284C7"),
            (self._auto_btn, "#7C3AED"),
            (done_btn, "rgba(239,68,68,185)"),
        ):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background: {bg}; color: #FFFFFF; border: none; border-radius: 8px; padding: 6px 10px; font-size: 11px; font-weight: 700; }}"
            )
            row.addWidget(b)
        lay.addLayout(row)

    def start_walkthrough(self, steps: list[dict[str, object]]) -> None:
        self._steps = list(steps)
        if not self._steps:
            return
        scr = QGuiApplication.primaryScreen()
        vg = scr.geometry() if scr else self.geometry()
        self.setGeometry(vg)
        self._idx = 0
        self._apply_step()
        self.show()
        self.raise_()
        self.activateWindow()
        self._timer.start(28)

    def _current_anchor(self) -> QPointF:
        st = self._steps[self._idx]
        w, h = max(800, self.width()), max(600, self.height())
        nx = max(60, min(940, int(st.get("x") or 500)))
        ny = max(60, min(940, int(st.get("y") or 500)))
        return QPointF(nx * w / 1000.0, ny * h / 1000.0)

    def _apply_step(self) -> None:
        st = self._steps[self._idx]
        total = len(self._steps)
        self._step_lbl.setText(f"TEACH ME COACH • STEP {self._idx + 1} OF {total}")
        self._title_lbl.setText(str(st.get("title") or "Follow Highlight"))
        self._desc_lbl.setText(str(st.get("instruction") or ""))
        self._prev_btn.setEnabled(self._idx > 0)
        self._next_btn.setText("Finish ✓" if self._idx >= total - 1 else "Next Step ›")

        self._card.adjustSize()
        anc = self._current_anchor()
        w, h = max(800, self.width()), max(600, self.height())
        cx = int(max(20, min(w - self._card.width() - 20, anc.x() - self._card.width() / 2)))
        cy = int(anc.y() + 62 if anc.y() < h - 220 else anc.y() - self._card.height() - 62)
        self._card.move(cx, max(20, cy))
        self.update()

    def _prev_step(self) -> None:
        if self._idx > 0:
            self._idx -= 1
            self._apply_step()

    def _next_step(self) -> None:
        if self._idx < len(self._steps) - 1:
            self._idx += 1
            self._apply_step()
        else:
            self.stop()

    def _auto_step(self) -> None:
        st = self._steps[self._idx]
        hint = str(st.get("control_hint") or "").strip()
        if hint:
            found, el, _ = uia_tools.locate_ui_element(hint)
            if found and el is not None:
                uia_tools.click_ui_element(hint)
                self._next_step()
                return
        nx = float(st.get("x") or 500) / 1000.0
        ny = float(st.get("y") or 500) / 1000.0
        self.stop()
        threading.Thread(target=lambda: pc_tools.mouse_click_normalized(nx, ny, str(st.get("title") or "Teach step")), daemon=True).start()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.16) % (math.tau * 4)
        self.update()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.stop()
            return
        if event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Space):
            self._next_step()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._steps:
            return

        anc = self._current_anchor()
        pulse = 0.5 + 0.5 * math.sin(self._phase)
        rad = 42.0 + pulse * 6.0

        # Smooth dimmed backdrop with glowing circular cutout hole around step target
        bg_path = QPainterPath()
        bg_path.addRect(QRectF(self.rect()))
        hole = QPainterPath()
        hole.addEllipse(anc, rad, rad)
        bg_path = bg_path.subtracted(hole)
        p.fillPath(bg_path, QColor(4, 7, 15, 132))

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(34, 211, 238, 230), 3.0))
        p.drawEllipse(anc, rad, rad)
        p.setPen(QPen(QColor(56, 189, 248, 120), 6.0))
        p.drawEllipse(anc, rad + 6.0, rad + 6.0)
