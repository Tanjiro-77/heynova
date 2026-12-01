"""True MacBook-style pure-black concave-ear Notch UI for HeyNova (matching reference UI)."""

from __future__ import annotations

import ctypes
import datetime as dt
import html
import math
import re

from PySide6.QtCore import (
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class NotchIconButton(QAbstractButton):
    """Crisp QPainter vector icon button matching the reference notch top bar."""

    def __init__(self, kind: str, tooltip: str = "", size: int = 28, circled: bool = True) -> None:
        super().__init__()
        self.kind = kind
        self.circled = circled
        self._active = False
        self._hovered = False
        self._hover_t = 0.0
        self._hover_timer = QTimer(self)
        self._hover_timer.timeout.connect(self._step_hover)
        self.setFixedSize(size, size)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _step_hover(self) -> None:
        target = 1.0 if self._hovered else 0.0
        self._hover_t += (target - self._hover_t) * 0.30
        if abs(target - self._hover_t) < 0.02:
            self._hover_t = target
            self._hover_timer.stop()
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = active
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        if not self._hover_timer.isActive():
            self._hover_timer.start(16)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if not self._hover_timer.isActive():
            self._hover_timer.start(16)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0

        p.save()
        scale = 1.0 + 0.13 * self._hover_t
        p.translate(cx, cy)
        p.scale(scale, scale)
        p.translate(-cx, -cy)

        if self.circled:
            if self._active:
                p.setBrush(QColor("#FFFFFF"))
                p.setPen(Qt.PenStyle.NoPen)
            else:
                alpha_bg = int(10 + 28 * self._hover_t)
                alpha_bd = int(45 + 45 * self._hover_t)
                p.setBrush(QColor(255, 255, 255, alpha_bg))
                p.setPen(QPen(QColor(255, 255, 255, alpha_bd), 1.08))
            p.drawEllipse(QRectF(1.5, 1.5, w - 3, h - 3))
        elif self._hover_t > 0.02:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, int(28 * self._hover_t)))
            p.drawEllipse(QRectF(1, 1, w - 2, h - 2))

        if self.circled and self._active:
            fg = QColor("#050507")
        else:
            c_v = int(212 + 43 * self._hover_t)
            fg = QColor(c_v, c_v, min(255, c_v + 4))
        pen = QPen(fg, 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self.kind == "command":
            arrow = QPainterPath()
            arrow.moveTo(cx - 4.2, cy - 5.2)
            arrow.lineTo(cx - 4.2, cy + 5.2)
            arrow.lineTo(cx - 1.0, cy + 2.3)
            arrow.lineTo(cx + 1.5, cy + 6.0)
            arrow.lineTo(cx + 3.1, cy + 5.0)
            arrow.lineTo(cx + 0.6, cy + 1.4)
            arrow.lineTo(cx + 4.8, cy + 1.4)
            arrow.closeSubpath()
            p.drawPath(arrow)

        elif self.kind == "dictate":
            p.drawRoundedRect(QRectF(cx - 2.4, cy - 5.8, 4.8, 7.6), 2.4, 2.4)
            p.drawArc(QRectF(cx - 4.6, cy - 3.2, 9.2, 7.4), 180 * 16, 180 * 16)
            p.drawLine(QPointF(cx, cy + 4.2), QPointF(cx, cy + 6.8))
            p.drawLine(QPointF(cx - 2.6, cy + 6.8), QPointF(cx + 2.6, cy + 6.8))

        elif self.kind == "write":
            pencil = QPainterPath()
            pencil.moveTo(cx - 4.8, cy + 4.8)
            pencil.lineTo(cx - 3.8, cy + 1.4)
            pencil.lineTo(cx + 2.6, cy - 5.0)
            pencil.lineTo(cx + 5.0, cy - 2.6)
            pencil.lineTo(cx - 1.4, cy + 3.8)
            pencil.closeSubpath()
            p.drawPath(pencil)

        elif self.kind == "type":
            p.drawRoundedRect(QRectF(cx - 6.0, cy - 3.8, 12.0, 7.6), 1.8, 1.8)
            for kx in (-3.2, 0.0, 3.2):
                p.drawPoint(QPointF(cx + kx, cy - 1.2))
            p.drawLine(QPointF(cx - 3.0, cy + 1.6), QPointF(cx + 3.0, cy + 1.6))

        elif self.kind == "dashboard":
            for dx in (-4.4, 0.9):
                for dy in (-4.4, 0.9):
                    p.drawRoundedRect(QRectF(cx + dx, cy + dy, 3.5, 3.5), 0.8, 0.8)

        elif self.kind == "settings":
            for dy, kx in ((-3.2, 1.8), (0.0, -2.2), (3.2, 0.9)):
                p.drawLine(QPointF(cx - 5.5, cy + dy), QPointF(cx + 5.5, cy + dy))
                p.setBrush(QColor("#000000"))
                p.drawEllipse(QPointF(cx + kx, cy + dy), 1.8, 1.8)
                p.setBrush(Qt.BrushStyle.NoBrush)

        elif self.kind == "prev":
            p.setBrush(fg)
            p.drawLine(QPointF(cx - 4.0, cy - 3.6), QPointF(cx - 4.0, cy + 3.6))
            tri = QPainterPath()
            tri.moveTo(cx + 3.6, cy - 3.8)
            tri.lineTo(cx - 2.2, cy)
            tri.lineTo(cx + 3.6, cy + 3.8)
            tri.closeSubpath()
            p.drawPath(tri)

        elif self.kind == "next":
            p.setBrush(fg)
            p.drawLine(QPointF(cx + 4.0, cy - 3.6), QPointF(cx + 4.0, cy + 3.6))
            tri = QPainterPath()
            tri.moveTo(cx - 3.6, cy - 3.8)
            tri.lineTo(cx + 2.2, cy)
            tri.lineTo(cx - 3.6, cy + 3.8)
            tri.closeSubpath()
            p.drawPath(tri)

        elif self.kind == "play_pause":
            p.setBrush(fg)
            tri = QPainterPath()
            tri.moveTo(cx - 4.5, cy - 3.4)
            tri.lineTo(cx - 0.3, cy)
            tri.lineTo(cx - 4.5, cy + 3.4)
            tri.closeSubpath()
            p.drawPath(tri)
            p.drawLine(QPointF(cx + 1.8, cy - 3.2), QPointF(cx + 1.8, cy + 3.2))
            p.drawLine(QPointF(cx + 4.2, cy - 3.2), QPointF(cx + 4.2, cy + 3.2))

        elif self.kind == "stop":
            p.setBrush(fg)
            p.drawRoundedRect(QRectF(cx - 3.2, cy - 3.2, 6.4, 6.4), 1.2, 1.2)
        elif self.kind == "menu":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fg)
            for dx in (-4.4, 0.0, 4.4):
                p.drawEllipse(QPointF(cx + dx, cy), 1.35, 1.35)
        p.restore()


def _paint_eye_lid(
    p: QPainter,
    cx: float,
    cy: float,
    base_w: float,
    base_h: float,
    close_amt: float,
    color: QColor,
    alpha_scale: float = 1.0,
) -> None:
    """Paint a glowing capsule eye with silky eased upper-eyelid closure."""
    t = max(0.0, min(1.0, close_amt))
    e = t * t * (3.0 - 2.0 * t)
    halo_a = int(max(0, min(255, (54 - 30 * e) * alpha_scale)))
    if halo_a > 2:
        g = QRadialGradient(cx, cy + 1.2 * e, 13.5)
        g.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), halo_a))
        g.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(QRectF(cx - 13.5, cy + 1.2 * e - 13.5, 27.0, 27.0))

    col = QColor(color.red(), color.green(), color.blue(), int(max(0, min(255, 255 * alpha_scale))))
    cur_w = base_w + 2.0 * e
    top = cy - base_h / 2.0 + base_h * 0.68 * e
    bot = cy + base_h / 2.0 - base_h * 0.24 * e
    cur_h = max(1.9, bot - top)

    if e < 0.78:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        rad = min(cur_w / 2.0, cur_h / 2.0)
        p.drawRoundedRect(QRectF(cx - cur_w / 2.0, top, cur_w, cur_h), rad, rad)
    else:
        arc_t = (e - 0.78) / 0.22
        mid_y = (top + bot) / 2.0
        dip = 1.8 * arc_t
        lash = QPainterPath()
        lash.moveTo(cx - cur_w / 2.0, mid_y - dip * 0.35)
        lash.quadTo(cx, mid_y + dip, cx + cur_w / 2.0, mid_y - dip * 0.35)
        p.setPen(QPen(col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(lash)


class NovaCoreWidget(QWidget):
    """Glossy dark capsule eyes / live voice waveform / spinner matching screenshot 10 & 13."""

    def __init__(self, framed: bool = True) -> None:
        super().__init__()
        self.framed = framed
        self.setFixedSize(78 if framed else 56, 48 if framed else 44)
        self._state = "idle"
        self._eye_color = QColor("#FFFFFF")
        self._target_level = 0.0
        self._smooth_level = 0.0
        self._look_x = 0.0
        self._look_y = 0.0
        self._target_look_x = 0.0
        self._target_look_y = 0.0
        self._phase = 0.0
        self._state_t = 0.0
        self._blink_progress = 0.0
        self._blinking = False
        self._blink_count = 0
        self._blink_mode = "both"  # "both" | "left" | "right"

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)

        self._blink_timer = QTimer(self)
        self._blink_timer.timeout.connect(self._trigger_blink)
        self._blink_timer.start(3800)

    def set_eye_color(self, hex_color: str) -> None:
        c = QColor(hex_color)
        if c.isValid():
            self._eye_color = c
            self.update()

    def set_state(self, state: str) -> None:
        if state != self._state:
            self._state_t = 0.0
        self._state = state
        if state in {"listening", "thinking", "speaking", "ready", "closed"}:
            if not self._anim_timer.isActive():
                self._anim_timer.start(16)
        elif not self._blinking:
            self._anim_timer.stop()
        self.update()

    def set_level(self, level: float) -> None:
        self._target_level = max(0.0, min(1.0, level))

    def set_look(self, dx: float, dy: float) -> None:
        self._target_look_x = max(-4.5, min(4.5, float(dx)))
        self._target_look_y = max(-3.0, min(3.0, float(dy)))
        self._look_x += (self._target_look_x - self._look_x) * 0.45
        self._look_y += (self._target_look_y - self._look_y) * 0.45
        self.update()

    def _trigger_blink(self) -> None:
        if self._state == "idle" and self.isVisible():
            self._blink_count += 1
            if self._blink_count % 3 == 0:
                self._blink_mode = "left" if (self._blink_count // 3) % 2 == 1 else "right"
            else:
                self._blink_mode = "both"
            self._blinking = True
            self._blink_progress = 0.0
            if not self._anim_timer.isActive():
                self._anim_timer.start(16)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.095) % (math.tau * 10)
        self._state_t = min(1.0, self._state_t + 0.075)
        self._smooth_level += (self._target_level - self._smooth_level) * 0.30
        if self._state != "listening":
            self._target_level *= 0.88

        if self._blinking:
            self._blink_progress += 0.044
            if self._blink_progress >= 1.0:
                self._blink_progress = 0.0
                self._blinking = False
                if self._state not in {"listening", "thinking", "speaking"} and not (
                    self._state in {"ready", "closed"} and self._state_t < 1.0
                ):
                    self._anim_timer.stop()
        elif self._state in {"ready", "closed"} and self._state_t >= 1.0:
            self._anim_timer.stop()
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0

        if self.framed:
            pill = QRectF(1.5, 1.5, w - 3.0, h - 3.0)
            p.setBrush(QColor("#0B0C10"))
            rim_color = {
                "listening": QColor(249, 115, 22, 130),
                "thinking": QColor(167, 139, 250, 135),
                "speaking": QColor(56, 189, 248, 125),
            }.get(self._state, QColor(255, 255, 255, 34))
            p.setPen(QPen(rim_color, 1.15))
            p.drawRoundedRect(pill, (h - 3.0) / 2.0, (h - 3.0) / 2.0)

        if self._state == "listening":
            p.setPen(Qt.PenStyle.NoPen)
            # Warm attentive ambient aura
            aura = QRadialGradient(cx, cy + 2.0, w * 0.45)
            aura.setColorAt(0.0, QColor(249, 115, 22, int(26 + 30 * self._smooth_level)))
            aura.setColorAt(1.0, QColor(249, 115, 22, 0))
            p.setBrush(aura)
            p.drawEllipse(QRectF(cx - 28, cy - 22, 56, 44))

            pulse = min(2.2, self._smooth_level * 2.5)
            eye_y = cy - 5.6 - pulse * 0.65
            eh = 11.4 + pulse * 0.9
            for ex in (cx - 10.6, cx + 10.6):
                g = QRadialGradient(ex, eye_y, 13.5 + pulse * 2.0)
                g.setColorAt(0.0, QColor(255, 237, 213, 72))
                g.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.setBrush(g)
                p.drawEllipse(QRectF(ex - 14, eye_y - 14, 28, 28))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(cx - 14.2, eye_y - eh / 2.0, 7.3, eh), 3.65, 3.65)
            p.drawRoundedRect(QRectF(cx + 6.9, eye_y - eh / 2.0, 7.3, eh), 3.65, 3.65)

            # Reactive 7-bar orange/amber symmetric voice waveform beneath attentive eyes
            bar_w, gap = 2.4, 1.9
            start_x = cx - (7 * bar_w + 6 * gap) / 2.0
            weights = (0.40, 0.72, 0.92, 1.0, 0.92, 0.72, 0.40)
            for i, wt in enumerate(weights):
                wave_v = 0.5 + 0.5 * math.sin(self._phase * 2.1 + abs(i - 3) * 0.95)
                amp = max(0.20, self._smooth_level * 1.32 + wave_v * 0.24) * wt
                bh = 2.8 + min(9.8, amp * 9.8)
                col = QColor("#FB923C") if abs(i - 3) <= 1 else QColor("#F97316")
                p.setBrush(col)
                p.drawRoundedRect(QRectF(start_x + i * (bar_w + gap), cy + 9.4 - bh / 2.0, bar_w, bh), 1.2, 1.2)

        elif self._state == "speaking":
            p.setPen(Qt.PenStyle.NoPen)
            # Soft sky-emerald voice aura behind face
            aura = QRadialGradient(cx, cy, w * 0.46)
            aura.setColorAt(0.0, QColor(56, 189, 248, int(20 + 28 * self._smooth_level)))
            aura.setColorAt(1.0, QColor(56, 189, 248, 0))
            p.setBrush(aura)
            p.drawEllipse(QRectF(cx - 28, cy - 22, 56, 44))

            bounce = self._smooth_level * 1.6
            eye_y = cy - 6.2 + self._look_y * 0.75 - bounce * 0.45
            lx = self._look_x * 0.75
            for ex in (cx - 10.6 + lx, cx + 10.6 + lx):
                g = QRadialGradient(ex, eye_y, 13.0)
                g.setColorAt(0.0, QColor(186, 230, 253, 64))
                g.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.setBrush(g)
                p.drawEllipse(QRectF(ex - 13, eye_y - 13, 26, 26))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(cx - 14.2 + lx, eye_y - 5.6, 7.2, 11.2 + bounce * 0.65), 3.6, 3.6)
            p.drawRoundedRect(QRectF(cx + 7.0 + lx, eye_y - 5.6, 7.2, 11.2 + bounce * 0.65), 3.6, 3.6)

            # Expressive multi-harmonic lip-synced speaking mouth + subtle coral inner tone + side ripples
            cadence = 0.5 + 0.5 * math.sin(self._phase * 2.55)
            syllable = abs(math.cos(self._phase * 4.2))
            open_amt = max(0.14, min(1.0, self._smooth_level * 0.94 + cadence * 0.24 + syllable * 0.16))
            mw = 10.2 + open_amt * 6.2
            mh = 2.4 + open_amt * 8.6
            my_top = cy + 4.2 + bounce * 0.25
            m_left, m_right = cx - mw / 2.0 + lx * 0.25, cx + mw / 2.0 + lx * 0.25
            mcx = (m_left + m_right) / 2.0

            mg = QRadialGradient(mcx, my_top + mh * 0.48, 14.0)
            mg.setColorAt(0.0, QColor(255, 255, 255, 58))
            mg.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(mg)
            p.drawEllipse(QRectF(mcx - 14, my_top + mh * 0.45 - 10, 28, 20))

            mouth = QPainterPath()
            mouth.moveTo(m_left + 2.2, my_top)
            mouth.lineTo(m_right - 2.2, my_top)
            mouth.quadTo(m_right, my_top, m_right, my_top + 2.0)
            mouth.quadTo(m_right, my_top + mh, mcx, my_top + mh)
            mouth.quadTo(m_left, my_top + mh, m_left, my_top + 2.0)
            mouth.quadTo(m_left, my_top, m_left + 2.2, my_top)
            mouth.closeSubpath()
            p.setBrush(QColor("#FFFFFF"))
            p.drawPath(mouth)

            if open_amt > 0.42:
                # Warm gentle inner highlight when speaking expressively
                p.setBrush(QColor(251, 113, 133, int(135 * (open_amt - 0.35))))
                tw = mw * 0.50
                th = mh * 0.38
                p.drawEllipse(QRectF(mcx - tw / 2.0, my_top + mh - th - 0.8, tw, th))

            if open_amt > 0.55:
                rip_a = int(140 * (open_amt - 0.50))
                p.setPen(QPen(QColor(125, 211, 252, rip_a), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(m_right + 2.5, my_top + 0.5, 4.0, mh - 1.0), -55 * 16, 110 * 16)
                p.drawArc(QRectF(m_left - 6.5, my_top + 0.5, 4.0, mh - 1.0), 125 * 16, 110 * 16)

        elif self._state == "thinking":
            p.setPen(Qt.PenStyle.NoPen)
            # Soft violet thinking halo
            aura = QRadialGradient(cx, cy - 1.0, w * 0.46)
            aura.setColorAt(0.0, QColor(167, 139, 250, 38))
            aura.setColorAt(1.0, QColor(167, 139, 250, 0))
            p.setBrush(aura)
            p.drawEllipse(QRectF(cx - 28, cy - 22, 56, 44))

            gx = math.sin(self._phase * 0.92) * 3.6
            gy = -1.8 + math.cos(self._phase * 1.40) * 0.9
            eye_y = cy - 4.6 + gy
            for ex in (cx - 10.6 + gx, cx + 10.6 + gx):
                g = QRadialGradient(ex, eye_y, 13.5)
                g.setColorAt(0.0, QColor(196, 181, 253, 68))
                g.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.setBrush(g)
                p.drawEllipse(QRectF(ex - 13, eye_y - 13, 26, 26))

            # Expressive asymmetric pondering eyes
            p.setBrush(QColor("#FFFFFF"))
            squint = 0.5 + 0.5 * math.sin(self._phase * 1.35)
            p.drawRoundedRect(QRectF(cx - 14.2 + gx, eye_y - 5.4, 7.1, 10.8 - squint * 1.1), 3.55, 3.55)
            p.drawRoundedRect(QRectF(cx + 7.1 + gx, eye_y - 4.1, 7.1, 8.2 + squint * 1.3), 3.45, 3.45)

            # Orbiting floating thought orbs rising gently above-right
            for i in range(4):
                t_dot = ((self._phase * 0.42) + i * 0.25) % 1.0
                dx_dot = cx + 15.0 + i * 2.4 + math.sin(t_dot * math.tau + i) * 1.3
                dy_dot = cy - 4.0 - t_dot * 13.5
                alpha_dot = int(225 * math.sin(t_dot * math.pi))
                rad_dot = 1.15 + (i % 3) * 0.48
                col = QColor(216, 180, 254, max(0, min(255, alpha_dot))) if i % 2 == 0 else QColor(165, 243, 252, max(0, min(255, alpha_dot)))
                p.setBrush(col)
                p.drawEllipse(QPointF(dx_dot, dy_dot), rad_dot, rad_dot)

            # Smooth animated downward-curving thinking mouth flexing downward gently
            drop = 0.5 + 0.5 * math.sin(self._phase * 1.85)
            mx = cx + gx * 0.45
            my = cy + 6.4 + drop * 4.4
            half_m = 6.9 + drop * 1.8
            arch = 3.3 + drop * 2.5

            mg = QRadialGradient(mx, my, 12.5)
            mg.setColorAt(0.0, QColor(216, 180, 254, 48))
            mg.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(mg)
            p.drawEllipse(QRectF(mx - 12.5, my - 7.5, 25, 15))

            think_mouth = QPainterPath()
            think_mouth.moveTo(mx - half_m, my + arch * 0.56)
            think_mouth.quadTo(mx, my - arch * 0.88, mx + half_m, my + arch * 0.56)
            p.setPen(QPen(QColor("#FFFFFF"), 2.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(think_mouth)

        elif self._state == "ready":
            # Smoothly ease left eye into cute winking ^ arch + glowing right eye + warm smile
            eye_col = self._eye_color
            rt = max(0.0, min(1.0, self._state_t))
            re_ = 1.0 - (1.0 - rt) ** 3

            if re_ < 0.45:
                _paint_eye_lid(p, cx - 10.6, cy - 0.8, 7.3, 12.2, re_ / 0.45, eye_col)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                g = QRadialGradient(cx - 10.6, cy - 1.5, 13.5)
                g.setColorAt(0.0, QColor(eye_col.red(), eye_col.green(), eye_col.blue(), 58))
                g.setColorAt(1.0, QColor(eye_col.red(), eye_col.green(), eye_col.blue(), 0))
                p.setBrush(g)
                p.drawEllipse(QRectF(cx - 10.6 - 13.5, cy - 15.0, 27, 27))
                lift = (re_ - 0.45) / 0.55
                arch = QPainterPath()
                arch.moveTo(cx - 14.5, cy + 0.5)
                arch.quadTo(cx - 10.6, cy - 5.2 * lift, cx - 6.7, cy + 0.5)
                p.setPen(QPen(eye_col, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(arch)

            _paint_eye_lid(p, cx + 10.55, cy - 0.7, 7.3, 12.2, 0.0, eye_col)

            smile = QPainterPath()
            smile.moveTo(cx - 3.0, cy + 4.4)
            smile.quadTo(cx, cy + 4.4 + 4.2 * re_, cx + 3.0, cy + 4.4)
            p.setPen(QPen(eye_col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(smile)

        elif self._state == "closed":
            ct = max(0.0, min(1.0, self._state_t))
            close_amt = 1.0 - (1.0 - ct) ** 2.5
            ec = self._eye_color
            _paint_eye_lid(p, cx - 10.55, cy, 7.3, 12.6, close_amt, ec)
            _paint_eye_lid(p, cx + 10.55, cy, 7.3, 12.6, close_amt, ec)

        else:
            close_amt = math.sin(self._blink_progress * math.pi) ** 1.35 if self._blinking else 0.0
            left_close = close_amt if self._blink_mode in {"both", "left"} else 0.0
            right_close = close_amt if self._blink_mode in {"both", "right"} else 0.0
            lx, ly = self._look_x, self._look_y
            ec = self._eye_color
            _paint_eye_lid(p, cx - 10.55 + lx, cy + ly, 7.3, 12.6, left_close, ec)
            _paint_eye_lid(p, cx + 10.55 + lx, cy + ly, 7.3, 12.6, right_close, ec)


class FocusRingWidget(QWidget):
    """Smooth 60 FPS red circular countdown ring matching screenshot 10."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(40, 40)
        self._progress = 1.0
        self._display_progress = 1.0
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._step)

    def _step(self) -> None:
        self._display_progress += (self._progress - self._display_progress) * 0.25
        if abs(self._progress - self._display_progress) < 0.002:
            self._display_progress = self._progress
            self._anim.stop()
        self.update()

    def set_progress(self, fraction: float) -> None:
        self._progress = max(0.0, min(1.0, fraction))
        if not self._anim.isActive():
            self._anim.start(16)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(4, 4, 32, 32)
        p.setPen(QPen(QColor(239, 68, 68, 55), 3.4))
        p.drawEllipse(r)
        p.setPen(QPen(QColor("#EF4444"), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(r, 90 * 16, -int(self._display_progress * 360 * 16))


class SunsetArtTile(QWidget):
    """Warm sunset artwork badge matching the reference notch screenshots."""

    def __init__(self, size: int = 24) -> None:
        super().__init__()
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = float(self.width())
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor("#FB923C"))
        grad.setColorAt(0.55, QColor("#E11D48"))
        grad.setColorAt(1.0, QColor("#31102F"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.25, s * 0.25)
        p.setBrush(QColor("#FDE047"))
        p.drawEllipse(QRectF(s * 0.30, s * 0.26, s * 0.40, s * 0.40))


class MiniWaveWidget(QWidget):
    """Compact equalizer / subtle dots indicator inside the resting notch bar ('Bars' | 'Dots' | 'Off')."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(28, 20)
        self._phase = 0.0
        self._style = "bars"
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def set_bar_style(self, style: str) -> None:
        self._style = style
        self.update()

    def set_running(self, on: bool) -> None:
        if on and self._style != "off" and not self._timer.isActive():
            self._timer.start(45)
        elif (not on or self._style == "off") and self._timer.isActive():
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.35) % math.tau
        self.update()

    def paintEvent(self, event) -> None:
        if self._style == "off":
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self._style == "dots":
            for i in range(4):
                alpha = int(125 + 95 * abs(math.sin(self._phase * 0.7 + i * 0.8)))
                p.setBrush(QColor(161, 161, 170, alpha))
                p.drawEllipse(QPointF(5.0 + i * 5.8, 10.0), 1.4, 1.4)
            return
        p.setBrush(QColor("#F97316"))
        for i in range(4):
            bh = 5.0 + abs(math.sin(self._phase + i * 0.9)) * 11.0
            p.drawRoundedRect(QRectF(2.0 + i * 6.5, 10.0 - bh / 2.0, 3.2, bh), 1.6, 1.6)


class MediaProgressWidget(QWidget):
    """Smoothly animated timeline inside Music + Lyrics supporting Wave / Line / Pixels / Bars / Spark / Hearts."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(12)
        self._frac = 0.25
        self._smooth_frac = 0.25
        self._style = "wave"
        self._phase = 0.0
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._step)

    def set_bar_style(self, style: str) -> None:
        self._style = style
        if style == "wave" and self.isVisible() and not self._anim.isActive():
            self._anim.start(25)
        self.update()

    def set_active(self, active: bool) -> None:
        if not active:
            self._anim.stop()
        elif self._style == "wave" and not self._anim.isActive():
            self._anim.start(25)

    def hideEvent(self, event) -> None:
        self._anim.stop()
        super().hideEvent(event)

    def _step(self) -> None:
        self._phase = (self._phase + 0.16) % (math.tau * 8)
        self._smooth_frac += (self._frac - self._smooth_frac) * 0.25
        if abs(self._frac - self._smooth_frac) < 0.003 and self._style != "wave":
            self._smooth_frac = self._frac
            self._anim.stop()
        self.update()

    def set_progress(self, frac: float) -> None:
        self._frac = max(0.0, min(1.0, frac))
        if not self._anim.isActive():
            self._anim.start(25)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cy = h / 2.0
        fw = max(6.0, w * self._smooth_frac)

        if self._style == "wave":
            p.setPen(QPen(QColor(255, 255, 255, 48), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(fw, cy), QPointF(w, cy))
            path = QPainterPath()
            steps = max(8, int(fw / 3))
            for i in range(steps + 1):
                x = (i / steps) * fw
                y = cy + math.sin(x * 0.24 - self._phase) * 2.6
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            p.setPen(QPen(QColor("#FB7185"), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(path)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(min(w - 3.0, fw), cy), 2.6, 2.6)
            return

        if self._style == "pixels":
            p.setPen(Qt.PenStyle.NoPen)
            px_w = 5.0
            gap = 2.0
            total_cols = max(1, int(w / (px_w + gap)))
            lit = int(round(total_cols * self._smooth_frac))
            for i in range(total_cols):
                p.setBrush(QColor("#FB7185") if i <= lit else QColor(255, 255, 255, 40))
                p.drawRect(QRectF(i * (px_w + gap), cy - 2.2, px_w, 4.4))
            return

        if self._style == "bars":
            p.setPen(Qt.PenStyle.NoPen)
            bw = 2.6
            gap = 2.4
            total_cols = max(1, int(w / (bw + gap)))
            lit = int(round(total_cols * self._smooth_frac))
            for i in range(total_cols):
                bh = 3.2 + (i % 3) * 2.1
                p.setBrush(QColor("#FB7185") if i <= lit else QColor(255, 255, 255, 40))
                p.drawRoundedRect(QRectF(i * (bw + gap), cy - bh / 2.0, bw, bh), 1.3, 1.3)
            return

        if self._style == "hearts":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 42))
            p.drawRoundedRect(QRectF(0, cy - 1.5, w, 3.0), 1.5, 1.5)
            p.setBrush(QColor("#FB7185"))
            p.drawRoundedRect(QRectF(0, cy - 1.5, fw, 3.0), 1.5, 1.5)
            hx = min(w - 6.0, fw)
            p.setPen(QColor("#FB7185"))
            f = p.font()
            f.setPointSize(9)
            p.setFont(f)
            p.drawText(QRectF(hx - 6, 0, 14, h), Qt.AlignmentFlag.AlignCenter, "♥")
            return

        # 'line' and 'spark'
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 42))
        p.drawRoundedRect(QRectF(0, cy - 1.6, w, 3.2), 1.6, 1.6)
        p.setBrush(QColor("#FB7185"))
        p.drawRoundedRect(QRectF(0, cy - 1.6, fw, 3.2), 1.6, 1.6)
        tip_x = min(w - 3.5, fw)
        if self._style == "spark":
            p.setBrush(QColor("#FDE047"))
            p.drawEllipse(QPointF(tip_x, cy), 4.0, 4.0)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(tip_x, cy), 2.5, 2.5)


class HudStripWidget(QWidget):
    """Windows-in-the-notch OSD HUD for Volume, Brightness, Charging & Battery."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(230, 26)
        self.kind = "volume"
        self.label = ""
        self.value = 0.0
        self._smooth_val = 0.0
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._step)

    def _step(self) -> None:
        if self.value < 0.0:
            self._anim.stop()
            return
        self._smooth_val += (self.value - self._smooth_val) * 0.28
        if abs(self.value - self._smooth_val) < 0.004:
            self._smooth_val = self.value
            self._anim.stop()
        self.update()

    def set_hud(self, kind: str, label: str, value: float | None = None) -> None:
        self.kind = kind
        self.label = label
        self.value = -1.0 if value is None else max(0.0, min(1.0, float(value)))
        if self.value >= 0.0 and not self._anim.isActive():
            self._anim.start(16)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = float(self.height())
        cy = h / 2.0
        accent = {
            "power": QColor("#34D399"),
            "brightness": QColor("#FACC15"),
            "mute": QColor("#F87171"),
        }.get(self.kind, QColor("#FFFFFF"))

        p.setPen(QPen(accent, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        ix = 10.0
        if self.kind in {"volume", "mute"}:
            spk = QPainterPath()
            spk.moveTo(ix - 4, cy - 2.2)
            spk.lineTo(ix - 1, cy - 2.2)
            spk.lineTo(ix + 2.5, cy - 5.2)
            spk.lineTo(ix + 2.5, cy + 5.2)
            spk.lineTo(ix - 1, cy + 2.2)
            spk.lineTo(ix - 4, cy + 2.2)
            spk.closeSubpath()
            p.setBrush(accent)
            p.drawPath(spk)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.kind == "mute":
                p.drawLine(QPointF(ix + 5, cy - 3), QPointF(ix + 9, cy + 3))
                p.drawLine(QPointF(ix + 9, cy - 3), QPointF(ix + 5, cy + 3))
            else:
                p.drawArc(QRectF(ix + 2, cy - 4, 5, 8), -45 * 16, 90 * 16)
        elif self.kind == "brightness":
            p.drawEllipse(QPointF(ix + 2, cy), 3.4, 3.4)
            for a in range(0, 360, 45):
                rad = math.radians(a)
                p.drawLine(
                    QPointF(ix + 2 + math.cos(rad) * 5.2, cy + math.sin(rad) * 5.2),
                    QPointF(ix + 2 + math.cos(rad) * 7.2, cy + math.sin(rad) * 7.2),
                )
        elif self.kind == "power":
            bolt = QPainterPath()
            bolt.moveTo(ix + 3, cy - 6.0)
            bolt.lineTo(ix - 2, cy + 0.5)
            bolt.lineTo(ix + 1.5, cy + 0.5)
            bolt.lineTo(ix - 1, cy + 6.0)
            bolt.lineTo(ix + 5.0, cy - 0.5)
            bolt.lineTo(ix + 1.5, cy - 0.5)
            bolt.closeSubpath()
            p.setBrush(accent)
            p.drawPath(bolt)

        p.setPen(QColor("#F4F4F5"))
        f = p.font()
        f.setPointSize(9)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(26, 0, 120 if self.value >= 0 else 198, h), Qt.AlignmentFlag.AlignVCenter, self.label)

        if self.value >= 0.0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 42))
            p.drawRoundedRect(QRectF(148, cy - 2.5, 76, 5.0), 2.5, 2.5)
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(148, cy - 2.5, max(4.0, 76.0 * self._smooth_val), 5.0), 2.5, 2.5)


_NOTCH_COLORS = (
    "#000000",
    "#1C1F26",
    "#111C2D",
    "#1D162B",
    "#0E221A",
    "#291320",
    "#181533",
    "#241814",
    "#23121E",
)
_EYE_COLORS = ("#FFFFFF", "#7DD3FC", "#86EFAC", "#FDE68A", "#F9A8D4")


class _SwatchButton(QAbstractButton):
    """Circular color swatch with blue selection ring matching Nixi's Look panel."""

    def __init__(self, hex_color: str) -> None:
        super().__init__()
        self.hex_color = hex_color
        self._selected = False
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_selected(self, sel: bool) -> None:
        self._selected = sel
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._selected:
            p.setPen(QPen(QColor("#3B82F6"), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(1.5, 1.5, 19.0, 19.0))
        fill = QColor(self.hex_color)
        p.setPen(QPen(QColor(255, 255, 255, 75), 1.0))
        p.setBrush(fill)
        p.drawEllipse(QRectF(4.5, 4.5, 13.0, 13.0))


class _UnderlineChoiceBtn(QAbstractButton):
    """Text option with crisp blue active underline matching Nixi's Look panel."""

    def __init__(self, label: str, value: str) -> None:
        super().__init__()
        self.label = label
        self.value = value
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        w = max(30, len(label) * 7 + 12)
        self.setFixedSize(w, 24)

    def set_selected(self, sel: bool) -> None:
        self._selected = sel
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = p.font()
        f.setPointSize(9)
        f.setWeight(f.Weight.DemiBold if self._selected else f.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF") if self._selected else QColor("#A1A1AA"))
        p.drawText(QRectF(0, 0, self.width(), self.height() - 3), Qt.AlignmentFlag.AlignCenter, self.label)
        if self._selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#3B82F6"))
            p.drawRoundedRect(QRectF(2, self.height() - 2.5, self.width() - 4, 2.2), 1.1, 1.1)


class _MenuGridTile(QAbstractButton):
    """Icon + label menu tile matching Nixi's right-click 4-column Menu grid."""

    def __init__(self, action_id: str, label: str, danger: bool = False) -> None:
        super().__init__()
        self.action_id = action_id
        self.label = label
        self.danger = danger
        self._hovered = False
        self.setFixedSize(98, 52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        if self._hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(QRectF(2, 1, w - 4, h - 2), 9, 9)

        fg = QColor("#EF4444") if self.danger else QColor("#F4F4F5")
        cx, cy = w / 2.0, 18.0
        p.setPen(QPen(fg, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)

        aid = self.action_id
        if aid == "history":
            p.drawArc(QRectF(cx - 5.5, cy - 5.5, 11.0, 11.0), -60 * 16, 290 * 16)
            p.drawLine(QPointF(cx - 6.2, cy - 2.0), QPointF(cx - 4.4, cy - 0.5))
            p.drawLine(QPointF(cx - 4.4, cy - 0.5), QPointF(cx - 2.7, cy - 2.2))
            p.drawLine(QPointF(cx, cy - 2.6), QPointF(cx, cy + 0.4))
            p.drawLine(QPointF(cx, cy + 0.4), QPointF(cx + 2.2, cy + 1.6))
        elif aid == "new_chat":
            pen_p = QPainterPath()
            pen_p.moveTo(cx - 4.8, cy + 4.8)
            pen_p.lineTo(cx - 3.6, cy + 1.3)
            pen_p.lineTo(cx + 2.7, cy - 5.0)
            pen_p.lineTo(cx + 5.0, cy - 2.7)
            pen_p.lineTo(cx - 1.3, cy + 3.6)
            pen_p.closeSubpath()
            p.setBrush(fg)
            p.drawPath(pen_p)
        elif aid == "teleprompter":
            for dy in (-3.4, 0.0, 3.4):
                p.drawLine(QPointF(cx - 5.0, cy + dy), QPointF(cx + 5.0, cy + dy))
        elif aid == "capabilities":
            star = QPainterPath()
            star.moveTo(cx, cy - 6.2)
            star.quadTo(cx + 0.9, cy - 0.9, cx + 6.2, cy)
            star.quadTo(cx + 0.9, cy + 0.9, cx, cy + 6.2)
            star.quadTo(cx - 0.9, cy + 0.9, cx - 6.2, cy)
            star.quadTo(cx - 0.9, cy - 0.9, cx, cy - 6.2)
            p.setBrush(fg)
            p.drawPath(star)
        elif aid == "sites":
            p.drawEllipse(QPointF(cx, cy), 5.6, 5.6)
            p.drawEllipse(QPointF(cx, cy), 2.8, 2.8)
            p.setBrush(fg)
            p.drawEllipse(QPointF(cx, cy), 0.9, 0.9)
        elif aid == "apps":
            for dx in (-4.4, 0.8):
                for dy in (-4.4, 0.8):
                    p.drawRoundedRect(QRectF(cx + dx, cy + dy, 3.6, 3.6), 0.7, 0.7)
        elif aid == "guide":
            p.drawLine(QPointF(cx - 4.2, cy - 5.4), QPointF(cx - 4.2, cy + 5.6))
            p.setBrush(fg)
            p.drawRect(QRectF(cx - 4.2, cy - 5.2, 8.6, 5.6))
        elif aid == "check":
            p.drawLine(QPointF(cx - 4.8, cy + 0.4), QPointF(cx - 1.4, cy + 4.0))
            p.drawLine(QPointF(cx - 1.4, cy + 4.0), QPointF(cx + 5.2, cy - 4.2))
        elif aid == "privacy":
            p.drawRoundedRect(QRectF(cx - 4.8, cy - 5.5, 9.6, 11.0), 1.4, 1.4)
            p.drawEllipse(QPointF(cx, cy - 1.5), 1.6, 1.6)
            p.drawLine(QPointF(cx, cy + 0.2), QPointF(cx, cy + 3.4))
            p.drawLine(QPointF(cx, cy + 2.2), QPointF(cx + 1.5, cy + 2.2))
        elif aid == "report":
            p.drawRoundedRect(QRectF(cx - 6.0, cy - 4.2, 12.0, 8.4), 1.2, 1.2)
            p.drawLine(QPointF(cx - 5.6, cy - 3.6), QPointF(cx, cy + 0.8))
            p.drawLine(QPointF(cx + 5.6, cy - 3.6), QPointF(cx, cy + 0.8))
        elif aid == "settings":
            p.drawEllipse(QPointF(cx, cy), 4.2, 4.2)
            p.drawEllipse(QPointF(cx, cy), 1.6, 1.6)
            for k in range(8):
                ang = k * (math.tau / 8.0)
                p.drawLine(
                    QPointF(cx + math.cos(ang) * 4.4, cy + math.sin(ang) * 4.4),
                    QPointF(cx + math.cos(ang) * 6.0, cy + math.sin(ang) * 6.0),
                )
        elif aid == "look":
            p.drawEllipse(QRectF(cx - 5.5, cy - 5.5, 11.0, 11.0))
            semi = QPainterPath()
            semi.moveTo(cx, cy - 5.5)
            semi.arcTo(QRectF(cx - 5.5, cy - 5.5, 11.0, 11.0), 90, 180)
            semi.closeSubpath()
            p.setBrush(fg)
            p.drawPath(semi)
        elif aid == "exit":
            p.drawArc(QRectF(cx - 5.0, cy - 4.4, 10.0, 10.0), 125 * 16, 290 * 16)
            p.drawLine(QPointF(cx, cy - 6.0), QPointF(cx, cy - 0.6))

        f = p.font()
        f.setPointSize(8)
        f.setWeight(f.Weight.Medium)
        p.setFont(f)
        p.setPen(fg)
        p.drawText(QRectF(1, 30, w - 2, 18), Qt.AlignmentFlag.AlignCenter, self.label)


class NotchLookMenuPanel(QFrame):
    """In-notch pure-black Menu & Look customization panel matching screenshots."""

    look_changed = Signal(dict)
    action_triggered = Signal(str)
    closed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(420)
        self.setStyleSheet("QFrame { background: transparent; border: none; }")
        self._state: dict[str, str] = {
            "notch_shape": "notch",
            "notch_color": "#000000",
            "eye_color": "#FFFFFF",
            "song_bar_style": "wave",
            "in_bar_style": "bars",
            "behind_music": "album",
        }

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 2, 6, 4)
        outer.setSpacing(6)

        self.eyes = NovaCoreWidget(framed=False)
        outer.addWidget(self.eyes, alignment=Qt.AlignmentFlag.AlignHCenter)

        nav = QHBoxLayout()
        nav.setContentsMargins(4, 0, 4, 4)
        nav_css = "QPushButton { background: transparent; border: none; color: #3B82F6; font-size: 12px; font-weight: 600; padding: 2px 4px; }"
        self.left_nav_btn = QPushButton("‹ Menu")
        self.left_nav_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.left_nav_btn.setStyleSheet(nav_css)
        self.left_nav_btn.clicked.connect(lambda: self.show_page(0))

        self.menu_hdr_lbl = QLabel("Menu")
        self.menu_hdr_lbl.setStyleSheet("color: #FFFFFF; font-size: 13.5px; font-weight: 600; background: transparent;")

        self.title_lbl = QLabel("Look")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_lbl.setStyleSheet("color: #FFFFFF; font-size: 13px; font-weight: 700; background: transparent;")

        done_btn = QPushButton("Done")
        done_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        done_btn.setStyleSheet(nav_css)
        done_btn.clicked.connect(self.closed.emit)

        nav.addWidget(self.menu_hdr_lbl)
        nav.addWidget(self.left_nav_btn)
        nav.addStretch()
        nav.addWidget(self.title_lbl)
        nav.addStretch()
        nav.addWidget(done_btn)
        outer.addLayout(nav)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        # Page 0: Main 4-column icon grid Menu matching Nixi screenshot
        p_menu = QWidget()
        grid = QGridLayout(p_menu)
        grid.setContentsMargins(2, 2, 2, 4)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(6)
        grid_items = [
            ("history", "History", False),
            ("new_chat", "New chat", False),
            ("teleprompter", "Teleprompter", False),
            ("capabilities", "What Nova can do", False),
            ("sites", "Your sites", False),
            ("apps", "App names", False),
            ("guide", "Guide", False),
            ("check", "System check", False),
            ("privacy", "Privacy", False),
            ("report", "Report a problem", False),
            ("settings", "Settings", False),
            ("look", "Look", False),
            ("exit", "Quit", True),
        ]
        for idx, (act_id, label, danger) in enumerate(grid_items):
            r, c = divmod(idx, 4)
            tile = _MenuGridTile(act_id, label, danger=danger)
            if act_id == "look":
                tile.clicked.connect(lambda: self.show_page(1))
            else:
                tile.clicked.connect(lambda _=False, a=act_id: self.action_triggered.emit(a))
            grid.addWidget(tile, r, c, Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(p_menu)

        # Page 1: Look customizer matching Nixi screenshots 2 & 3
        p_look = QWidget()
        ll = QVBoxLayout(p_look)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)

        self._choice_groups: dict[str, list[_UnderlineChoiceBtn]] = {}
        self._notch_swatches: list[_SwatchButton] = []
        self._eye_swatches: list[_SwatchButton] = []

        ll.addWidget(self._build_choice_row("Shape", "notch_shape", [("Notch", "notch"), ("Island", "island")]))
        ll.addWidget(self._divider())
        ll.addWidget(self._build_swatch_row("Colour", "notch_color", _NOTCH_COLORS, self._notch_swatches))
        ll.addWidget(self._divider())
        ll.addWidget(self._build_swatch_row("Eyes", "eye_color", _EYE_COLORS, self._eye_swatches))
        ll.addWidget(self._divider())
        ll.addWidget(
            self._build_choice_row(
                "Song bar",
                "song_bar_style",
                [("Wave", "wave"), ("Line", "line"), ("Pixels", "pixels"), ("Bars", "bars"), ("Spark", "spark"), ("Hearts", "hearts")],
            )
        )
        ll.addWidget(self._divider())
        ll.addWidget(self._build_choice_row("In the bar", "in_bar_style", [("Bars", "bars"), ("Dots", "dots"), ("Off", "off")]))
        ll.addWidget(self._divider())
        ll.addWidget(self._build_choice_row("Behind music", "behind_music", [("Album colours", "album"), ("Plain", "plain")]))
        self.stack.addWidget(p_look)
        self.show_page(0)

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background-color: rgba(255, 255, 255, 24); border: none;")
        return line

    def _build_choice_row(self, title: str, key: str, items: list[tuple[str, str]]) -> QWidget:
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(4, 7, 4, 7)
        hl.setSpacing(6)
        lbl = QLabel(title)
        lbl.setStyleSheet("color: #F4F4F5; font-size: 12px; font-weight: 500; background: transparent;")
        hl.addWidget(lbl)
        hl.addStretch(1)
        btns: list[_UnderlineChoiceBtn] = []
        for label, val in items:
            b = _UnderlineChoiceBtn(label, val)
            b.clicked.connect(lambda _=False, k=key, v=val: self._update_field(k, v))
            btns.append(b)
            hl.addWidget(b)
        self._choice_groups[key] = btns
        return row

    def _build_swatch_row(
        self, title: str, key: str, colors: tuple[str, ...], store: list[_SwatchButton]
    ) -> QWidget:
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(4, 7, 4, 7)
        hl.setSpacing(5)
        lbl = QLabel(title)
        lbl.setStyleSheet("color: #F4F4F5; font-size: 12px; font-weight: 500; background: transparent;")
        hl.addWidget(lbl)
        hl.addStretch(1)
        for col in colors:
            sw = _SwatchButton(col)
            sw.clicked.connect(lambda _=False, k=key, c=col: self._update_field(k, c))
            store.append(sw)
            hl.addWidget(sw)
        return row

    def _toggle_page(self) -> None:
        self.show_page(0 if self.stack.currentIndex() == 1 else 1)

    def show_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        is_look = idx == 1
        self.left_nav_btn.setVisible(is_look)
        self.title_lbl.setVisible(is_look)
        self.menu_hdr_lbl.setVisible(not is_look)
        self.eyes.set_state("idle" if is_look else "closed")

    def set_look_state(self, look: dict[str, str]) -> None:
        self._state.update(look)
        for key, btns in self._choice_groups.items():
            cur = self._state.get(key, "")
            for b in btns:
                b.set_selected(b.value == cur)
        for sw in self._notch_swatches:
            sw.set_selected(sw.hex_color.lower() == self._state.get("notch_color", "#000000").lower())
        for sw in self._eye_swatches:
            sw.set_selected(sw.hex_color.lower() == self._state.get("eye_color", "#FFFFFF").lower())
        self.eyes.set_eye_color(self._state.get("eye_color", "#FFFFFF"))

    def _update_field(self, key: str, value: str) -> None:
        self._state[key] = value
        self.set_look_state(self._state)
        self.look_changed.emit(dict(self._state))


class FloatingPill(QWidget):
    """True MacBook-style pure-black concave-ear notch matching the heynixi screenshots."""

    mode_requested = Signal(str)
    text_command_submitted = Signal(str)
    settings_requested = Signal()
    system_check_requested = Signal()
    dashboard_requested = Signal()
    history_requested = Signal()
    new_chat_requested = Signal()
    capabilities_requested = Signal()
    sites_requested = Signal()
    apps_requested = Signal()
    guide_requested = Signal()
    privacy_requested = Signal()
    report_requested = Signal()
    exit_requested = Signal()
    teleprompter_requested = Signal()
    focus_finished = Signal(str)
    media_action_requested = Signal(str)
    position_changed = Signal(int, int)
    look_changed = Signal(dict)

    _EAR = 15

    def __init__(
        self,
        opacity: float = 0.99,
        pos: tuple[int, int] | None = None,
        idle_tuck: bool = True,
        look: dict[str, str] | None = None,
    ) -> None:
        super().__init__()
        self._drag_offset: QPoint | None = None
        self._active_mode = "idle"
        self._badge_state = "idle"
        self._hovered = False
        self._pinned_open = False
        self._idle_tuck = idle_tuck
        self._startup_peek = True
        self._hold_after_voice = False
        self._hud_active = False
        self._media_active = False
        self._media_peek = False
        self._media_last_title = ""
        self._media_dismissed_title = ""
        self._custom_pos = pos is not None
        self._notch_shape = "notch"
        self._notch_color = "#000000"
        self._eye_color = "#FFFFFF"
        self._song_bar_style = "wave"
        self._in_bar_style = "bars"
        self._behind_music = "album"
        self._tp_words: list[str] = []
        self._tp_index = 0
        self._tp_playing = False
        self._tp_wpm = 140
        self._prompt_history: list[str] = []
        self._prompt_hist_idx = -1
        self._reply_hide_pending = False
        self._focus_secs = 0
        self._focus_total_secs = 1500
        self._focus_label = "Focus time"
        self._focus_running = False
        self._sw_secs = 0
        self._sw_running = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setWindowOpacity(opacity)

        # Single internal content wrapper so OS window bounds never jerk during 60fps morphs
        self.content_wrap = QWidget(self)
        self._content_fx = QGraphicsOpacityEffect(self.content_wrap)
        self._content_fx.setOpacity(1.0)
        self.content_wrap.setGraphicsEffect(self._content_fx)

        # Leave horizontal room for concave top ears when docked
        root = QVBoxLayout(self.content_wrap)
        root.setContentsMargins(self._EAR + 14, 8, self._EAR + 14, 12)
        root.setSpacing(8)

        self._cur_w = 136.0
        self._cur_h = 46.0
        self._start_w = 136.0
        self._start_h = 46.0
        self._target_w = 136.0
        self._target_h = 46.0
        self._anim_progress = 1.0
        self._expanding = False
        self._fade_content = False
        self._closing_to_slim = False
        self._morph_timer = QTimer(self)
        self._morph_timer.timeout.connect(self._on_morph_tick)

        # --- Compact / Tucked Resting Pill Row (eyes, now-playing mini, or Windows HUD) ---
        self.tucked_bar = QWidget()
        tb_row = QHBoxLayout(self.tucked_bar)
        tb_row.setContentsMargins(6, 0, 6, 0)
        tb_row.setSpacing(10)
        self.tucked_art = SunsetArtTile(24)
        self.tucked_art.setVisible(False)
        tb_row.addWidget(self.tucked_art)
        self.tucked_eyes = NovaCoreWidget(framed=False)
        tb_row.addWidget(self.tucked_eyes)
        self.tucked_status = QLabel("Nova is ready")
        self.tucked_status.setStyleSheet("color: #60A5FA; font-size: 12px; font-weight: 500; background: transparent;")
        self.tucked_status.setVisible(False)
        tb_row.addWidget(self.tucked_status)
        self.tucked_wave = MiniWaveWidget()
        self.tucked_wave.setVisible(False)
        tb_row.addWidget(self.tucked_wave)
        self.hud_strip = HudStripWidget()
        self.hud_strip.setVisible(False)
        tb_row.addWidget(self.hud_strip)
        root.addWidget(self.tucked_bar, alignment=Qt.AlignmentFlag.AlignHCenter)

        # --- Expanded Notch Header Row (matches screenshots 9, 10, 11, 13) ---
        self.header_bar = QWidget()
        self.header_bar.setVisible(False)
        hb_l = QHBoxLayout(self.header_bar)
        hb_l.setContentsMargins(0, 0, 0, 2)
        hb_l.setSpacing(6)

        self._buttons: dict[str, NotchIconButton] = {}
        for mode_id, tip in (
            ("command", "Ask / Command (Ctrl+Alt+Space)"),
            ("dictate", "Dictate (Ctrl+Alt+D)"),
            ("write", "AI Write (Ctrl+Alt+W)"),
        ):
            btn = NotchIconButton(mode_id, tip, size=28, circled=True)
            btn.clicked.connect(lambda _=False, m=mode_id: self.mode_requested.emit(m))
            self._buttons[mode_id] = btn
            hb_l.addWidget(btn)

        hb_l.addStretch(1)

        self.clock_lbl = QLabel(self._now_str())
        self.clock_lbl.setStyleSheet("color: #71717A; font-size: 10.5px; background: transparent;")
        hb_l.addWidget(self.clock_lbl)

        for kind, tip, slot in (
            ("type", "Type Command (Ctrl+Alt+K)", self.toggle_text_bar),
            ("dashboard", "HeyNova Hub", self.dashboard_requested.emit),
            ("settings", "Preferences", self.settings_requested.emit),
            ("menu", "Menu & Look Customizer (or Right-Click)", lambda: self._open_menu_panel(page=0)),
        ):
            ub = NotchIconButton(kind, tip, size=24, circled=False)
            ub.clicked.connect(slot)
            hb_l.addWidget(ub)

        root.addWidget(self.header_bar)

        # --- Expanded Default Hero Card ---
        self.home_card = QWidget()
        self.home_card.setVisible(False)
        self.home_card.setMinimumWidth(420)
        hc_outer = QVBoxLayout(self.home_card)
        hc_outer.setContentsMargins(2, 2, 2, 2)
        hc_outer.setSpacing(7)

        hc_l = QHBoxLayout()
        hc_l.setContentsMargins(0, 2, 0, 2)
        hc_l.setSpacing(14)
        self.hero_eyes = NovaCoreWidget(framed=True)
        hc_l.addWidget(self.hero_eyes)
        h_txt = QVBoxLayout()
        h_txt.setSpacing(2)
        h_top = QHBoxLayout()
        h_top.setSpacing(8)
        self.hero_title = QLabel("HeyNova")
        self.hero_title.setStyleSheet("color: #FFFFFF; font-size: 13.5px; font-weight: 700; background: transparent;")
        self.hero_badge = QLabel("READY")
        self.hero_badge.setStyleSheet(
            "color: #34D399; background-color: rgba(52, 211, 153, 28); "
            "border: 1px solid rgba(52, 211, 153, 70); border-radius: 7px; "
            "padding: 1px 6px; font-size: 9px; font-weight: 700;"
        )
        h_top.addWidget(self.hero_title)
        h_top.addWidget(self.hero_badge)
        h_top.addStretch()
        self.hero_sub = QLabel('Click a mode, press Ctrl+Alt+Space, or say "Hey Nova".')
        self.hero_sub.setStyleSheet("color: #A1A1AA; font-size: 11px; background: transparent;")
        h_txt.addLayout(h_top)
        h_txt.addWidget(self.hero_sub)
        hc_l.addLayout(h_txt, stretch=1)
        hc_outer.addLayout(hc_l)

        self.quick_chips_row = QWidget()
        qcr = QHBoxLayout(self.quick_chips_row)
        qcr.setContentsMargins(0, 0, 0, 0)
        qcr.setSpacing(6)
        chip_css = (
            "QPushButton { background-color: rgba(255, 255, 255, 14); color: #E4E4E7; "
            "border: 1px solid rgba(255, 255, 255, 24); border-radius: 10px; "
            "padding: 4px 9px; font-size: 10.5px; font-weight: 500; } "
            "QPushButton:hover { background-color: rgba(255, 255, 255, 30); color: #FFFFFF; }"
        )
        for chip_lbl, prompt_cmd in (
            ("⚡ Ask / Type", ""),
            ("📊 Make Slides", "Make a 5 slide PowerPoint on AI trends on Desktop"),
            ("🎵 Focus Rain", "Play rain sounds"),
            ("💻 PC Specs", "Check my PC hardware specs"),
        ):
            cb = QPushButton(chip_lbl)
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            cb.setStyleSheet(chip_css)
            if prompt_cmd:
                cb.clicked.connect(lambda _=False, p_cmd=prompt_cmd: self.text_command_submitted.emit(p_cmd))
            else:
                cb.clicked.connect(self.toggle_text_bar)
            qcr.addWidget(cb)
        qcr.addStretch()
        hc_outer.addWidget(self.quick_chips_row)
        root.addWidget(self.home_card)

        inner_card_css = (
            "QFrame { background-color: rgba(255, 255, 255, 12); "
            "border: 1px solid rgba(255, 255, 255, 20); border-radius: 15px; }"
        )

        # --- Inline Spotlight Type Bar ---
        self.text_bar_card = QFrame()
        self.text_bar_card.setMinimumWidth(420)
        self.text_bar_card.setVisible(False)
        self.text_bar_card.setStyleSheet(inner_card_css)
        tb_l = QHBoxLayout(self.text_bar_card)
        tb_l.setContentsMargins(10, 7, 8, 7)
        tb_l.setSpacing(8)
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Ask HeyNova anything (↑/↓ history • Enter send • Esc close)...")
        self.text_input.setStyleSheet(
            "QLineEdit { background: transparent; color: #FFFFFF; border: none; font-size: 12.5px; }"
        )
        self.text_input.returnPressed.connect(self._submit_text_bar)
        self.text_input.installEventFilter(self)
        tb_send = QPushButton("Ask")
        tb_send.setCursor(Qt.CursorShape.PointingHandCursor)
        tb_send.clicked.connect(self._submit_text_bar)
        tb_send.setStyleSheet(
            "QPushButton { background: #FFFFFF; color: #09090B; border: none; "
            "border-radius: 10px; padding: 5px 13px; font-size: 11px; font-weight: 700; } "
            "QPushButton:hover { background: #E4E4E7; }"
        )
        tb_l.addWidget(self.text_input, stretch=1)
        tb_l.addWidget(tb_send)
        root.addWidget(self.text_bar_card)

        # --- Reply Drawer ---
        self.drawer = QFrame()
        self.drawer.setMinimumWidth(420)
        self.drawer.setMaximumWidth(450)
        self.drawer.setVisible(False)
        self.drawer.setStyleSheet(inner_card_css)
        dl = QVBoxLayout(self.drawer)
        dl.setContentsMargins(12, 9, 10, 10)
        dl.setSpacing(5)
        d_hdr = QHBoxLayout()
        d_tag = QLabel("HEYNOVA")
        d_tag.setStyleSheet("color: #34D399; font-size: 9.5px; font-weight: 700; background: transparent;")
        d_hdr.addWidget(d_tag)
        d_hdr.addStretch()
        self.copy_reply_btn = QPushButton("Copy")
        self.copy_reply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_reply_btn.clicked.connect(self._copy_reply)
        self.copy_reply_btn.setStyleSheet(
            "QPushButton { background: rgba(255, 255, 255, 18); color: #E4E4E7; border: none; "
            "border-radius: 8px; padding: 2px 8px; font-size: 10px; } "
            "QPushButton:hover { background: rgba(255, 255, 255, 34); }"
        )
        close_btn = QPushButton("✕")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide_reply)
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #71717A; border: none; padding: 2px 5px; font-size: 11px; } "
            "QPushButton:hover { color: #FFFFFF; }"
        )
        d_hdr.addWidget(self.copy_reply_btn)
        d_hdr.addWidget(close_btn)
        dl.addLayout(d_hdr)
        self.reply_card = QLabel("")
        self.reply_card.setTextFormat(Qt.TextFormat.PlainText)
        self.reply_card.setWordWrap(True)
        self.reply_card.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.reply_card.setStyleSheet("color: #F4F4F5; font-size: 12.5px; background: transparent;")
        dl.addWidget(self.reply_card)
        root.addWidget(self.drawer)

        # --- Music + Synced Lyrics Card (matching Setup slide: "Music, with lyrics") ---
        self.media_card = QFrame()
        self.media_card.setMinimumWidth(420)
        self.media_card.setMaximumWidth(455)
        self.media_card.setVisible(False)
        self.media_card.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
            "stop:0 rgba(130, 50, 40, 210), stop:0.55 rgba(30, 24, 30, 232), stop:1 rgba(16, 16, 20, 244)); "
            "border: 1px solid rgba(255, 255, 255, 18); border-radius: 16px; }"
        )
        ml = QVBoxLayout(self.media_card)
        ml.setContentsMargins(12, 10, 12, 10)
        ml.setSpacing(7)
        m_top = QHBoxLayout()
        m_top.setSpacing(10)
        m_top.addWidget(SunsetArtTile(38))
        m_info = QVBoxLayout()
        m_info.setSpacing(1)
        self.media_title_lbl = QLabel("Nothing playing")
        self.media_title_lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 700; background: transparent;")
        self.media_artist_lbl = QLabel("")
        self.media_artist_lbl.setStyleSheet("color: #CBD5E1; font-size: 10.5px; background: transparent;")
        m_info.addWidget(self.media_title_lbl)
        m_info.addWidget(self.media_artist_lbl)
        m_top.addLayout(m_info, stretch=1)
        for action_id, tip in (
            ("prev", "Previous Track"),
            ("play_pause", "Play / Pause"),
            ("stop", "Stop"),
            ("next", "Next Track"),
        ):
            mb = NotchIconButton(action_id, tip, size=24, circled=False)
            mb.clicked.connect(lambda _=False, a=action_id: self.media_action_requested.emit(a))
            m_top.addWidget(mb)
        m_close = QPushButton("✕")
        m_close.setFixedSize(20, 20)
        m_close.clicked.connect(self._dismiss_media)
        m_close.setStyleSheet("QPushButton { background: transparent; color: #A1A1AA; border: none; font-size: 10px; }")
        m_top.addWidget(m_close)
        ml.addLayout(m_top)

        self.media_prog = MediaProgressWidget()
        ml.addWidget(self.media_prog)

        self.lyrics_box = QWidget()
        self.lyrics_box.setVisible(False)
        lbl_col = QVBoxLayout(self.lyrics_box)
        lbl_col.setContentsMargins(0, 2, 0, 0)
        lbl_col.setSpacing(1)
        self.lyric_prev_lbl = QLabel("")
        self.lyric_prev_lbl.setStyleSheet("color: #94A3B8; font-size: 10.5px; background: transparent;")
        self.lyric_curr_lbl = QLabel("")
        self.lyric_curr_lbl.setWordWrap(True)
        self.lyric_curr_lbl.setStyleSheet("color: #FFFFFF; font-size: 12px; font-weight: 600; background: transparent;")
        self.lyric_next_lbl = QLabel("")
        self.lyric_next_lbl.setStyleSheet("color: #94A3B8; font-size: 10.5px; background: transparent;")
        for ll in (self.lyric_prev_lbl, self.lyric_curr_lbl, self.lyric_next_lbl):
            lbl_col.addWidget(ll)
        ml.addWidget(self.lyrics_box)
        root.addWidget(self.media_card)

        # --- Focus Timer Card (matching screenshot 10) ---
        self.focus_card = QFrame()
        self.focus_card.setMinimumWidth(420)
        self.focus_card.setVisible(False)
        self.focus_card.setStyleSheet("QFrame { background: transparent; border: none; }")
        fl = QHBoxLayout(self.focus_card)
        fl.setContentsMargins(2, 4, 2, 4)
        fl.setSpacing(12)
        self.focus_eyes = NovaCoreWidget(framed=True)
        fl.addWidget(self.focus_eyes)
        self.focus_ring = FocusRingWidget()
        fl.addWidget(self.focus_ring)
        f_txt_col = QVBoxLayout()
        f_txt_col.setSpacing(0)
        self.focus_lbl = QLabel("25:00")
        self.focus_lbl.setStyleSheet("color: #FFFFFF; font-size: 20px; font-weight: 700; background: transparent;")
        self.focus_sub_lbl = QLabel("Focus time")
        self.focus_sub_lbl.setStyleSheet("color: #8E8E93; font-size: 10.5px; background: transparent;")
        f_txt_col.addWidget(self.focus_lbl)
        f_txt_col.addWidget(self.focus_sub_lbl)
        fl.addLayout(f_txt_col, stretch=1)
        self.focus_pause_btn = QPushButton("Pause")
        self.focus_pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.focus_pause_btn.clicked.connect(self._toggle_focus_pause)
        self.focus_pause_btn.setStyleSheet(
            "QPushButton { background: #1C1C22; color: #FFFFFF; border: none; "
            "border-radius: 14px; padding: 6px 14px; font-size: 11.5px; font-weight: 600; }"
        )
        f_stop_btn = QPushButton("■")
        f_stop_btn.setFixedSize(38, 28)
        f_stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        f_stop_btn.clicked.connect(self.stop_focus_timer)
        f_stop_btn.setStyleSheet(
            "QPushButton { background: #EF4444; color: #FFFFFF; border: none; border-radius: 14px; font-size: 11px; }"
        )
        fl.addWidget(self.focus_pause_btn)
        fl.addWidget(f_stop_btn)
        root.addWidget(self.focus_card)
        self._focus_timer = QTimer(self)
        self._focus_timer.timeout.connect(self._tick_focus)

        # --- Stopwatch Section ---
        self.sw_card = QFrame()
        self.sw_card.setMinimumWidth(420)
        self.sw_card.setVisible(False)
        self.sw_card.setStyleSheet(inner_card_css)
        swl = QHBoxLayout(self.sw_card)
        swl.setContentsMargins(12, 7, 10, 7)
        swl.setSpacing(8)
        self.sw_lbl = QLabel("⏱ Stopwatch • 00:00")
        self.sw_lbl.setStyleSheet("color: #FFFFFF; font-size: 12.5px; font-weight: 600; background: transparent;")
        swl.addWidget(self.sw_lbl, stretch=1)
        self.sw_pause_btn = QPushButton("Pause")
        sw_reset_btn = QPushButton("↺")
        sw_stop_btn = QPushButton("✕")
        for sb in (self.sw_pause_btn, sw_reset_btn, sw_stop_btn):
            sb.setCursor(Qt.CursorShape.PointingHandCursor)
            sb.setStyleSheet(
                "QPushButton { background: rgba(255, 255, 255, 20); color: #FFFFFF; border: none; "
                "border-radius: 9px; padding: 3px 9px; font-size: 10.5px; }"
            )
        self.sw_pause_btn.clicked.connect(self._toggle_sw_pause)
        sw_reset_btn.clicked.connect(self._reset_sw)
        sw_stop_btn.clicked.connect(self.stop_stopwatch)
        swl.addWidget(self.sw_pause_btn)
        swl.addWidget(sw_reset_btn)
        swl.addWidget(sw_stop_btn)
        root.addWidget(self.sw_card)
        self._sw_timer = QTimer(self)
        self._sw_timer.timeout.connect(self._tick_sw)

        # --- Teleprompter Section ---
        self.tp_card = QFrame()
        self.tp_card.setMinimumWidth(420)
        self.tp_card.setMaximumWidth(450)
        self.tp_card.setVisible(False)
        self.tp_card.setStyleSheet(inner_card_css)
        tpl = QVBoxLayout(self.tp_card)
        tpl.setContentsMargins(12, 9, 12, 10)
        tpl.setSpacing(6)
        tp_hdr = QHBoxLayout()
        tp_tag = QLabel("TELEPROMPTER • PRIVATE")
        tp_tag.setStyleSheet("color: #A78BFA; font-size: 9.5px; font-weight: 700; background: transparent;")
        tp_hdr.addWidget(tp_tag)
        tp_hdr.addStretch()
        self.tp_play_btn = QPushButton("Pause")
        self.tp_speed_lbl = QLabel("140 WPM")
        self.tp_speed_lbl.setStyleSheet("color: #A1A1AA; font-size: 10px; background: transparent;")
        tp_slower = QPushButton("-")
        tp_faster = QPushButton("+")
        tp_reset = QPushButton("↺")
        tp_close = QPushButton("✕")
        for b in (self.tp_play_btn, tp_slower, tp_faster, tp_reset, tp_close):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton { background: rgba(255, 255, 255, 18); color: #FFFFFF; border: none; "
                "border-radius: 8px; padding: 2px 7px; font-size: 10.5px; }"
            )
        self.tp_play_btn.clicked.connect(self._tp_toggle)
        tp_slower.clicked.connect(lambda: self._tp_change_speed(-20))
        tp_faster.clicked.connect(lambda: self._tp_change_speed(20))
        tp_reset.clicked.connect(self._tp_reset)
        tp_close.clicked.connect(self.stop_teleprompter)
        tp_hdr.addWidget(self.tp_play_btn)
        tp_hdr.addWidget(tp_slower)
        tp_hdr.addWidget(self.tp_speed_lbl)
        tp_hdr.addWidget(tp_faster)
        tp_hdr.addWidget(tp_reset)
        tp_hdr.addWidget(tp_close)
        tpl.addLayout(tp_hdr)
        self.tp_text_lbl = QLabel("")
        self.tp_text_lbl.setWordWrap(True)
        self.tp_text_lbl.setStyleSheet("color: #FFFFFF; font-size: 13.5px; font-weight: 500; background: transparent;")
        tpl.addWidget(self.tp_text_lbl)
        root.addWidget(self.tp_card)
        self._tp_timer = QTimer(self)
        self._tp_timer.timeout.connect(self._tp_advance)

        # --- Right-Click In-Notch Menu & Look Customizer (Nixi style) ---
        self.menu_panel = NotchLookMenuPanel()
        self.menu_panel.setVisible(False)
        self.menu_panel.look_changed.connect(self._on_look_changed)
        self.menu_panel.action_triggered.connect(self._on_menu_action)
        self.menu_panel.closed.connect(self._close_menu_panel)
        root.addWidget(self.menu_panel)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(lambda: self.clock_lbl.setText(self._now_str()))
        self._clock_timer.start(30000)

        self._hide_card_timer = QTimer(self)
        self._hide_card_timer.setSingleShot(True)
        self._hide_card_timer.timeout.connect(self.hide_reply)

        self._leave_timer = QTimer(self)
        self._leave_timer.setSingleShot(True)
        self._leave_timer.timeout.connect(self._on_leave_timeout)

        self._outside_ticks = 0
        self._hover_watch_timer = QTimer(self)
        self._hover_watch_timer.timeout.connect(self._check_hover_bounds)

        self._hud_timer = QTimer(self)
        self._hud_timer.setSingleShot(True)
        self._hud_timer.timeout.connect(self._hide_hud)

        self._media_peek_timer = QTimer(self)
        self._media_peek_timer.setSingleShot(True)
        self._media_peek_timer.timeout.connect(self._end_media_peek)

        self._startup_peek_timer = QTimer(self)
        self._startup_peek_timer.setSingleShot(True)
        self._startup_peek_timer.timeout.connect(self._end_startup_peek)
        if self._idle_tuck:
            self._startup_peek_timer.start(2800)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._end_post_talk_hold)

        self.apply_look(look or {})
        self._sync_notch_layout(animate=False)
        if pos is not None:
            self.move(pos[0], pos[1])
        else:
            self.center_top()

    def apply_look(self, look: dict[str, str]) -> None:
        self._notch_shape = str(look.get("notch_shape") or self._notch_shape)
        self._notch_color = str(look.get("notch_color") or self._notch_color)
        self._eye_color = str(look.get("eye_color") or self._eye_color)
        self._song_bar_style = str(look.get("song_bar_style") or self._song_bar_style)
        self._in_bar_style = str(look.get("in_bar_style") or self._in_bar_style)
        self._behind_music = str(look.get("behind_music") or self._behind_music)

        for badge in (self.tucked_eyes, self.hero_eyes, self.focus_eyes, self.menu_panel.eyes):
            badge.set_eye_color(self._eye_color)
        self.media_prog.set_bar_style(self._song_bar_style)
        self.tucked_wave.set_bar_style(self._in_bar_style)
        if self._behind_music == "plain":
            self.media_card.setStyleSheet(
                "QFrame { background: rgba(255, 255, 255, 10); border: 1px solid rgba(255, 255, 255, 18); border-radius: 16px; }"
            )
        else:
            self.media_card.setStyleSheet(
                "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                "stop:0 rgba(130, 50, 40, 210), stop:0.55 rgba(30, 24, 30, 232), stop:1 rgba(16, 16, 20, 244)); "
                "border: 1px solid rgba(255, 255, 255, 18); border-radius: 16px; }"
            )
        self.menu_panel.set_look_state(
            {
                "notch_shape": self._notch_shape,
                "notch_color": self._notch_color,
                "eye_color": self._eye_color,
                "song_bar_style": self._song_bar_style,
                "in_bar_style": self._in_bar_style,
                "behind_music": self._behind_music,
            }
        )
        self._sync_notch_layout(animate=False)
        self.update()

    def _on_look_changed(self, look: dict[str, str]) -> None:
        self.apply_look(look)
        self.look_changed.emit(look)

    def _open_menu_panel(self, page: int = 0) -> None:
        self.menu_panel.show_page(page)
        self.menu_panel.setVisible(True)
        self._sync_notch_layout(animate=True)

    def _close_menu_panel(self) -> None:
        if self.menu_panel.isVisible():
            self.menu_panel.setVisible(False)
            self._sync_notch_layout(animate=True)

    def _on_menu_action(self, action_id: str) -> None:
        self._close_menu_panel()
        if action_id == "new_chat":
            self.new_chat_requested.emit()
        elif action_id == "teleprompter":
            self.teleprompter_requested.emit()
        elif action_id == "history":
            self.history_requested.emit()
        elif action_id == "capabilities":
            self.capabilities_requested.emit()
        elif action_id == "sites":
            self.sites_requested.emit()
        elif action_id == "apps":
            self.apps_requested.emit()
        elif action_id == "guide":
            self.guide_requested.emit()
        elif action_id == "privacy":
            self.privacy_requested.emit()
        elif action_id == "report":
            self.report_requested.emit()
        elif action_id == "dashboard":
            self.dashboard_requested.emit()
        elif action_id == "settings":
            self.settings_requested.emit()
        elif action_id == "check":
            self.system_check_requested.emit()
        elif action_id == "exit":
            self.exit_requested.emit()

    def _end_startup_peek(self) -> None:
        self._startup_peek = False
        self.tucked_eyes.set_state(self._badge_state)
        self._sync_notch_layout(animate=True)

    def _end_post_talk_hold(self) -> None:
        self._hold_after_voice = False
        self._sync_notch_layout(animate=True)

    def _end_media_peek(self) -> None:
        self._media_peek = False
        self._sync_notch_layout(animate=True)

    def set_idle_tuck(self, enabled: bool) -> None:
        self._idle_tuck = bool(enabled)
        self._startup_peek = False
        self._sync_notch_layout(animate=True)

    def _now_str(self) -> str:
        return dt.datetime.now().strftime("%a %d %b %H:%M")

    def _any_card_open(self) -> bool:
        return any(
            w.isVisible()
            for w in (
                self.text_bar_card,
                self.drawer,
                self.media_card,
                self.focus_card,
                self.sw_card,
                self.tp_card,
                self.menu_panel,
            )
        )

    def _ensure_topmost(self) -> None:
        try:
            # HWND_TOPMOST = -1, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            ctypes.windll.user32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010)
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._ensure_topmost()

    def _apply_window_geometry(self, w: int, h: int) -> None:
        w = max(84, int(w))
        h = max(12, int(h))
        scr = self.screen() or QApplication.primaryScreen()
        if not self._custom_pos and scr is not None:
            sg = scr.geometry()
            x = sg.x() + (sg.width() - w) // 2
            y = sg.y()
        else:
            # Keep horizontal center steady when expanding/collapsing detached pill
            old_w = self.width() if self.width() > 0 else w
            cx = self.x() + old_w / 2.0
            x = int(round(cx - w / 2.0))
            y = self.y()
            if scr is not None:
                sr = scr.availableGeometry()
                x = max(sr.left(), min(sr.right() - w + 1, x))
        self.setGeometry(x, y, w, h)
        self._ensure_topmost()

    def _mouse_in_notch(self) -> bool:
        local = self.mapFromGlobal(QCursor.pos())
        cx = self.width() / 2.0
        pad_x = 6.0 if not self._hovered else 2.0
        half_w = max(52.0, self._cur_w / 2.0 + pad_x)
        max_y = max(14.0, self._cur_h + (4.0 if not self._hovered else 1.0))
        return (cx - half_w) <= local.x() <= (cx + half_w) and -1 <= local.y() <= max_y

    def _set_hovered(self, hovered: bool) -> None:
        if self._hovered == hovered:
            return
        self._hovered = hovered
        self._outside_ticks = 0
        if hovered:
            self._leave_timer.stop()
            if self.drawer.isVisible() and self._hide_card_timer.isActive():
                self._hide_card_timer.stop()
                self._reply_hide_pending = True
            if not self._hover_watch_timer.isActive():
                self._hover_watch_timer.start(35)
        else:
            self._hover_watch_timer.stop()
            if self.drawer.isVisible() and self._reply_hide_pending:
                self._reply_hide_pending = False
                self._hide_card_timer.start(3500)
            for badge in (self.hero_eyes, self.focus_eyes, self.tucked_eyes):
                badge.set_look(0.0, 0.0)
        self._sync_notch_layout(animate=True)

    def _check_hover_bounds(self) -> None:
        if not self._hovered:
            self._hover_watch_timer.stop()
            return
        # Track cursor direction smoothly with hero/focus eyes while expanded
        gpos = QCursor.pos()
        for badge in (self.hero_eyes, self.focus_eyes):
            if badge.isVisible():
                center = badge.mapToGlobal(QPoint(badge.width() // 2, badge.height() // 2))
                dx = max(-1.0, min(1.0, (gpos.x() - center.x()) / 120.0)) * 4.5
                dy = max(-1.0, min(1.0, (gpos.y() - center.y()) / 70.0)) * 2.8
                badge.set_look(dx, dy)
        if self.text_input.hasFocus() or self.menu_panel.isVisible():
            self._outside_ticks = 0
            return
        if self._mouse_in_notch():
            self._outside_ticks = 0
        else:
            self._outside_ticks += 1
            if self._outside_ticks >= 12:
                self._set_hovered(False)

    def _is_slim_line_idle(self) -> bool:
        return (
            self._idle_tuck
            and not self._startup_peek
            and not self._hold_after_voice
            and not self._hovered
            and not self._pinned_open
            and not self._custom_pos
            and self._badge_state == "idle"
            and not self._hud_active
            and not self._media_active
            and not self._any_card_open()
        )

    def _sync_notch_layout(self, animate: bool = True) -> None:
        # Show full media card when hovered or during track-change peek; compact Now Playing otherwise
        show_media_card = self._media_active and (self._hovered or self._media_peek)
        if self.media_card.isVisible() != show_media_card:
            self.media_card.setVisible(show_media_card)

        cards_open = self._any_card_open()
        expanded = self._hovered or self._pinned_open or cards_open
        slim_line = (not expanded) and self._is_slim_line_idle()

        if expanded:
            self.tucked_bar.setVisible(False)
            show_top_chrome = not self.menu_panel.isVisible()
            self.header_bar.setVisible(show_top_chrome)
            self.home_card.setVisible(show_top_chrome and not cards_open)
            self.tucked_wave.set_running(False)
        else:
            self.header_bar.setVisible(False)
            self.home_card.setVisible(False)
            if slim_line:
                self.tucked_bar.setVisible(False)
                self.tucked_wave.set_running(False)
            else:
                self.tucked_bar.setVisible(True)
                if self._hud_active:
                    self.hud_strip.setVisible(True)
                    self.tucked_eyes.setVisible(False)
                    self.tucked_status.setVisible(False)
                    self.tucked_art.setVisible(False)
                    self.tucked_wave.setVisible(False)
                    self.tucked_wave.set_running(False)
                else:
                    self.hud_strip.setVisible(False)
                    self.tucked_eyes.setVisible(True)
                    show_ready = self._startup_peek and not self._media_active and self._badge_state == "idle"
                    if show_ready:
                        self.tucked_eyes.set_state("ready")
                        self.tucked_status.setText("Nova is ready")
                    self.tucked_status.setVisible(show_ready)
                    show_mini_media = self._media_active and self._badge_state == "idle"
                    self.tucked_art.setVisible(show_mini_media)
                    show_bar = (show_mini_media or show_ready) and self._in_bar_style != "off"
                    self.tucked_wave.setVisible(show_bar)
                    self.tucked_wave.set_running(show_mini_media)

        if slim_line:
            tw, th = 104, 12
        else:
            lay = self.content_wrap.layout()
            lay.invalidate()
            lay.activate()
            sh = self.content_wrap.sizeHint()
            tw = max(108, sh.width())
            th = max(42, sh.height())

        if self._morph_timer.isActive() and abs(tw - self._target_w) < 2.0 and abs(th - self._target_h) < 2.0:
            cx_off = max(0, (self.width() - tw) // 2)
            self.content_wrap.setGeometry(cx_off, 0, tw, th)
            return

        if not animate or (abs(tw - self._cur_w) < 2.0 and abs(th - self._cur_h) < 2.0):
            self._morph_timer.stop()
            self._cur_w, self._cur_h = float(tw), float(th)
            self._target_w, self._target_h = float(tw), float(th)
            self._anim_progress = 1.0
            self._content_fx.setOpacity(1.0)
            self._apply_window_geometry(tw, th)
            self.content_wrap.setGeometry(0, 0, tw, th)
            self.update()
            return

        self._start_w, self._start_h = self._cur_w, self._cur_h
        self._target_w, self._target_h = float(tw), float(th)
        self._anim_progress = 0.0
        self._expanding = (tw * th) >= (self._cur_w * self._cur_h)
        self._fade_content = abs(tw - self._cur_w) >= 24.0 and self._expanding
        self._closing_to_slim = slim_line and not self._expanding

        fw = int(math.ceil(max(self.width(), self._start_w, self._target_w)))
        fh = int(math.ceil(max(self.height(), self._start_h, self._target_h)))
        if fw != self.width() or fh != self.height():
            self._apply_window_geometry(fw, fh)

        cx_off = max(0, (self.width() - tw) // 2)
        self.content_wrap.setGeometry(cx_off, 0, tw, th)
        self._content_fx.setOpacity(0.0 if self._fade_content else 1.0)

        if not self._morph_timer.isActive():
            self._morph_timer.start(15)
        self.update()

    def _on_morph_tick(self) -> None:
        step = 0.068 if self._expanding else 0.075
        self._anim_progress = min(1.0, self._anim_progress + step)
        # Smooth Apple-style cubic deceleration (zero overshoot clipping)
        e = 1.0 - (1.0 - self._anim_progress) ** 3
        self._cur_w = self._start_w + (self._target_w - self._start_w) * e
        self._cur_h = self._start_h + (self._target_h - self._start_h) * e

        if self._fade_content:
            alpha = max(0.0, min(1.0, (self._anim_progress - 0.22) / 0.60))
            self._content_fx.setOpacity(alpha)
        else:
            self._content_fx.setOpacity(1.0)

        if self._anim_progress >= 1.0:
            self._morph_timer.stop()
            self._closing_to_slim = False
            tw, th = int(round(self._target_w)), int(round(self._target_h))
            self._cur_w, self._cur_h = float(tw), float(th)
            self._content_fx.setOpacity(1.0)
            self._apply_window_geometry(tw, th)
            self.content_wrap.setGeometry(0, 0, tw, th)
        self.update()

    def paintEvent(self, event) -> None:
        """Paint pure-black concave-ear MacBook notch centered inside the animation canvas."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx = w / 2.0
        nw = max(48.0, min(w, self._cur_w))
        nh = max(12.0, min(h, self._cur_h))

        p.setPen(Qt.PenStyle.NoPen)
        base_col = QColor(self._notch_color)
        surf_grad = QLinearGradient(0, 0, 0, nh)
        surf_grad.setColorAt(
            0.0,
            QColor(
                min(255, base_col.red() + 14),
                min(255, base_col.green() + 14),
                min(255, base_col.blue() + 18),
            ),
        )
        surf_grad.setColorAt(0.45, base_col)
        surf_grad.setColorAt(1.0, base_col)
        p.setBrush(surf_grad)
        rim_pen = {
            "listening": QPen(QColor(249, 115, 22, 165), 1.35),
            "thinking": QPen(QColor(167, 139, 250, 165), 1.35),
            "speaking": QPen(QColor(56, 189, 248, 155), 1.35),
        }.get(self._badge_state, QPen(QColor(255, 255, 255, 32 if self._hovered or self._pinned_open or self.menu_panel.isVisible() else 0), 1.05))

        if self._custom_pos or self._notch_shape == "island":
            pill_l = cx - nw / 2.0 + 4.0
            pill_w = max(20.0, nw - 8.0)
            y_top = 2.0 if nh <= 16.0 else (6.0 if (not self._custom_pos and self._notch_shape == "island") else 2.0)
            pill_h = max(4.0, nh - y_top - 2.0) if nh <= 16.0 else max(16.0, nh - y_top - 4.0)
            rad_p = min(22.0, pill_h / 2.0)
            p.setPen(rim_pen if rim_pen.color().alpha() > 0 else Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(pill_l, y_top, pill_w, pill_h), rad_p, rad_p)
        else:
            # Top-docked MacBook notch (scales down gracefully to a thin top line when idle)
            bottom = max(7.0, nh - 3.5)
            ear = min(float(self._EAR), max(3.0, bottom * 0.45))
            outer_l = cx - nw / 2.0
            outer_r = cx + nw / 2.0
            left = outer_l + ear
            right = outer_r - ear
            rad = min(22.0, max(2.0, bottom - ear))

            path = QPainterPath()
            path.moveTo(outer_l, 0)
            path.lineTo(outer_r, 0)
            path.quadTo(right, 0, right, ear)
            path.lineTo(right, bottom - rad)
            path.quadTo(right, bottom, right - rad, bottom)
            path.lineTo(left + rad, bottom)
            path.quadTo(left, bottom, left, bottom - rad)
            path.lineTo(left, ear)
            path.quadTo(left, 0, outer_l, 0)
            path.closeSubpath()
            p.setPen(rim_pen if rim_pen.color().alpha() > 0 else Qt.PenStyle.NoPen)
            p.drawPath(path)

            if bottom <= 11.0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 92))
                p.drawRoundedRect(QRectF(cx - 12.0, 2.5, 24.0, 2.2), 1.1, 1.1)

        # Smooth eyes closing when Nova tucks into slim idle bar, or opening softly on expand
        if self._closing_to_slim and self._anim_progress < 0.92 and nh > 13.0:
            close_amt = min(1.0, self._anim_progress / 0.55)
            fade = max(0.0, 1.0 - max(0.0, self._anim_progress - 0.38) / 0.45)
            ey = min(20.0, nh * 0.48)
            ec = QColor(self._eye_color)
            _paint_eye_lid(p, cx - 10.4, ey, 7.2, 12.0, close_amt, ec, alpha_scale=fade)
            _paint_eye_lid(p, cx + 10.4, ey, 7.2, 12.0, close_amt, ec, alpha_scale=fade)
        elif self._anim_progress < 0.34 and self._fade_content and nh > 24.0:
            open_t = min(1.0, self._anim_progress / 0.34)
            fade = max(0.0, 1.0 - open_t)
            ey = min(19.0, nh * 0.44)
            ec = QColor(self._eye_color)
            _paint_eye_lid(p, cx - 10.4, ey, 7.2, 12.0, 1.0 - open_t, ec, alpha_scale=fade)
            _paint_eye_lid(p, cx + 10.4, ey, 7.2, 12.0, 1.0 - open_t, ec, alpha_scale=fade)

    def enterEvent(self, event) -> None:
        self._leave_timer.stop()
        if not self._hovered and self._mouse_in_notch():
            self._set_hovered(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._leave_timer.start(450)
        super().leaveEvent(event)

    def _on_leave_timeout(self) -> None:
        if not self._mouse_in_notch() and not self.text_input.hasFocus() and not self.menu_panel.isVisible():
            self._set_hovered(False)

    def _copy_reply(self) -> None:
        QApplication.clipboard().setText(self.reply_card.text())
        self.copy_reply_btn.setText("Copied ✓")
        QTimer.singleShot(1500, self.copy_reply_btn, lambda: self.copy_reply_btn.setText("Copy"))

    def _fade_in_widget(self, w: QWidget) -> None:
        # Handled smoothly by FloatingPill._content_fx without nested Qt graphics effects
        return

    def center_top(self) -> None:
        self._custom_pos = False
        self._apply_window_geometry(int(round(self._cur_w)), int(round(self._cur_h)))

    def set_status(self, mode: str, text: str, badge_state: str = "idle") -> None:
        self._active_mode = mode
        self._badge_state = badge_state
        if badge_state in {"listening", "thinking", "speaking"}:
            self._hold_after_voice = True
            self._hold_timer.stop()
        elif badge_state == "idle" and self._hold_after_voice:
            # Keep eyes calmly visible for 5 seconds after speaking/talking before tucking
            self._hold_timer.start(5000)
        self.tucked_status.setText("")
        self.hero_title.setText("HeyNova")
        badge_cfg = {
            "idle": ("READY", "#34D399", "rgba(52, 211, 153, 28)", "rgba(52, 211, 153, 70)"),
            "listening": ("LISTENING", "#FB923C", "rgba(249, 115, 22, 34)", "rgba(249, 115, 22, 90)"),
            "thinking": ("THINKING", "#C4B5FD", "rgba(167, 139, 250, 34)", "rgba(167, 139, 250, 90)"),
            "speaking": ("SPEAKING", "#38BDF8", "rgba(56, 189, 248, 34)", "rgba(56, 189, 248, 90)"),
        }.get(badge_state, ("READY", "#34D399", "rgba(52, 211, 153, 28)", "rgba(52, 211, 153, 70)"))
        self.hero_badge.setText(badge_cfg[0])
        self.hero_badge.setStyleSheet(
            f"color: {badge_cfg[1]}; background-color: {badge_cfg[2]}; "
            f"border: 1px solid {badge_cfg[3]}; border-radius: 7px; "
            "padding: 1px 6px; font-size: 9px; font-weight: 700;"
        )
        self.quick_chips_row.setVisible(badge_state == "idle")
        self.hero_sub.setText(
            {
                "idle": 'Click a mode, press Ctrl+Alt+Space, or say "Hey Nova".',
                "listening": "Listening cleanly — pauses automatically when you finish.",
                "thinking": "Working on your request...",
                "speaking": "Speaking aloud...",
            }.get(badge_state, text)
        )
        for badge in (self.tucked_eyes, self.hero_eyes, self.focus_eyes):
            badge.set_state(badge_state)
        self._apply_button_styles()
        self._sync_notch_layout()

    def set_audio_level(self, level: float) -> None:
        for badge in (self.tucked_eyes, self.hero_eyes, self.focus_eyes):
            badge.set_level(level)

    def show_reply(self, text: str, duration_ms: int = 8000) -> None:
        self.reply_card.setText(text)
        self.copy_reply_btn.setText("Copy")
        if not self.drawer.isVisible():
            self.drawer.setVisible(True)
            self._fade_in_widget(self.drawer)
        self._sync_notch_layout()
        if duration_ms > 0:
            if self._hovered:
                self._reply_hide_pending = True
                self._hide_card_timer.stop()
            else:
                self._reply_hide_pending = False
                self._hide_card_timer.start(duration_ms)

    def hide_reply(self) -> None:
        self._reply_hide_pending = False
        self._hide_card_timer.stop()
        self.drawer.setVisible(False)
        self._sync_notch_layout()

    def toggle_text_bar(self) -> None:
        vis = not self.text_bar_card.isVisible()
        self.text_bar_card.setVisible(vis)
        if vis:
            self._prompt_hist_idx = len(self._prompt_history)
            self._fade_in_widget(self.text_bar_card)
        self._sync_notch_layout()
        if vis:
            self.activateWindow()
            self.text_input.setFocus()

    def _submit_text_bar(self) -> None:
        text = self.text_input.text().strip()
        if not text:
            return
        if not self._prompt_history or self._prompt_history[-1] != text:
            self._prompt_history.append(text)
            if len(self._prompt_history) > 20:
                self._prompt_history = self._prompt_history[-20:]
        self._prompt_hist_idx = len(self._prompt_history)
        self.text_input.clear()
        self.text_bar_card.setVisible(False)
        self._sync_notch_layout()
        self.text_command_submitted.emit(text)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.text_input and event.type() == event.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Up and self._prompt_history:
                self._prompt_hist_idx = max(0, self._prompt_hist_idx - 1)
                self.text_input.setText(self._prompt_history[self._prompt_hist_idx])
                return True
            if key == Qt.Key.Key_Down and self._prompt_history:
                self._prompt_hist_idx = min(len(self._prompt_history), self._prompt_hist_idx + 1)
                if self._prompt_hist_idx == len(self._prompt_history):
                    self.text_input.clear()
                else:
                    self.text_input.setText(self._prompt_history[self._prompt_hist_idx])
                return True
        return super().eventFilter(obj, event)

    def show_hud(self, kind: str, label: str, value: float | None = None, duration_ms: int = 1800) -> None:
        self._hud_active = True
        self.hud_strip.set_hud(kind, label, value)
        self._sync_notch_layout(animate=True)
        self._hud_timer.start(duration_ms)

    def _hide_hud(self) -> None:
        self._hud_active = False
        self._sync_notch_layout(animate=True)

    def _dismiss_media(self) -> None:
        self._media_dismissed_title = self._media_last_title or self.media_title_lbl.text()
        self._media_active = False
        self._media_peek = False
        self._media_peek_timer.stop()
        self.media_prog.set_active(False)
        self.media_card.setVisible(False)
        self._sync_notch_layout(animate=True)

    def update_media(
        self, active: bool, title: str, artist: str, lyric: str, progress: float = 0.25
    ) -> None:
        if not active or not title:
            if self._media_active or self.media_card.isVisible():
                self._media_active = False
                self._media_peek = False
                self._media_last_title = ""
                self._media_peek_timer.stop()
                self.media_prog.set_active(False)
                self.media_card.setVisible(False)
                self._sync_notch_layout(animate=True)
            return

        short_title = title[:42] + ("…" if len(title) > 42 else "")
        if short_title == self._media_dismissed_title or title == self._media_dismissed_title:
            return
        self._media_dismissed_title = ""

        short_artist = (artist or "Playing")[:38]
        track_changed = short_title != self._media_last_title
        self._media_last_title = short_title

        self.media_title_lbl.setText(short_title)
        self.media_artist_lbl.setText(short_artist)
        self.media_prog.set_active(True)
        self.media_prog.set_progress(progress)

        parts = lyric.split("\n") if lyric else []
        prev_l = parts[0] if len(parts) >= 3 else ""
        curr_l = parts[1] if len(parts) >= 3 else (lyric.strip() if lyric else "")
        next_l = parts[2] if len(parts) >= 3 else ""

        lyrics_toggled = False
        if curr_l or prev_l or next_l:
            self.lyric_prev_lbl.setText(prev_l)
            self.lyric_prev_lbl.setVisible(bool(prev_l))
            self.lyric_curr_lbl.setText(curr_l)
            self.lyric_next_lbl.setText(next_l)
            self.lyric_next_lbl.setVisible(bool(next_l))
            if not self.lyrics_box.isVisible():
                self.lyrics_box.setVisible(True)
                lyrics_toggled = True
        else:
            self.lyric_prev_lbl.clear()
            self.lyric_curr_lbl.clear()
            self.lyric_next_lbl.clear()
            if self.lyrics_box.isVisible():
                self.lyrics_box.setVisible(False)
                lyrics_toggled = True

        was_active = self._media_active
        self._media_active = True
        if not was_active or track_changed:
            self._media_peek = True
            self._media_peek_timer.start(3000)
            self._sync_notch_layout(animate=True)
        elif lyrics_toggled and self.media_card.isVisible():
            self._sync_notch_layout(animate=True)

    def _set_capture_excluded(self, exclude: bool) -> None:
        try:
            affinity = 0x00000011 if exclude else 0x00000000
            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), affinity)
        except Exception:
            pass

    def start_teleprompter(self, script_text: str) -> None:
        words = re.findall(r"\S+", script_text.strip())
        if not words:
            self.show_reply("Copy a script to your clipboard first, then start Teleprompter.")
            return
        self._tp_words = words
        self._tp_index = 0
        self._tp_playing = True
        self.tp_play_btn.setText("Pause")
        self._set_capture_excluded(True)
        self.tp_card.setVisible(True)
        self._fade_in_widget(self.tp_card)
        self._tp_render()
        self._tp_restart_timer()
        self._sync_notch_layout()

    def stop_teleprompter(self) -> None:
        self._tp_playing = False
        self._tp_timer.stop()
        self.tp_card.setVisible(False)
        self._set_capture_excluded(False)
        self._sync_notch_layout()

    def _tp_toggle(self) -> None:
        self._tp_playing = not self._tp_playing
        self.tp_play_btn.setText("Pause" if self._tp_playing else "Play")
        if self._tp_playing:
            self._tp_restart_timer()
        else:
            self._tp_timer.stop()

    def _tp_change_speed(self, delta: int) -> None:
        self._tp_wpm = max(60, min(300, self._tp_wpm + delta))
        self.tp_speed_lbl.setText(f"{self._tp_wpm} WPM")
        if self._tp_playing:
            self._tp_restart_timer()

    def _tp_reset(self) -> None:
        self._tp_index = 0
        self._tp_render()

    def _tp_restart_timer(self) -> None:
        self._tp_timer.start(max(160, int(60000 / self._tp_wpm)))

    def _tp_advance(self) -> None:
        if self._tp_index < len(self._tp_words) - 1:
            self._tp_index += 1
            self._tp_render()
        else:
            self._tp_playing = False
            self._tp_timer.stop()
            self.tp_play_btn.setText("Done")

    def _tp_render(self) -> None:
        window = self._tp_words[self._tp_index : self._tp_index + 24]
        if not window:
            return
        first = f"<span style='color:#64D2FF; font-weight:700;'>{html.escape(window[0])}</span>"
        rest = " ".join(html.escape(w) for w in window[1:])
        self.tp_text_lbl.setText(f"{first} {rest}".strip())

    def start_focus_timer(self, minutes: int = 25, label: str = "Focus time") -> None:
        self._focus_total_secs = max(10, int(minutes) * 60)
        self._focus_secs = self._focus_total_secs
        self._focus_label = label or "Focus time"
        self._focus_running = True
        self.focus_pause_btn.setText("Pause")
        self._render_focus()
        self.focus_card.setVisible(True)
        self._fade_in_widget(self.focus_card)
        self._focus_timer.start(1000)
        self._sync_notch_layout()

    def stop_focus_timer(self) -> None:
        self._focus_running = False
        self._focus_timer.stop()
        self.focus_card.setVisible(False)
        self._sync_notch_layout()

    def _toggle_focus_pause(self) -> None:
        self._focus_running = not self._focus_running
        self.focus_pause_btn.setText("Pause" if self._focus_running else "Resume")
        if self._focus_running:
            self._focus_timer.start(1000)
        else:
            self._focus_timer.stop()

    def _tick_focus(self) -> None:
        if not self._focus_running:
            return
        self._focus_secs -= 1
        if self._focus_secs <= 0:
            label = self._focus_label
            self.stop_focus_timer()
            self.focus_finished.emit(label)
            return
        self._render_focus()

    def _render_focus(self) -> None:
        mins, secs = divmod(self._focus_secs, 60)
        self.focus_lbl.setText(f"{mins:02d}:{secs:02d}")
        self.focus_sub_lbl.setText(self._focus_label)
        self.focus_ring.set_progress(self._focus_secs / max(1, self._focus_total_secs))

    def start_stopwatch(self) -> None:
        self._sw_secs = 0
        self._sw_running = True
        self.sw_pause_btn.setText("Pause")
        self._render_sw()
        self.sw_card.setVisible(True)
        self._fade_in_widget(self.sw_card)
        self._sw_timer.start(1000)
        self._sync_notch_layout()

    def stop_stopwatch(self) -> None:
        self._sw_running = False
        self._sw_timer.stop()
        self.sw_card.setVisible(False)
        self._sync_notch_layout()

    def _toggle_sw_pause(self) -> None:
        self._sw_running = not self._sw_running
        self.sw_pause_btn.setText("Pause" if self._sw_running else "Resume")
        if self._sw_running:
            self._sw_timer.start(1000)
        else:
            self._sw_timer.stop()

    def _reset_sw(self) -> None:
        self._sw_secs = 0
        self._render_sw()

    def _tick_sw(self) -> None:
        if self._sw_running:
            self._sw_secs += 1
            self._render_sw()

    def _render_sw(self) -> None:
        mins, secs = divmod(self._sw_secs, 60)
        self.sw_lbl.setText(f"⏱ Stopwatch • {mins:02d}:{secs:02d}")

    def _apply_button_styles(self) -> None:
        for mode_id, btn in self._buttons.items():
            btn.set_active(mode_id == self._active_mode)

    def contextMenuEvent(self, event) -> None:
        if self.menu_panel.isVisible():
            self._close_menu_panel()
        else:
            self._open_menu_panel(page=0)

    def _toggle_pin(self) -> None:
        self._pinned_open = not self._pinned_open
        self._sync_notch_layout()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self.menu_panel.isVisible():
                self._close_menu_panel()
                return
            if self.text_bar_card.isVisible():
                self.text_bar_card.setVisible(False)
                self._sync_notch_layout()
                return
            if self.drawer.isVisible():
                self.hide_reply()
                return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_global = event.globalPosition().toPoint()
            self._drag_offset = self._drag_start_global - self.frameGeometry().topLeft()
            self._dragging = False

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            cur = event.globalPosition().toPoint()
            if not getattr(self, "_dragging", False):
                if (cur - self._drag_start_global).manhattanLength() < 12:
                    return
                self._dragging = True
            if not self._custom_pos:
                self._custom_pos = True
                self.update()
            self.move(cur - self._drag_offset)
        elif not self._hovered and self._mouse_in_notch():
            self._set_hovered(True)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_offset is not None:
            was_dragging = getattr(self, "_dragging", False)
            self._drag_offset = None
            self._dragging = False
            if not was_dragging:
                return
            scr = self.screen() or QApplication.primaryScreen()
            if scr is not None and self.y() <= scr.geometry().y() + 40:
                self.center_top()
                self.update()
                self.position_changed.emit(-1, -1)
                return
            pos = self.pos()
            self.position_changed.emit(pos.x(), pos.y())
