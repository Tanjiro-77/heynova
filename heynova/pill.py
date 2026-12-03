"""True MacBook-style pure-black concave-ear Notch UI for HeyNova (matching reference UI)."""

from __future__ import annotations

import ctypes
import datetime as dt
import html
import math
import random
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import (
    QMimeData,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QDrag,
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
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


from heynova.theme import apply_rounded_window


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
        elif self.kind == "pin":
            if self._active:
                p.setBrush(QColor("#38BDF8"))
                p.setPen(QPen(QColor("#38BDF8"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawRoundedRect(QRectF(cx - 3.2, cy - 5.2, 6.4, 3.0), 1.2, 1.2)
            p.drawLine(QPointF(cx - 4.4, cy + 0.6), QPointF(cx + 4.4, cy + 0.6))
            p.drawLine(QPointF(cx - 2.3, cy - 2.2), QPointF(cx - 3.6, cy + 0.6))
            p.drawLine(QPointF(cx + 2.3, cy - 2.2), QPointF(cx + 3.6, cy + 0.6))
            p.drawLine(QPointF(cx, cy + 0.6), QPointF(cx, cy + 5.6))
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
    """Glossy EMO-robot OLED screen face with 15+ live expressions, singing lip-sync, and particles."""

    petted = Signal()

    _VIRTUAL_W = 104.0
    _VIRTUAL_H = 50.0

    _EMOTION_ACCENTS: dict[str, QColor] = {
        "love": QColor(251, 113, 133),
        "singing": QColor(56, 189, 248),
        "dancing": QColor(232, 121, 249),
        "happy": QColor(0, 240, 255),
        "glee": QColor(0, 240, 255),
        "excited": QColor(56, 189, 248),
        "celebrate": QColor(251, 191, 36),
        "cool": QColor(34, 211, 238),
        "surprised": QColor(0, 240, 255),
        "awe": QColor(56, 189, 248),
        "sleepy": QColor(129, 140, 248),
        "bored": QColor(148, 163, 184),
        "unimpressed": QColor(148, 163, 184),
        "shy": QColor(244, 114, 182),
        "wink": QColor(0, 240, 255),
        "wink_left": QColor(0, 240, 255),
        "wink_right": QColor(0, 240, 255),
        "sad": QColor(96, 165, 250),
        "despair": QColor(96, 165, 250),
        "worried": QColor(56, 189, 248),
        "scared": QColor(125, 211, 252),
        "angry": QColor(248, 113, 113),
        "furious": QColor(239, 68, 68),
        "annoyed": QColor(251, 146, 60),
        "skeptic": QColor(167, 139, 250),
        "suspicious": QColor(167, 139, 250),
        "focused": QColor(0, 240, 255),
        "confused": QColor(192, 132, 252),
        "magic": QColor(167, 139, 250),
        "breathe": QColor(52, 211, 153),
        "battery": QColor(52, 211, 153),
        "warning": QColor(250, 204, 21),
        "weather_sun": QColor(250, 204, 21),
        "weather_rain": QColor(56, 189, 248),
        "weather_snow": QColor(186, 230, 253),
        "dizzy": QColor(192, 132, 252),
        "hypnotized": QColor(167, 139, 250),
        "laser": QColor(244, 63, 94),
        "demon": QColor(239, 68, 68),
        "hacker": QColor(34, 197, 94),
        "hero": QColor(56, 189, 248),
        "kiss": QColor(244, 114, 182),
        "hug": QColor(251, 146, 60),
        "laugh_cry": QColor(34, 211, 238),
        "ko": QColor(248, 113, 113),
        "money": QColor(52, 211, 153),
        "fire": QColor(249, 115, 22),
        "sick": QColor(134, 239, 172),
        "trophy": QColor(250, 204, 21),
        "curious_tilt": QColor(167, 139, 250),
        "peek": QColor(56, 189, 248),
        "look_left": QColor(34, 232, 255),
        "look_right": QColor(34, 232, 255),
        "look_up": QColor(34, 232, 255),
        "look_down": QColor(34, 232, 255),
        "idea": QColor(253, 224, 71),
        "coffee": QColor(217, 119, 6),
        "radar": QColor(34, 211, 238),
    }

    def __init__(self, framed: bool = True, scale_mode: str = "compact") -> None:
        super().__init__()
        self.framed = framed
        self.scale_mode = scale_mode
        if scale_mode == "stage":
            self.setFixedSize(272, 124)
        elif scale_mode == "hero":
            self.setFixedSize(244, 96)
        elif framed:
            self.setFixedSize(108, 54)
        else:
            self.setFixedSize(216, 86)
        self.setMouseTracking(True)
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
        self._outfit = "none"
        self._seasonal = True
        self._music_dancing = False
        self._heart_eyes_until = 0.0
        self._emotion = ""
        self._emotion_until = 0.0
        self._particles: list[dict[str, object]] = []
        self._pet_last_x: float | None = None
        self._pet_last_dir = 0
        self._pet_flips = 0
        self._pet_window_start = 0.0
        self._pet_cooldown_until = 0.0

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

    def set_outfit(self, outfit: str) -> None:
        valid = {"none", "headphones", "shades", "glasses", "bow", "cat_ears", "crown", "halo", "party_hat"}
        self._outfit = outfit if outfit in valid else "none"
        self.update()

    def set_seasonal(self, enabled: bool) -> None:
        self._seasonal = bool(enabled)
        self.update()

    def set_dancing(self, active: bool) -> None:
        if active == self._music_dancing:
            return
        self._music_dancing = bool(active)
        if self._music_dancing and not self._anim_timer.isActive():
            self._anim_timer.start(16)
        elif not self._music_dancing and not self._needs_anim():
            self._anim_timer.stop()
        self.update()

    def trigger_heart_eyes(self, duration_ms: int = 3200) -> None:
        self.trigger_emotion("love", duration_ms=duration_ms)

    def trigger_emotion(self, emotion: str, duration_ms: int = 3600) -> None:
        aliases = {
            "heart": "love",
            "hearts": "love",
            "sing": "singing",
            "concert": "singing",
            "dance": "dancing",
            "party": "dancing",
            "disco": "dancing",
            "laugh": "glee",
            "joke": "glee",
            "joy": "happy",
            "star": "celebrate",
            "stars": "celebrate",
            "proud": "celebrate",
            "win": "celebrate",
            "swag": "cool",
            "boss": "cool",
            "shock": "surprised",
            "shocked": "surprised",
            "wow": "awe",
            "sleep": "sleepy",
            "yawn": "sleepy",
            "tired": "bored",
            "blush": "shy",
            "cute": "shy",
            "cry": "despair",
            "sorry": "sad",
            "grumpy": "annoyed",
            "mad": "furious",
            "curious": "skeptic",
            "hmm": "suspicious",
            "smart": "magic",
            "genius": "magic",
            "sparkle": "magic",
            "calm": "breathe",
            "zen": "breathe",
            "sunny": "weather_sun",
            "rain": "weather_rain",
            "rainy": "weather_rain",
            "snow": "weather_snow",
            "cold": "weather_snow",
            "dead": "ko",
            "rip": "ko",
            "matrix": "hacker",
            "coding": "hacker",
            "rofl": "laugh_cry",
            "lmao": "laugh_cry",
            "rich": "money",
            "cash": "money",
            "sneeze": "sick",
            "zombie": "sick",
            "eureka": "idea",
            "lightbulb": "idea",
            "scan": "radar",
            "recharge": "coffee",
            "peekaboo": "peek",
            "lit": "fire",
            "evil": "demon",
            "villain": "demon",
            "spin": "dizzy",
            "hypnotize": "hypnotized",
            "champion": "trophy",
        }
        emo = aliases.get((emotion or "").strip().lower(), (emotion or "").strip().lower())
        if not emo:
            self._emotion = ""
            self._emotion_until = 0.0
            self.update()
            return
        self._emotion = emo
        now = time.monotonic()
        self._emotion_until = now + max(0.6, duration_ms / 1000.0)
        if emo == "love":
            self._heart_eyes_until = self._emotion_until
        self._burst_particles(emo)
        if not self._anim_timer.isActive():
            self._anim_timer.start(16)
        self.update()

    def _active_emotion(self) -> str:
        now = time.monotonic()
        if self._emotion and now < self._emotion_until:
            return self._emotion
        if now < self._heart_eyes_until:
            return "love"
        return ""

    def _needs_anim(self) -> bool:
        now = time.monotonic()
        return (
            self._state in {"listening", "thinking", "speaking"}
            or self._music_dancing
            or now < self._heart_eyes_until
            or now < self._emotion_until
            or bool(self._particles)
            or self._blinking
            or (self._state in {"ready", "closed"} and self._state_t < 1.0)
        )

    def set_state(self, state: str) -> None:
        if state != self._state:
            self._state_t = 0.0
        self._state = state
        if self._needs_anim():
            if not self._anim_timer.isActive():
                self._anim_timer.start(16)
        else:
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

    def mouseMoveEvent(self, event) -> None:
        now = time.monotonic()
        if now >= self._pet_cooldown_until:
            px = float(event.position().x())
            if self._pet_last_x is not None:
                dx = px - self._pet_last_x
                if abs(dx) >= 4.0:
                    cur_dir = 1 if dx > 0 else -1
                    if now - self._pet_window_start > 1.4:
                        self._pet_window_start = now
                        self._pet_flips = 0
                    if self._pet_last_dir != 0 and cur_dir != self._pet_last_dir:
                        self._pet_flips += 1
                        if self._pet_flips >= 3:
                            self._pet_flips = 0
                            self._pet_cooldown_until = now + 2.8
                            self.petted.emit()
                    self._pet_last_dir = cur_dir
                    self._pet_last_x = px
            else:
                self._pet_last_x = px
                self._pet_window_start = now
        super().mouseMoveEvent(event)

    def _spawn_particle(self, kind: str, cx: float = 52.0, cy: float = 25.0) -> None:
        if len(self._particles) >= 26:
            return
        colors = {
            "heart": [QColor("#FF3B7F"), QColor("#FB7185"), QColor("#F472B6"), QColor("#FDA4AF")],
            "note": [QColor("#38BDF8"), QColor("#818CF8"), QColor("#F472B6"), QColor("#34D399")],
            "star": [QColor("#FDE047"), QColor("#38BDF8"), QColor("#FBBF24")],
            "confetti": [QColor("#F472B6"), QColor("#38BDF8"), QColor("#FACC15"), QColor("#34D399"), QColor("#A78BFA")],
            "zzz": [QColor("#A5B4FC"), QColor("#93C5FD")],
            "tear": [QColor("#60A5FA"), QColor("#93C5FD")],
            "sparkle": [QColor("#FDE68A"), QColor("#C4B5FD"), QColor("#7DD3FC")],
            "qmark": [QColor("#C084FC"), QColor("#38BDF8")],
            "bang": [QColor("#FACC15"), QColor("#FB923C")],
        }.get(kind, [QColor("#FFFFFF")])
        col = random.choice(colors)
        if kind == "confetti":
            ang = random.uniform(0, math.tau)
            spd = random.uniform(0.45, 1.05)
            vx, vy = math.cos(ang) * spd, math.sin(ang) * spd - 0.25
            px, py = cx + random.uniform(-22, 22), cy + random.uniform(-7, 7)
        elif kind == "tear":
            vx, vy = random.uniform(-0.06, 0.06), random.uniform(0.32, 0.52)
            px, py = cx + random.choice([-19.0, 19.0]), cy + 4.0
        elif kind == "zzz":
            vx, vy = random.uniform(0.18, 0.34), random.uniform(-0.38, -0.22)
            px, py = cx + random.uniform(18.0, 30.0), cy - 5.0
        else:
            vx = random.uniform(-0.28, 0.28)
            vy = random.uniform(-0.52, -0.24)
            px = cx + random.uniform(-38.0, 38.0)
            py = cy + random.uniform(-5.0, 12.0)
        self._particles.append(
            {
                "kind": kind,
                "x": px,
                "y": py,
                "vx": vx,
                "vy": vy,
                "age": 0.0,
                "life": random.uniform(0.95, 1.55),
                "size": random.uniform(3.0, 5.2),
                "color": col,
                "beamed": random.random() < 0.45,
            }
        )

    def _burst_particles(self, emo: str) -> None:
        kind_map = {
            "love": ("heart", 10),
            "singing": ("note", 9),
            "dancing": ("confetti", 12),
            "happy": ("sparkle", 8),
            "glee": ("sparkle", 10),
            "excited": ("sparkle", 10),
            "celebrate": ("confetti", 14),
            "shy": ("heart", 4),
            "sleepy": ("zzz", 4),
            "sad": ("tear", 2),
            "despair": ("tear", 4),
            "surprised": ("bang", 4),
            "awe": ("sparkle", 6),
            "confused": ("qmark", 3),
            "skeptic": ("qmark", 2),
            "magic": ("sparkle", 10),
            "wink": ("star", 5),
            "wink_left": ("star", 4),
            "wink_right": ("star", 4),
            "kiss": ("heart", 8),
            "hug": ("heart", 6),
            "laugh_cry": ("tear", 4),
            "trophy": ("confetti", 14),
            "fire": ("sparkle", 10),
            "money": ("star", 8),
            "idea": ("sparkle", 8),
            "curious_tilt": ("qmark", 3),
            "dizzy": ("star", 6),
        }
        kind, count = kind_map.get(emo, ("", 0))
        for _ in range(count):
            self._spawn_particle(kind)

    def _oled_color(self, fallback: QColor | None = None) -> QColor:
        """Return Cozmo/EMO signature cyan OLED tint when default white is selected, or custom swatch."""
        if self._eye_color == QColor("#FFFFFF"):
            return fallback or QColor("#22E8FF")
        return self._eye_color

    def _paint_cozmo_eye(
        self,
        p: QPainter,
        cx: float,
        cy: float,
        w: float,
        h: float,
        color: QColor,
        side: int = -1,
        top_in: float = 0.0,
        top_out: float = 0.0,
        bot_in: float = 0.0,
        bot_out: float = 0.0,
        slit: float = 0.0,
        arch_curve: float = 0.0,
    ) -> None:
        """Draw a genuine Cozmo/IrisOLED glowing rounded polygon eye block with shaped lids."""
        p.save()
        hw, hh = w / 2.0, h / 2.0
        # Phosphor halo behind block
        p.setPen(Qt.PenStyle.NoPen)
        glow_r = max(w, h) * 1.15
        gg = QRadialGradient(cx, cy, glow_r)
        gg.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 86))
        gg.setColorAt(0.55, QColor(color.red(), color.green(), color.blue(), 22))
        gg.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        p.setBrush(gg)
        p.drawEllipse(QRectF(cx - glow_r, cy - glow_r, glow_r * 2.0, glow_r * 2.0))

        # Blink slit line (Cozmo Blink High/Low & Wink)
        if slit >= 0.88:
            slit_y = cy + (slit - 0.94) * 18.0
            p.setPen(QPen(color, 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawLine(QPointF(cx - hw, slit_y), QPointF(cx + hw, slit_y))
            p.restore()
            return

        # Compute 4 corners respecting inner (toward nose) vs outer edge
        if side < 0:  # Left eye: left edge = outer, right edge = inner
            x_l, x_r = cx - hw, cx + hw
            y_tl = cy - hh + top_out
            y_tr = cy - hh + top_in
            y_br = cy + hh - bot_in
            y_bl = cy + hh - bot_out
        else:  # Right eye: left edge = inner, right edge = outer
            x_l, x_r = cx - hw, cx + hw
            y_tl = cy - hh + top_in
            y_tr = cy - hh + top_out
            y_br = cy + hh - bot_out
            y_bl = cy + hh - bot_in

        if arch_curve > 0.01:
            # Happy / Glee / Excited crescent arch block matching Cozmo screenshot
            path = QPainterPath()
            path.moveTo(x_l, y_bl)
            path.quadTo(cx, cy - hh - arch_curve, x_r, y_br)
            path.quadTo(cx, y_bl - arch_curve * 0.45, x_l, y_bl)
            path.closeSubpath()
        else:
            # Rounded quad helper using midpoint quadratic bevels
            pts = [(x_l, y_tl), (x_r, y_tr), (x_r, y_br), (x_l, y_bl)]
            r_frac = min(0.32, 3.8 / max(1.0, min(w, h)))
            path = QPainterPath()
            for i in range(4):
                x0, y0 = pts[i]
                xp, yp = pts[(i - 1) % 4]
                xn, yn = pts[(i + 1) % 4]
                ax, ay = x0 + (xp - x0) * r_frac, y0 + (yp - y0) * r_frac
                bx, by = x0 + (xn - x0) * r_frac, y0 + (yn - y0) * r_frac
                if i == 0:
                    path.moveTo(ax, ay)
                else:
                    path.lineTo(ax, ay)
                path.quadTo(x0, y0, bx, by)
            path.closeSubpath()

        fg_g = QLinearGradient(cx, cy - hh, cx, cy + hh)
        fg_g.setColorAt(0.0, QColor(min(255, color.red() + 45), min(255, color.green() + 45), min(255, color.blue() + 45)))
        fg_g.setColorAt(0.55, color)
        fg_g.setColorAt(1.0, QColor(max(0, color.red() - 28), max(0, color.green() - 18), max(0, color.blue() - 10)))
        p.setBrush(fg_g)
        p.drawPath(path)

        # Subtle glossy scanline highlight along upper face edge
        if h >= 7.0:
            p.setClipPath(path)
            p.setBrush(QColor(255, 255, 255, 42))
            p.drawRect(QRectF(x_l, cy - hh, w, max(2.0, h * 0.24)))
        p.restore()

    def _draw_mic_hand(self, p: QPainter, mx: float, my: float, sway: float, active_lvl: float) -> None:
        """Draw a sleek animated robot hand holding a glowing handheld microphone."""
        p.save()
        p.translate(mx, my)
        p.rotate(sway)

        # Glow behind mic head
        mg = QRadialGradient(0.0, -9.0, 12.0)
        mg.setColorAt(0.0, QColor(56, 189, 248, int(85 + 95 * active_lvl)))
        mg.setColorAt(1.0, QColor(56, 189, 248, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mg)
        p.drawEllipse(QRectF(-12, -21, 24, 24))

        # Mic tapered metallic stem
        stem_g = QLinearGradient(-3.0, -3.0, 3.0, 12.0)
        stem_g.setColorAt(0.0, QColor("#94A3B8"))
        stem_g.setColorAt(1.0, QColor("#334155"))
        p.setBrush(stem_g)
        stem = QPainterPath()
        stem.moveTo(-2.6, -4.0)
        stem.lineTo(2.6, -4.0)
        stem.lineTo(1.7, 13.0)
        stem.lineTo(-1.7, 13.0)
        stem.closeSubpath()
        p.drawPath(stem)

        # Glowing cyan ring collar
        p.setBrush(QColor("#22E8FF"))
        p.drawRoundedRect(QRectF(-3.1, -5.2, 6.2, 1.8), 0.9, 0.9)

        # Spherical silver-mesh mic head + specular dot
        head_g = QLinearGradient(-4.5, -13.0, 4.5, -4.5)
        head_g.setColorAt(0.0, QColor("#F8FAFC"))
        head_g.setColorAt(0.6, QColor("#94A3B8"))
        head_g.setColorAt(1.0, QColor("#475569"))
        p.setBrush(head_g)
        p.drawEllipse(QPointF(0.0, -9.2), 4.6, 4.8)
        p.setPen(QPen(QColor(15, 23, 42, 120), 0.7))
        p.drawLine(QPointF(-4.3, -9.2), QPointF(4.3, -9.2))
        p.setPen(Qt.PenStyle.NoPen)

        # Stylized robot hand gripping mic handle (thumb + 3 fingers + wrist cuff)
        p.setBrush(QColor("#E2E8F0"))
        p.setPen(QPen(QColor("#38BDF8"), 0.7))
        p.drawRoundedRect(QRectF(-3.4, 2.5, 6.8, 7.0), 2.4, 2.4)
        for dy in (3.1, 5.2, 7.3):
            p.drawRoundedRect(QRectF(-3.9, dy, 4.8, 1.6), 0.8, 0.8)
        # Robot forearm wrist cuff extending diagonally down-right
        p.setBrush(QColor("#1E293B"))
        p.setPen(QPen(QColor("#38BDF8"), 1.0))
        p.drawRoundedRect(QRectF(-2.5, 9.5, 5.4, 6.5), 1.8, 1.8)

        # Soundwave arcs pulsing out from mic capsule
        if active_lvl > 0.15:
            ra = int(min(220, 90 + active_lvl * 140))
            p.setPen(QPen(QColor(56, 239, 255, ra), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-9.5, -15.5, 6.0, 12.0), 125 * 16, 110 * 16)
            p.drawArc(QRectF(-12.5, -17.5, 8.0, 16.0), 130 * 16, 100 * 16)
        p.restore()

    def _draw_weather_fx(self, p: QPainter, cx: float, cy: float, kind: str) -> None:
        p.save()
        if kind == "weather_rain":
            p.setPen(QPen(QColor(56, 189, 248, 190), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for i in range(9):
                rx = cx - 44.0 + i * 11.0
                ry = ((self._phase * 14.0 + i * 17.0) % 52.0) - 24.0
                p.drawLine(QPointF(rx, cy + ry), QPointF(rx - 2.2, cy + ry + 6.0))
        elif kind == "weather_snow":
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(10):
                sx = cx - 46.0 + i * 10.2 + math.sin(self._phase * 0.9 + i) * 3.0
                sy = ((self._phase * 6.5 + i * 19.0) % 54.0) - 26.0
                p.setBrush(QColor(224, 242, 254, 210))
                p.drawEllipse(QPointF(sx, cy + sy), 1.7, 1.7)
        elif kind == "weather_sun":
            sx, sy = cx + 42.0, cy - 14.0
            p.setPen(Qt.PenStyle.NoPen)
            sg = QRadialGradient(sx, sy, 14.0)
            sg.setColorAt(0.0, QColor(253, 224, 71, 220))
            sg.setColorAt(1.0, QColor(250, 204, 21, 0))
            p.setBrush(sg)
            p.drawEllipse(QPointF(sx, sy), 14.0, 14.0)
            p.setBrush(QColor("#FDE047"))
            p.drawEllipse(QPointF(sx, sy), 5.2, 5.2)
            p.setPen(QPen(QColor("#FEF08A"), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for k in range(8):
                ang = self._phase * 0.35 + k * (math.tau / 8.0)
                p.drawLine(
                    QPointF(sx + math.cos(ang) * 7.0, sy + math.sin(ang) * 7.0),
                    QPointF(sx + math.cos(ang) * 9.8, sy + math.sin(ang) * 9.8),
                )
        p.restore()

    def _draw_gears(self, p: QPainter, cx: float, cy: float, col: QColor) -> None:
        """IrisOLED dual meshing gears for thinking/processing state."""
        p.save()
        for gx, gy, rad, rot in ((cx - 9.0, cy + 2.0, 7.6, self._phase * 1.1), (cx + 7.5, cy - 4.0, 5.4, -self._phase * 1.55 + 0.35)):
            p.save()
            p.translate(gx, gy)
            p.rotate(math.degrees(rot))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            for t in range(8):
                ang = t * (math.tau / 8.0)
                p.save()
                p.rotate(math.degrees(ang))
                p.drawRoundedRect(QRectF(-1.4, -rad - 1.8, 2.8, 3.2), 0.7, 0.7)
                p.restore()
            p.drawEllipse(QPointF(0, 0), rad * 0.84, rad * 0.84)
            p.setBrush(QColor("#0B0C10"))
            p.drawEllipse(QPointF(0, 0), rad * 0.36, rad * 0.36)
            p.restore()
        p.restore()

    def _trigger_blink(self) -> None:
        if self._state == "idle" and not self._active_emotion() and self.isVisible():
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
        self._phase = (self._phase + 0.095) % (math.tau * 20)
        self._state_t = min(1.0, self._state_t + 0.075)
        self._smooth_level += (self._target_level - self._smooth_level) * 0.30
        if self._state != "listening" and self._active_emotion() != "singing":
            self._target_level *= 0.88

        emo = self._active_emotion()
        if emo and random.random() < 0.22:
            ambient_kind = {
                "love": "heart",
                "singing": "note",
                "dancing": "confetti" if random.random() < 0.5 else "note",
                "happy": "sparkle",
                "celebrate": "star",
                "sleepy": "zzz",
                "sad": "tear",
                "shy": "heart",
                "magic": "sparkle",
            }.get(emo)
            if ambient_kind:
                self._spawn_particle(ambient_kind)
        elif not emo and self._music_dancing and random.random() < 0.14:
            self._spawn_particle("note")

        kept: list[dict[str, object]] = []
        for pt in self._particles:
            pt["age"] = float(pt["age"]) + 0.016
            if float(pt["age"]) < float(pt["life"]):
                pt["x"] = float(pt["x"]) + float(pt["vx"])
                pt["y"] = float(pt["y"]) + float(pt["vy"])
                kept.append(pt)
        self._particles = kept

        if self._blinking:
            self._blink_progress += 0.044
            if self._blink_progress >= 1.0:
                self._blink_progress = 0.0
                self._blinking = False

        if not self._needs_anim():
            self._anim_timer.stop()
        self.update()
        if emo and self.window() is not None and self.window() is not self:
            self.window().update()

    def _draw_heart_eye(
        self,
        p: QPainter,
        cx: float,
        cy: float,
        size: float = 6.2,
        color: QColor | None = None,
        glossy: bool = True,
    ) -> None:
        c = color or QColor("#FF3B7F")
        a = c.alpha()
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        g = QRadialGradient(cx, cy, size * 2.4)
        g.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), int(a * 0.48)))
        g.setColorAt(0.55, QColor(c.red(), c.green(), c.blue(), int(a * 0.14)))
        g.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
        p.setBrush(g)
        p.drawEllipse(QRectF(cx - size * 2.4, cy - size * 2.4, size * 4.8, size * 4.8))
        hp = QPainterPath()
        hp.moveTo(cx, cy + size * 0.92)
        hp.cubicTo(cx - size * 1.42, cy - size * 0.08, cx - size * 0.92, cy - size * 1.18, cx, cy - size * 0.35)
        hp.cubicTo(cx + size * 0.92, cy - size * 1.18, cx + size * 1.42, cy - size * 0.08, cx, cy + size * 0.92)
        if glossy:
            hg = QLinearGradient(cx, cy - size, cx, cy + size)
            hg.setColorAt(0.0, QColor(min(255, c.red() + 28), min(255, c.green() + 85), min(255, c.blue() + 70), a))
            hg.setColorAt(0.55, c)
            hg.setColorAt(1.0, QColor(max(0, c.red() - 35), max(0, c.green() - 25), min(255, c.blue() + 20), a))
            p.setBrush(hg)
        else:
            p.setBrush(c)
        p.drawPath(hp)
        if glossy and size >= 4.2:
            p.setBrush(QColor(255, 255, 255, int(a * 0.55)))
            p.drawEllipse(QRectF(cx - size * 0.62, cy - size * 0.60, size * 0.42, size * 0.28))
        p.restore()

    def _draw_star_shape(self, p: QPainter, cx: float, cy: float, r_out: float, rot: float, color: QColor) -> None:
        a = color.alpha()
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        g = QRadialGradient(cx, cy, r_out * 2.2)
        g.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), int(a * 0.45)))
        g.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        p.setBrush(g)
        p.drawEllipse(QRectF(cx - r_out * 2.2, cy - r_out * 2.2, r_out * 4.4, r_out * 4.4))
        star = QPainterPath()
        r_in = r_out * 0.44
        for i in range(10):
            ang = rot + i * (math.pi / 5.0) - math.pi / 2.0
            rad = r_out if i % 2 == 0 else r_in
            px, py = cx + math.cos(ang) * rad, cy + math.sin(ang) * rad
            if i == 0:
                star.moveTo(px, py)
            else:
                star.lineTo(px, py)
        star.closeSubpath()
        sg = QLinearGradient(cx, cy - r_out, cx, cy + r_out)
        sg.setColorAt(0.0, QColor(255, 255, 255, int(a * 0.92)))
        sg.setColorAt(0.45, color)
        sg.setColorAt(1.0, QColor(max(0, color.red() - 35), max(0, color.green() - 35), max(0, color.blue() - 10), a))
        p.setBrush(sg)
        p.drawPath(star)
        p.restore()

    def _draw_blush(self, p: QPainter, cx: float, cy: float, alpha: int = 155) -> None:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        for bx in (cx - 21.0, cx + 21.0):
            by = cy + 3.8
            bg = QRadialGradient(bx, by, 7.2)
            bg.setColorAt(0.0, QColor(255, 92, 148, alpha))
            bg.setColorAt(1.0, QColor(255, 92, 148, 0))
            p.setBrush(bg)
            p.drawEllipse(QRectF(bx - 7.2, by - 4.2, 14.4, 8.4))
        p.restore()

    def _draw_spectrum(self, p: QPainter, cx: float, y_base: float, rainbow: bool = False) -> None:
        """Crisp 15-bar neon audio visualizer at the floor of the wide OLED notch."""
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        n_bars = 15
        bar_w, gap = 2.6, 2.2
        total_w = n_bars * bar_w + (n_bars - 1) * gap
        sx = cx - total_w / 2.0
        half = (n_bars - 1) / 2.0
        for i in range(n_bars):
            dist = abs(i - half) / half
            wt = 1.0 - dist * 0.62
            wave = 0.5 + 0.5 * math.sin(self._phase * 2.8 + i * 0.72)
            amp = max(0.16, (self._smooth_level * 1.25 + wave * 0.42)) * wt
            bh = 2.4 + min(11.5, amp * 11.5)
            bx = sx + i * (bar_w + gap)
            if rainbow:
                hue = int((self._phase * 55.0 + i * 22.0) % 360)
                top_c = QColor.fromHsv(hue, 200, 255, 225)
                bot_c = QColor.fromHsv((hue + 40) % 360, 230, 235, 165)
            else:
                frac = i / max(1, n_bars - 1)
                top_c = QColor(56, 189, 248, 225) if frac < 0.5 else QColor(244, 114, 182, 225)
                bot_c = QColor(129, 140, 248, 160)
            g = QLinearGradient(bx, y_base - bh, bx, y_base)
            g.setColorAt(0.0, top_c)
            g.setColorAt(1.0, bot_c)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(bx, y_base - bh, bar_w, bh), 1.3, 1.3)
        p.restore()

    def _paint_particles(self, p: QPainter) -> None:
        for pt in self._particles:
            age = float(pt["age"])
            life = float(pt["life"])
            frac = max(0.0, min(1.0, age / max(0.1, life)))
            x = float(pt["x"])
            y = float(pt["y"])
            # Smoothly attenuate near widget boundaries so nothing ever looks clipped
            edge_x = max(0.0, min(1.0, min(x - 4.0, (self._VIRTUAL_W - 4.0) - x) / 14.0))
            edge_y = max(0.0, min(1.0, min(y - 3.0, (self._VIRTUAL_H - 3.0) - y) / 10.0))
            alpha = int(245 * math.sin(frac * math.pi) * edge_x * edge_y)
            if alpha <= 4:
                continue
            sz = float(pt["size"])
            base_c: QColor = pt["color"]  # type: ignore[assignment]
            col = QColor(base_c.red(), base_c.green(), base_c.blue(), alpha)
            kind = str(pt["kind"])
            p.save()
            if kind == "heart":
                self._draw_heart_eye(p, x, y, size=sz * 0.68, color=col, glossy=False)
            elif kind == "star":
                self._draw_star_shape(p, x, y, sz * 0.85, frac * 3.0, col)
            elif kind == "confetti":
                p.translate(x, y)
                p.rotate(frac * 240.0)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(-sz * 0.55, -sz * 0.3, sz * 1.1, sz * 0.6), 0.7, 0.7)
            elif kind == "note":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                r_head = max(1.4, sz * 0.42)
                if pt.get("beamed"):
                    p.drawEllipse(QPointF(x - 2.6, y + 1.8), r_head, r_head * 0.76)
                    p.drawEllipse(QPointF(x + 2.2, y + 1.1), r_head, r_head * 0.76)
                    p.setPen(QPen(col, 1.15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawLine(QPointF(x - 1.5, y + 1.6), QPointF(x - 1.5, y - 3.6))
                    p.drawLine(QPointF(x + 3.3, y + 0.9), QPointF(x + 3.3, y - 4.3))
                    p.drawLine(QPointF(x - 1.5, y - 3.6), QPointF(x + 3.3, y - 4.3))
                else:
                    p.drawEllipse(QPointF(x - r_head * 0.45, y + r_head * 0.8), r_head, r_head * 0.78)
                    p.setPen(QPen(col, max(1.05, sz * 0.26), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    sx = x + r_head * 0.38
                    p.drawLine(QPointF(sx, y + r_head * 0.7), QPointF(sx, y - sz * 1.35))
                    flag = QPainterPath()
                    flag.moveTo(sx, y - sz * 1.35)
                    flag.quadTo(sx + sz * 0.85, y - sz * 0.85, sx + sz * 0.45, y - sz * 0.35)
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawPath(flag)
            elif kind == "zzz":
                f = p.font()
                f.setPointSizeF(5.5 + frac * 3.0)
                f.setBold(True)
                p.setFont(f)
                p.setPen(col)
                p.drawText(QRectF(x - 5, y - 5, 11, 11), Qt.AlignmentFlag.AlignCenter, "Z")
            elif kind in {"qmark", "bang"}:
                f = p.font()
                f.setPointSizeF(7.2)
                f.setBold(True)
                p.setFont(f)
                p.setPen(col)
                p.drawText(QRectF(x - 5, y - 6, 10, 12), Qt.AlignmentFlag.AlignCenter, "?" if kind == "qmark" else "!")
            elif kind == "tear":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawEllipse(QRectF(x - 1.3, y - 1.8, 2.6, 3.6))
            else:
                sp = QPainterPath()
                sp.moveTo(x, y - sz)
                sp.quadTo(x + 0.5, y - 0.5, x + sz, y)
                sp.quadTo(x + 0.5, y + 0.5, x, y + sz)
                sp.quadTo(x - 0.5, y + 0.5, x - sz, y)
                sp.quadTo(x - 0.5, y - 0.5, x, y - sz)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawPath(sp)
            p.restore()

    def _paint_outfit(self, p: QPainter, cx: float, cy: float) -> None:
        if self._state == "closed":
            return
        if self._outfit == "headphones":
            p.save()
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#38BDF8"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(cx - 27.0, cy - 20.0, 54.0, 32.0), 10 * 16, 160 * 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0EA5E9"))
            p.drawRoundedRect(QRectF(cx - 30.0, cy - 7.5, 6.4, 15.0), 3.0, 3.0)
            p.drawRoundedRect(QRectF(cx + 23.6, cy - 7.5, 6.4, 15.0), 3.0, 3.0)
            p.restore()
        elif self._outfit == "shades":
            p.save()
            p.setBrush(QColor(15, 23, 42, 220))
            p.setPen(QPen(QColor("#94A3B8"), 1.6))
            p.drawRoundedRect(QRectF(cx - 23.0, cy - 8.2, 18.0, 13.5), 3.8, 3.8)
            p.drawRoundedRect(QRectF(cx + 5.0, cy - 8.2, 18.0, 13.5), 3.8, 3.8)
            p.drawLine(QPointF(cx - 5.0, cy - 2.5), QPointF(cx + 5.0, cy - 2.5))
            p.setPen(QPen(QColor(255, 255, 255, 120), 1.3))
            p.drawLine(QPointF(cx - 19.0, cy - 4.8), QPointF(cx - 12.5, cy + 2.0))
            p.drawLine(QPointF(cx + 9.0, cy - 4.8), QPointF(cx + 15.5, cy + 2.0))
            p.restore()
        elif self._outfit == "glasses":
            p.save()
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#E2E8F0"), 1.7))
            p.drawEllipse(QRectF(cx - 22.0, cy - 8.2, 16.5, 16.5))
            p.drawEllipse(QRectF(cx + 5.5, cy - 8.2, 16.5, 16.5))
            p.drawLine(QPointF(cx - 5.5, cy - 0.5), QPointF(cx + 5.5, cy - 0.5))
            p.restore()
        elif self._outfit == "bow":
            p.save()
            bx, by = cx + 19.5, cy - 14.5
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#F472B6"))
            left_w = QPainterPath()
            left_w.moveTo(bx, by)
            left_w.lineTo(bx - 8.0, by - 5.0)
            left_w.lineTo(bx - 8.0, by + 5.0)
            left_w.closeSubpath()
            right_w = QPainterPath()
            right_w.moveTo(bx, by)
            right_w.lineTo(bx + 8.0, by - 5.0)
            right_w.lineTo(bx + 8.0, by + 5.0)
            right_w.closeSubpath()
            p.drawPath(left_w)
            p.drawPath(right_w)
            p.setBrush(QColor("#FB7185"))
            p.drawEllipse(QPointF(bx, by), 2.5, 2.5)
            p.restore()
        elif self._outfit == "cat_ears":
            p.save()
            p.setPen(QPen(QColor("#F472B6"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor(244, 114, 182, 62))
            for sgn in (-1, 1):
                ear = QPainterPath()
                ear.moveTo(cx + sgn * 10.5, cy - 14.5)
                ear.lineTo(cx + sgn * 20.0, cy - 24.0)
                ear.lineTo(cx + sgn * 23.5, cy - 12.0)
                ear.closeSubpath()
                p.drawPath(ear)
            p.restore()
        elif self._outfit == "crown":
            p.save()
            cr = QPainterPath()
            cr.moveTo(cx - 11.0, cy - 14.5)
            cr.lineTo(cx - 13.0, cy - 23.5)
            cr.lineTo(cx - 5.5, cy - 18.5)
            cr.lineTo(cx, cy - 25.0)
            cr.lineTo(cx + 5.5, cy - 18.5)
            cr.lineTo(cx + 13.0, cy - 23.5)
            cr.lineTo(cx + 11.0, cy - 14.5)
            cr.closeSubpath()
            p.setPen(QPen(QColor("#FDE047"), 1.3))
            p.setBrush(QColor("#FACC15"))
            p.drawPath(cr)
            p.restore()
        elif self._outfit == "halo":
            p.save()
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#FDE68A"), 2.3))
            p.drawEllipse(QRectF(cx - 15.0, cy - 24.5, 30.0, 6.4))
            p.restore()
        elif self._outfit == "party_hat":
            p.save()
            hat = QPainterPath()
            hat.moveTo(cx + 5.0, cy - 13.5)
            hat.lineTo(cx + 14.5, cy - 25.5)
            hat.lineTo(cx + 22.0, cy - 12.0)
            hat.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#A78BFA"))
            p.drawPath(hat)
            p.setBrush(QColor("#FACC15"))
            p.drawEllipse(QPointF(cx + 14.5, cy - 25.5), 2.5, 2.5)
            p.restore()

    def _paint_emotion_face(self, p: QPainter, cx: float, cy: float, emo: str) -> None:
        ec = self._oled_color()
        accent = self._EMOTION_ACCENTS.get(emo, ec)
        p.setPen(Qt.PenStyle.NoPen)

        # Wide smooth oval ambient bloom fading to 0 well inside widget margins
        aura_rx, aura_ry = 48.0, 22.0
        aura = QRadialGradient(cx, cy, aura_rx)
        if emo == "dancing":
            hue = int((self._phase * 52.0) % 360)
            dyna = QColor.fromHsv(hue, 220, 255)
            aura.setColorAt(0.0, QColor(dyna.red(), dyna.green(), dyna.blue(), 82))
            aura.setColorAt(0.6, QColor(dyna.red(), dyna.green(), dyna.blue(), 26))
            aura.setColorAt(1.0, QColor(dyna.red(), dyna.green(), dyna.blue(), 0))
            accent = dyna
        else:
            aura.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 72))
            aura.setColorAt(0.6, QColor(accent.red(), accent.green(), accent.blue(), 22))
            aura.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        p.setBrush(aura)
        p.drawEllipse(QRectF(cx - aura_rx, cy - aura_ry, aura_rx * 2.0, aura_ry * 2.0))

        eye_sep = 19.5
        if emo == "love":
            bob = -abs(math.sin(self._phase * 2.5)) * 1.8
            pulse = 10.6 + 1.0 * abs(math.sin(self._phase * 3.0))
            self._draw_blush(p, cx, cy + bob + 2.5, alpha=155)
            self._draw_heart_eye(p, cx - eye_sep + self._look_x * 0.4, cy - 2.6 + bob, pulse)
            self._draw_heart_eye(p, cx + eye_sep + self._look_x * 0.4, cy - 2.6 + bob, pulse)
            m = QPainterPath()
            m.moveTo(cx - 6.8, cy + 9.2 + bob)
            m.quadTo(cx - 3.4, cy + 13.0 + bob, cx, cy + 9.6 + bob)
            m.quadTo(cx + 3.4, cy + 13.0 + bob, cx + 6.8, cy + 9.2 + bob)
            p.setPen(QPen(QColor("#FDA4AF"), 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(m)

        elif emo == "singing":
            self._draw_spectrum(p, cx, cy + 23.0, rainbow=False)
            beat = abs(math.sin(self._phase * 3.1))
            sway_x = math.sin(self._phase * 1.55) * 2.4
            bounce_y = -beat * 2.2 - 3.5
            eye_col = self._oled_color(QColor("#22E8FF"))
            fx = cx - 6.0 + sway_x
            self._paint_cozmo_eye(p, fx - 17.5, cy - 3.5 + bounce_y, 22.0, 11.5, eye_col, side=-1, arch_curve=8.5 + beat * 2.0)
            self._paint_cozmo_eye(p, fx + 17.5, cy - 3.5 + bounce_y, 22.0, 11.5, eye_col, side=1, arch_curve=8.5 + beat * 2.0)
            vocal = max(self._smooth_level * 1.25, 0.30 + 0.55 * abs(math.sin(self._phase * 3.9)))
            mw = 8.4 + vocal * 6.2
            mh = 4.0 + vocal * 7.6
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QRectF(fx - mw / 2.0, cy + 4.2 + bounce_y * 0.5, mw, mh))
            p.setBrush(QColor("#FB7185"))
            p.drawEllipse(QRectF(fx - mw * 0.28, cy + 4.2 + mh * 0.4 + bounce_y * 0.5, mw * 0.56, mh * 0.45))
            mic_sway = math.sin(self._phase * 2.2) * 14.0 - 12.0
            self._draw_mic_hand(p, cx + 28.0 + sway_x * 0.5, cy + 3.0 + bounce_y * 0.4, mic_sway, vocal)

        elif emo == "dancing":
            self._draw_spectrum(p, cx, cy + 23.0, rainbow=True)
            hop = -abs(math.sin(self._phase * 3.5)) * 2.6 - 3.0
            groove_x = math.sin(self._phase * 1.75) * 4.0
            eye_c = accent
            self._paint_cozmo_eye(p, cx - eye_sep + groove_x, cy - 2.5 + hop, 24.0, 12.5, eye_c, side=-1, arch_curve=9.5)
            self._paint_cozmo_eye(p, cx + eye_sep + groove_x, cy - 2.5 + hop, 24.0, 12.5, eye_c, side=1, arch_curve=9.5)
            sm = QPainterPath()
            sm.moveTo(cx - 7.5 + groove_x, cy + 5.8 + hop)
            sm.quadTo(cx + groove_x, cy + 12.5 + hop, cx + 7.5 + groove_x, cy + 5.8 + hop)
            p.setPen(QPen(QColor("#FFFFFF"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(sm)

        elif emo in {"happy", "glee", "excited"}:
            bob = -abs(math.sin(self._phase * 2.6)) * 2.0
            curve = 10.5 if emo == "glee" else (9.5 if emo == "excited" else 8.0)
            h_eye = 13.5 if emo == "excited" else 11.5
            self._paint_cozmo_eye(p, cx - eye_sep, cy + bob, 26.5, h_eye, ec, side=-1, arch_curve=curve)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + bob, 26.5, h_eye, ec, side=1, arch_curve=curve)

        elif emo == "angry":
            shake = math.sin(self._phase * 8.0) * 0.7
            col = QColor("#EF4444") if self._eye_color == QColor("#FFFFFF") else ec
            self._paint_cozmo_eye(p, cx - eye_sep + shake, cy, 26.5, 22.0, col, side=-1, top_in=10.5, top_out=1.0, bot_in=2.0)
            self._paint_cozmo_eye(p, cx + eye_sep + shake, cy, 26.5, 22.0, col, side=1, top_in=10.5, top_out=1.0, bot_in=2.0)

        elif emo == "furious":
            shake = math.sin(self._phase * 10.0) * 0.9
            col = QColor("#EF4444")
            self._paint_cozmo_eye(p, cx - eye_sep + shake, cy, 27.5, 23.0, col, side=-1, top_in=13.0, top_out=0.0, bot_in=3.5)
            self._paint_cozmo_eye(p, cx + eye_sep + shake, cy, 27.5, 23.0, col, side=1, top_in=13.0, top_out=0.0, bot_in=3.5)

        elif emo in {"sad", "despair"}:
            bob = math.sin(self._phase * 1.4) * 0.8
            col = self._oled_color(QColor("#60A5FA"))
            h_s = 16.5 if emo == "sad" else 22.0
            self._paint_cozmo_eye(p, cx - eye_sep, cy + 2.0 + bob, 26.5, h_s, col, side=-1, top_in=0.5, top_out=9.5)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 2.0 + bob, 26.5, h_s, col, side=1, top_in=0.5, top_out=9.5)

        elif emo in {"worried", "scared"}:
            quiv = math.sin(self._phase * 11.0) * 0.8 if emo == "scared" else 0.0
            h_w = 27.5 if emo == "scared" else 23.0
            self._paint_cozmo_eye(p, cx - eye_sep + quiv, cy, 27.5, h_w, ec, side=-1, top_in=0.5, top_out=6.0)
            self._paint_cozmo_eye(p, cx + eye_sep + quiv, cy, 27.5, h_w, ec, side=1, top_in=0.5, top_out=6.0)

        elif emo in {"annoyed", "skeptic", "suspicious"}:
            if emo == "skeptic":
                self._paint_cozmo_eye(p, cx - eye_sep, cy, 26.5, 23.5, ec, side=-1)
                self._paint_cozmo_eye(p, cx + eye_sep, cy + 1.5, 26.5, 18.5, ec, side=1, top_in=8.0, top_out=0.5)
            else:
                self._paint_cozmo_eye(p, cx - eye_sep, cy + 1.5, 27.0, 12.0, ec, side=-1, top_in=2.5)
                self._paint_cozmo_eye(p, cx + eye_sep, cy + 0.5, 27.0, 14.5, ec, side=1, top_out=2.5)

        elif emo in {"bored", "unimpressed"}:
            self._paint_cozmo_eye(p, cx - eye_sep, cy + 3.5, 27.0, 11.5, ec, side=-1, top_in=2.0, top_out=2.0)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 3.5, 27.0, 11.5, ec, side=1, top_in=2.0, top_out=2.0)

        elif emo == "focused":
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 27.5, 13.5, ec, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 27.5, 13.5, ec, side=1)

        elif emo in {"surprised", "awe"}:
            pulse = 1.8 * math.sin(self._phase * 3.8)
            w_s = 30.0 + pulse * 0.6
            h_s = (31.0 if emo == "awe" else 28.5) + pulse
            self._paint_cozmo_eye(p, cx - 20.5, cy, w_s, h_s, ec, side=-1)
            self._paint_cozmo_eye(p, cx + 20.5, cy, w_s, h_s, ec, side=1)

        elif emo in {"wink", "wink_left", "wink_right"}:
            right_closed = emo == "wink_right"
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 26.5, 24.0, ec, side=-1, slit=0.0 if right_closed else 0.94)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 26.5, 24.0, ec, side=1, slit=0.94 if right_closed else 0.0)

        elif emo == "sleepy":
            sway = math.sin(self._phase * 0.9) * 1.1
            col = self._oled_color(QColor("#A5B4FC"))
            self._paint_cozmo_eye(p, cx - eye_sep, cy + 4.0 + sway, 27.0, 8.0, col, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 4.0 + sway, 27.0, 8.0, col, side=1)

        elif emo == "battery":
            col = QColor("#34D399")
            p.setPen(QPen(col, 2.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(cx - 20.0, cy - 11.0, 36.0, 22.0), 4.0, 4.0)
            p.setBrush(col)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(cx + 16.5, cy - 5.0, 4.0, 10.0), 1.5, 1.5)
            bars = 1 + int((self._phase * 1.4) % 4)
            for b in range(bars):
                p.drawRoundedRect(QRectF(cx - 16.0 + b * 7.6, cy - 7.0, 5.6, 14.0), 1.5, 1.5)

        elif emo == "warning":
            col = QColor("#FACC15")
            tri = QPainterPath()
            tri.moveTo(cx, cy - 15.0)
            tri.lineTo(cx + 17.0, cy + 13.0)
            tri.lineTo(cx - 17.0, cy + 13.0)
            tri.closeSubpath()
            p.setPen(QPen(col, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(QColor(250, 204, 21, 35))
            p.drawPath(tri)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(cx - 1.5, cy - 6.0, 3.0, 9.5), 1.5, 1.5)
            p.drawEllipse(QPointF(cx, cy + 7.5), 1.8, 1.8)

        elif emo in {"weather_sun", "weather_rain", "weather_snow"}:
            self._draw_weather_fx(p, cx, cy, emo)
            if emo == "weather_sun":
                self._paint_cozmo_eye(p, cx - eye_sep - 4.0, cy, 18.0, 10.0, QColor("#FDE047"), side=-1, arch_curve=7.2)
                self._paint_cozmo_eye(p, cx + eye_sep - 4.0, cy, 18.0, 10.0, QColor("#FDE047"), side=1, arch_curve=7.2)
            elif emo == "weather_rain":
                self._paint_cozmo_eye(p, cx - eye_sep, cy, 19.0, 13.5, QColor("#38BDF8"), side=-1, top_in=0.5, top_out=5.0)
                self._paint_cozmo_eye(p, cx + eye_sep, cy, 19.0, 13.5, QColor("#38BDF8"), side=1, top_in=0.5, top_out=5.0)
            else:
                shv = math.sin(self._phase * 12.0) * 0.9
                self._paint_cozmo_eye(p, cx - eye_sep + shv, cy, 18.5, 14.0, QColor("#BAE6FD"), side=-1, top_in=2.0)
                self._paint_cozmo_eye(p, cx + eye_sep + shv, cy, 18.5, 14.0, QColor("#BAE6FD"), side=1, top_in=2.0)

        elif emo == "celebrate":
            rot = self._phase * 0.85
            bob = -abs(math.sin(self._phase * 2.8)) * 2.0
            self._draw_star_shape(p, cx - eye_sep, cy - 2.0 + bob, 8.2, rot, QColor("#FACC15"))
            self._draw_star_shape(p, cx + eye_sep, cy - 2.0 + bob, 8.2, -rot, QColor("#38BDF8"))

        elif emo == "cool":
            bob = math.sin(self._phase * 1.6) * 1.0
            p.setBrush(QColor("#0B1220"))
            p.setPen(QPen(QColor("#38BDF8"), 1.8))
            p.drawRoundedRect(QRectF(cx - eye_sep - 9.0, cy - 8.5 + bob, 18.0, 13.5), 3.6, 3.6)
            p.drawRoundedRect(QRectF(cx + eye_sep - 9.0, cy - 8.5 + bob, 18.0, 13.5), 3.6, 3.6)
            p.drawLine(QPointF(cx - eye_sep + 9.0, cy - 3.0 + bob), QPointF(cx + eye_sep - 9.0, cy - 3.0 + bob))
            glint = ((self._phase * 0.8) % 2.0) - 0.5
            if 0.0 <= glint <= 1.0:
                p.setPen(QPen(QColor(255, 255, 255, 200), 2.2))
                gx = cx - 20.0 + glint * 38.0
                p.drawLine(QPointF(gx, cy - 7.0 + bob), QPointF(gx + 4.4, cy + 3.0 + bob))

        elif emo == "shy":
            self._draw_blush(p, cx, cy + 1.0, alpha=195)
            self._paint_cozmo_eye(p, cx - eye_sep - 3.0, cy - 1.5, 17.5, 14.5, QColor("#F9A8D4"), side=-1, bot_in=2.0)
            self._paint_cozmo_eye(p, cx + eye_sep - 3.0, cy - 1.5, 17.5, 14.5, QColor("#F9A8D4"), side=1, bot_in=2.0)

        elif emo == "confused":
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 1.5, 21.0, 19.5, QColor("#C084FC"), side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 1.0, 18.0, 10.5, QColor("#C084FC"), side=1, top_in=3.0)

        elif emo == "magic":
            bob = math.sin(self._phase * 2.1) * 1.6
            self._draw_star_shape(p, cx - eye_sep, cy - 2.0 + bob, 7.6, self._phase * 0.6, QColor("#C4B5FD"))
            self._draw_star_shape(p, cx + eye_sep, cy - 2.0 + bob, 7.6, -self._phase * 0.6, QColor("#7DD3FC"))

        elif emo == "breathe":
            br = 0.5 - 0.5 * math.cos(self._phase * 0.82)
            for ring_i, alpha_k in ((1.0, 1.0), (0.72, 0.55)):
                rad = (11.0 + br * 15.0) * ring_i
                p.setPen(QPen(QColor(52, 211, 153, int((90 + 135 * br) * alpha_k)), 1.9))
                p.setBrush(QColor(52, 211, 153, int((20 + 34 * br) * alpha_k)))
                p.drawEllipse(QPointF(cx, cy), rad, rad)
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 22.0, 8.0, QColor("#6EE7B7"), side=-1, arch_curve=5.5)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 22.0, 8.0, QColor("#6EE7B7"), side=1, arch_curve=5.5)

        elif emo in {"dizzy", "hypnotized"}:
            col = QColor("#C084FC") if emo == "dizzy" else QColor("#A78BFA")
            for ex, spin_dir in ((cx - eye_sep, 1.0), (cx + eye_sep, -1.0)):
                p.save()
                p.translate(ex, cy)
                p.rotate(math.degrees(self._phase * 2.4 * spin_dir))
                p.setPen(QPen(col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                sp = QPainterPath()
                for step_i in range(28):
                    th = step_i * 0.36
                    rr = step_i * 0.44
                    px, py = math.cos(th) * rr, math.sin(th) * rr
                    if step_i == 0:
                        sp.moveTo(px, py)
                    else:
                        sp.lineTo(px, py)
                p.drawPath(sp)
                p.restore()

        elif emo == "laser":
            col = QColor("#F43F5E")
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 2.0, 26.0, 18.0, col, side=-1, top_in=8.5, top_out=1.0)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 2.0, 26.0, 18.0, col, side=1, top_in=8.5, top_out=1.0)
            pulse_l = 0.6 + 0.4 * math.sin(self._phase * 6.0)
            for ex in (cx - eye_sep, cx + eye_sep):
                p.setPen(QPen(QColor(251, 113, 133, int(190 * pulse_l)), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(ex, cy + 2.0), QPointF(ex + (ex - cx) * 0.45, cy + 24.0))
                p.setPen(QPen(QColor("#FFFFFF"), 1.3))
                p.drawLine(QPointF(ex, cy + 2.0), QPointF(ex + (ex - cx) * 0.45, cy + 24.0))

        elif emo == "demon":
            col = QColor("#EF4444")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#B91C1C"))
            for sgn in (-1, 1):
                horn = QPainterPath()
                horn.moveTo(cx + sgn * 14.0, cy - 13.0)
                horn.quadTo(cx + sgn * 28.0, cy - 22.0, cx + sgn * 25.0, cy - 25.0)
                horn.quadTo(cx + sgn * 18.0, cy - 21.0, cx + sgn * 10.0, cy - 15.0)
                horn.closeSubpath()
                p.drawPath(horn)
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 26.0, 20.0, col, side=-1, top_in=11.0, bot_in=2.0)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 26.0, 20.0, col, side=1, top_in=11.0, bot_in=2.0)

        elif emo == "hacker":
            col = QColor("#22C55E")
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 2.0, 25.5, 16.0, col, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 2.0, 25.5, 16.0, col, side=1)
            p.setPen(Qt.PenStyle.NoPen)
            for bx in range(-36, 39, 8):
                bh = 2.0 + 4.5 * abs(math.sin(self._phase * 3.5 + bx * 0.4))
                p.setBrush(QColor(34, 197, 94, 175))
                p.drawRoundedRect(QRectF(cx + bx, cy + 19.0 - bh, 3.0, bh), 1.0, 1.0)

        elif emo == "hero":
            col = QColor("#38BDF8")
            p.setPen(QPen(QColor("#FACC15"), 1.6))
            p.setBrush(QColor(56, 189, 248, 35))
            visor = QPainterPath()
            visor.moveTo(cx - 38.0, cy - 10.0)
            visor.lineTo(cx + 38.0, cy - 10.0)
            visor.lineTo(cx + 31.0, cy + 10.0)
            visor.lineTo(cx, cy + 5.0)
            visor.lineTo(cx - 31.0, cy + 10.0)
            visor.closeSubpath()
            p.drawPath(visor)
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 1.0, 24.0, 13.0, col, side=-1, top_in=3.0)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 1.0, 24.0, 13.0, col, side=1, top_in=3.0)

        elif emo == "kiss":
            self._draw_blush(p, cx, cy + 2.0, alpha=170)
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 2.0, 25.0, 12.0, QColor("#F472B6"), side=-1, arch_curve=9.0)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 2.0, 25.0, 12.0, QColor("#F472B6"), side=1, slit=0.94)
            p.setPen(QPen(QColor("#FB7185"), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            km = QPainterPath()
            km.moveTo(cx - 3.0, cy + 7.5)
            km.quadTo(cx + 1.0, cy + 9.2, cx - 2.0, cy + 10.8)
            km.quadTo(cx + 1.0, cy + 12.2, cx - 3.0, cy + 14.0)
            p.drawPath(km)
            fly = (self._phase * 6.0) % 18.0
            self._draw_heart_eye(p, cx + 10.0 + fly * 1.4, cy + 9.0 - fly * 0.5, 4.2 + fly * 0.15)

        elif emo == "hug":
            bob = math.sin(self._phase * 2.0) * 1.5
            self._draw_blush(p, cx, cy + 2.0 + bob, alpha=175)
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 2.0 + bob, 25.5, 13.0, QColor("#FDBA74"), side=-1, arch_curve=9.5)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 2.0 + bob, 25.5, 13.0, QColor("#FDBA74"), side=1, arch_curve=9.5)
            p.setPen(QPen(QColor("#FB923C"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for sgn in (-1, 1):
                arm = QPainterPath()
                arm.moveTo(cx + sgn * 42.0, cy + 12.0)
                arm.quadTo(cx + sgn * 32.0, cy + 19.0 + bob, cx + sgn * 18.0, cy + 13.0 + bob)
                p.drawPath(arm)

        elif emo == "laugh_cry":
            bob = -abs(math.sin(self._phase * 5.0)) * 2.4
            col = QColor("#22E8FF")
            self._paint_cozmo_eye(p, cx - eye_sep, cy + bob, 24.5, 12.0, col, side=-1, arch_curve=10.5)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + bob, 24.5, 12.0, col, side=1, arch_curve=10.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#60A5FA"))
            for sgn in (-1, 1):
                p.drawEllipse(QPointF(cx + sgn * 34.0, cy + 3.0 + bob), 3.6, 2.3)

        elif emo == "ko":
            sway = math.sin(self._phase * 1.5) * 1.5
            col = QColor("#F87171")
            p.setPen(QPen(col, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for ex in (cx - eye_sep, cx + eye_sep):
                p.drawLine(QPointF(ex - 9.0, cy - 9.0 + sway), QPointF(ex + 9.0, cy + 9.0 + sway))
                p.drawLine(QPointF(ex + 9.0, cy - 9.0 + sway), QPointF(ex - 9.0, cy + 9.0 + sway))

        elif emo == "money":
            col = QColor("#34D399")
            for ex in (cx - eye_sep, cx + eye_sep):
                f = p.font()
                f.setPointSize(20)
                f.setBold(True)
                p.setFont(f)
                p.setPen(col)
                p.drawText(QRectF(ex - 13, cy - 16, 26, 32), Qt.AlignmentFlag.AlignCenter, "$")

        elif emo == "fire":
            col = QColor("#FB923C")
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 2.0, 26.5, 20.0, col, side=-1, top_in=7.5)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 2.0, 26.5, 20.0, col, side=1, top_in=7.5)
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(7):
                fx = cx - 34.0 + i * 11.2
                fh = 6.0 + 6.5 * abs(math.sin(self._phase * 4.5 + i))
                fl = QPainterPath()
                fl.moveTo(fx - 4.0, cy + 24.0)
                fl.quadTo(fx, cy + 24.0 - fh * 1.4, fx + 4.0, cy + 24.0)
                fl.closeSubpath()
                p.setBrush(QColor(249, 115, 22, 185) if i % 2 == 0 else QColor(250, 204, 21, 175))
                p.drawPath(fl)

        elif emo == "sick":
            shv = math.sin(self._phase * 8.0) * 0.9
            col = QColor("#86EFAC")
            self._paint_cozmo_eye(p, cx - eye_sep + shv, cy + 1.0, 24.5, 13.0, col, side=-1, top_in=0.5, top_out=6.5)
            self._paint_cozmo_eye(p, cx + eye_sep + shv, cy + 1.0, 24.5, 13.0, col, side=1, top_in=0.5, top_out=6.5)
            wm = QPainterPath()
            wm.moveTo(cx - 9.0 + shv, cy + 14.0)
            wm.quadTo(cx - 4.5 + shv, cy + 10.5, cx + shv, cy + 14.0)
            wm.quadTo(cx + 4.5 + shv, cy + 17.5, cx + 9.0 + shv, cy + 14.0)
            p.setPen(QPen(col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(wm)

        elif emo == "trophy":
            bob = -abs(math.sin(self._phase * 2.8)) * 2.0
            self._paint_cozmo_eye(p, cx - eye_sep, cy + 2.0 + bob, 25.0, 12.0, QColor("#FDE047"), side=-1, arch_curve=9.5)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 2.0 + bob, 25.0, 12.0, QColor("#FDE047"), side=1, arch_curve=9.5)
            cr = QPainterPath()
            cr.moveTo(cx - 9.0, cy - 11.0 + bob)
            cr.lineTo(cx - 11.0, cy - 20.0 + bob)
            cr.lineTo(cx - 4.5, cy - 15.0 + bob)
            cr.lineTo(cx, cy - 22.0 + bob)
            cr.lineTo(cx + 4.5, cy - 15.0 + bob)
            cr.lineTo(cx + 11.0, cy - 20.0 + bob)
            cr.lineTo(cx + 9.0, cy - 11.0 + bob)
            cr.closeSubpath()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FACC15"))
            p.drawPath(cr)

        elif emo == "curious_tilt":
            p.save()
            p.translate(cx, cy)
            p.rotate(-7.0)
            p.translate(-cx, -cy)
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 1.0, 27.5, 25.0, QColor("#C084FC"), side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 2.0, 23.0, 14.0, QColor("#C084FC"), side=1, top_in=4.0)
            p.restore()

        elif emo == "peek":
            self._paint_cozmo_eye(p, cx - eye_sep, cy - 4.0, 24.0, 14.0, ec, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy - 4.0, 24.0, 14.0, ec, side=1)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#0F172A"))
            p.drawRoundedRect(QRectF(cx - 38.0, cy + 3.0, 76.0, 20.0), 6.0, 6.0)

        elif emo in {"look_left", "look_right", "look_up", "look_down"}:
            dx = -12.0 if emo == "look_left" else (12.0 if emo == "look_right" else 0.0)
            dy = -7.0 if emo == "look_up" else (7.0 if emo == "look_down" else 0.0)
            self._paint_cozmo_eye(p, cx - eye_sep + dx, cy + dy, 25.0, 23.0, ec, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep + dx, cy + dy, 25.0, 23.0, ec, side=1)

        elif emo == "idea":
            self._paint_cozmo_eye(p, cx - eye_sep, cy + 3.0, 25.5, 22.0, QColor("#FEF08A"), side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy + 3.0, 25.5, 22.0, QColor("#FEF08A"), side=1)
            pulse_i = 0.7 + 0.3 * math.sin(self._phase * 4.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(253, 224, 71, int(235 * pulse_i)))
            p.drawEllipse(QPointF(cx, cy - 16.0), 5.0, 5.2)
            p.setBrush(QColor("#94A3B8"))
            p.drawRoundedRect(QRectF(cx - 2.2, cy - 11.2, 4.4, 2.8), 1.0, 1.0)

        elif emo == "coffee":
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 24.0, 13.0, QColor("#FDE68A"), side=-1, arch_curve=7.0)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 24.0, 13.0, QColor("#FDE68A"), side=1, arch_curve=7.0)
            p.setPen(QPen(QColor(253, 230, 138, 175), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for bx in (-10.0, 0.0, 10.0):
                off = math.sin(self._phase * 2.4 + bx) * 2.2
                stm = QPainterPath()
                stm.moveTo(cx + bx, cy - 12.0)
                stm.quadTo(cx + bx + off, cy - 17.0, cx + bx - off * 0.5, cy - 22.0)
                p.drawPath(stm)

        elif emo == "radar":
            col = QColor("#22E8FF")
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 26.0, 11.0, col, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 26.0, 11.0, col, side=1)
            scan_x = cx + math.sin(self._phase * 2.2) * 34.0
            p.setPen(QPen(QColor(34, 232, 255, 220), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(scan_x, cy - 12.0), QPointF(scan_x, cy + 12.0))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        emo = self._active_emotion()

        if self.framed:
            pill = QRectF(1.5, 1.5, w - 3.0, h - 3.0)
            p.setBrush(QColor("#0B0C10"))
            if emo and emo in self._EMOTION_ACCENTS:
                ac = self._EMOTION_ACCENTS[emo]
                rim_color = QColor(ac.red(), ac.green(), ac.blue(), 175)
            else:
                rim_color = {
                    "listening": QColor(249, 115, 22, 135),
                    "thinking": QColor(167, 139, 250, 140),
                    "speaking": QColor(56, 189, 248, 130),
                }.get(self._state, QColor(255, 255, 255, 36))
            p.setPen(QPen(rim_color, 1.25))
            rad = min(22.0, (h - 3.0) / 2.0)
            p.drawRoundedRect(pill, rad, rad)

        sx = w / self._VIRTUAL_W
        sy = h / self._VIRTUAL_H
        sc = min(sx, sy)
        p.save()
        p.translate(w / 2.0, h / 2.0)
        p.scale(sc, sc)
        p.translate(-self._VIRTUAL_W / 2.0, -self._VIRTUAL_H / 2.0)
        cx, cy = self._VIRTUAL_W / 2.0, self._VIRTUAL_H / 2.0
        eye_sep = 19.5

        if emo:
            self._paint_emotion_face(p, cx, cy, emo)
        elif self._state == "listening":
            p.setPen(Qt.PenStyle.NoPen)
            aura = QRadialGradient(cx, cy + 2.0, 48.0)
            aura.setColorAt(0.0, QColor(249, 115, 22, int(36 + 38 * self._smooth_level)))
            aura.setColorAt(1.0, QColor(249, 115, 22, 0))
            p.setBrush(aura)
            p.drawEllipse(QRectF(cx - 48, cy - 22, 96, 44))

            pulse = min(3.2, self._smooth_level * 3.8)
            eye_y = cy - 6.5 - pulse * 0.5
            eh = 16.5 + pulse * 1.4
            col_l = self._oled_color(QColor("#FDBA74"))
            self._paint_cozmo_eye(p, cx - eye_sep, eye_y, 23.0, eh, col_l, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep, eye_y, 23.0, eh, col_l, side=1)

            bar_w, gap = 3.2, 2.5
            n_b = 11
            start_x = cx - (n_b * bar_w + (n_b - 1) * gap) / 2.0
            half_b = (n_b - 1) / 2.0
            for i in range(n_b):
                wt = 1.0 - (abs(i - half_b) / half_b) * 0.58
                wave_v = 0.5 + 0.5 * math.sin(self._phase * 2.2 + abs(i - half_b) * 0.85)
                amp = max(0.20, self._smooth_level * 1.35 + wave_v * 0.25) * wt
                bh = 3.2 + min(11.5, amp * 11.5)
                col = QColor("#FB923C") if abs(i - half_b) <= 2 else QColor("#F97316")
                p.setBrush(col)
                p.drawRoundedRect(QRectF(start_x + i * (bar_w + gap), cy + 14.0 - bh / 2.0, bar_w, bh), 1.5, 1.5)

        elif self._state == "speaking":
            p.setPen(Qt.PenStyle.NoPen)
            aura = QRadialGradient(cx, cy, 48.0)
            aura.setColorAt(0.0, QColor(56, 189, 248, int(30 + 36 * self._smooth_level)))
            aura.setColorAt(1.0, QColor(56, 189, 248, 0))
            p.setBrush(aura)
            p.drawEllipse(QRectF(cx - 48, cy - 22, 96, 44))

            bounce = self._smooth_level * 1.8
            eye_y = cy - 6.8 + self._look_y * 0.75 - bounce * 0.45
            lx = self._look_x * 0.85
            col_s = self._oled_color()
            self._paint_cozmo_eye(p, cx - eye_sep + lx, eye_y, 23.0, 16.5 + bounce * 0.9, col_s, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep + lx, eye_y, 23.0, 16.5 + bounce * 0.9, col_s, side=1)

            cadence = 0.5 + 0.5 * math.sin(self._phase * 2.55)
            syllable = abs(math.cos(self._phase * 4.2))
            open_amt = max(0.14, min(1.0, self._smooth_level * 0.94 + cadence * 0.24 + syllable * 0.16))
            mw = 13.0 + open_amt * 7.8
            mh = 3.2 + open_amt * 9.8
            my_top = cy + 5.8 + bounce * 0.25
            m_left, m_right = cx - mw / 2.0 + lx * 0.25, cx + mw / 2.0 + lx * 0.25
            mcx = (m_left + m_right) / 2.0

            mg = QRadialGradient(mcx, my_top + mh * 0.48, 18.0)
            mg.setColorAt(0.0, QColor(255, 255, 255, 62))
            mg.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(mg)
            p.drawEllipse(QRectF(mcx - 18, my_top + mh * 0.45 - 12, 36, 24))

            mouth = QPainterPath()
            mouth.moveTo(m_left + 2.6, my_top)
            mouth.lineTo(m_right - 2.6, my_top)
            mouth.quadTo(m_right, my_top, m_right, my_top + 2.4)
            mouth.quadTo(m_right, my_top + mh, mcx, my_top + mh)
            mouth.quadTo(m_left, my_top + mh, m_left, my_top + 2.4)
            mouth.quadTo(m_left, my_top, m_left + 2.6, my_top)
            mouth.closeSubpath()
            p.setBrush(QColor("#FFFFFF"))
            p.drawPath(mouth)

            if open_amt > 0.42:
                p.setBrush(QColor(251, 113, 133, int(145 * (open_amt - 0.35))))
                tw = mw * 0.50
                th = mh * 0.38
                p.drawEllipse(QRectF(mcx - tw / 2.0, my_top + mh - th - 1.0, tw, th))

            if open_amt > 0.55:
                rip_a = int(150 * (open_amt - 0.50))
                p.setPen(QPen(QColor(125, 211, 252, rip_a), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(m_right + 3.0, my_top + 0.5, 4.8, mh - 1.0), -55 * 16, 110 * 16)
                p.drawArc(QRectF(m_left - 7.8, my_top + 0.5, 4.8, mh - 1.0), 125 * 16, 110 * 16)

        elif self._state == "thinking":
            p.setPen(Qt.PenStyle.NoPen)
            aura = QRadialGradient(cx, cy - 1.0, 48.0)
            aura.setColorAt(0.0, QColor(167, 139, 250, 48))
            aura.setColorAt(1.0, QColor(167, 139, 250, 0))
            p.setBrush(aura)
            p.drawEllipse(QRectF(cx - 48, cy - 22, 96, 44))

            gx = math.sin(self._phase * 0.92) * 4.5
            ec_t = self._oled_color(QColor("#A78BFA"))
            self._paint_cozmo_eye(p, cx - eye_sep + gx, cy - 5.2, 22.0, 14.5, ec_t, side=-1)
            self._paint_cozmo_eye(p, cx + eye_sep + gx, cy - 5.2, 22.0, 12.0, ec_t, side=1, top_in=3.5)
            self._draw_gears(p, cx, cy + 13.5, QColor("#C4B5FD"))

        elif self._state == "ready":
            eye_col = self._oled_color()
            rt = max(0.0, min(1.0, self._state_t))
            re_ = 1.0 - (1.0 - rt) ** 3

            if re_ < 0.45:
                self._paint_cozmo_eye(p, cx - eye_sep, cy, 27.0, 24.5, eye_col, side=-1, slit=re_ / 0.45)
            else:
                lift = (re_ - 0.45) / 0.55
                self._paint_cozmo_eye(p, cx - eye_sep, cy, 27.0, 13.0, eye_col, side=-1, arch_curve=9.5 * lift)

            self._paint_cozmo_eye(p, cx + eye_sep, cy, 27.0, 24.5, eye_col, side=1)

        elif self._state == "closed":
            ct = max(0.0, min(1.0, self._state_t))
            close_amt = 1.0 - (1.0 - ct) ** 2.5
            ec = self._oled_color()
            slit_v = 0.94 if close_amt > 0.65 else 0.0
            h_c = max(4.0, 18.0 * (1.0 - close_amt))
            self._paint_cozmo_eye(p, cx - eye_sep, cy, 19.5, h_c, ec, side=-1, slit=slit_v)
            self._paint_cozmo_eye(p, cx + eye_sep, cy, 19.5, h_c, ec, side=1, slit=slit_v)

        else:
            dance_dx = math.sin(self._phase * 1.45) * 2.4 if self._music_dancing else 0.0
            dance_dy = -abs(math.sin(self._phase * 2.9)) * 2.5 if self._music_dancing else 0.0
            if self._music_dancing:
                self._draw_spectrum(p, cx, cy + 23.0, rainbow=True)
            close_amt = math.sin(self._blink_progress * math.pi) ** 1.35 if self._blinking else 0.0
            left_close = close_amt if self._blink_mode in {"both", "left"} else 0.0
            right_close = close_amt if self._blink_mode in {"both", "right"} else 0.0
            lx, ly = self._look_x * 1.4 + dance_dx, self._look_y * 1.15 + dance_dy
            ec = self._oled_color()
            self._paint_cozmo_eye(p, cx - eye_sep + lx, cy + ly, 27.0, max(4.0, 25.0 * (1.0 - left_close * 0.85)), ec, side=-1, slit=left_close)
            self._paint_cozmo_eye(p, cx + eye_sep + lx, cy + ly, 27.0, max(4.0, 25.0 * (1.0 - right_close * 0.85)), ec, side=1, slit=right_close)

        self._paint_particles(p)
        dance_dx_o = math.sin(self._phase * 1.45) * 2.4 if (self._state == "idle" and self._music_dancing) else 0.0
        dance_dy_o = -abs(math.sin(self._phase * 2.9)) * 2.5 if (self._state == "idle" and self._music_dancing) else 0.0
        self._paint_outfit(p, cx + dance_dx_o, cy + dance_dy_o)
        p.restore()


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
_EYE_COLORS = ("#22E8FF", "#FFFFFF", "#38BDF8", "#86EFAC", "#FDE68A", "#F9A8D4", "#FB7185", "#A78BFA")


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
            p.setPen(QPen(QColor(56, 189, 248, 105) if not self.danger else QColor(248, 113, 113, 120), 1.15))
            p.setBrush(QColor(255, 255, 255, 26))
            p.drawRoundedRect(QRectF(2, 1, w - 4, h - 2), 11, 11)

        fg = QColor("#F87171") if self.danger else QColor("#F4F4F5")
        cx, cy = w / 2.0, 18.0
        p.setPen(QPen(fg, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)

        aid = self.action_id
        if aid == "dashboard":
            for dx in (-4.6, 0.9):
                for dy in (-4.6, 0.9):
                    p.drawRoundedRect(QRectF(cx + dx, cy + dy, 3.7, 3.7), 0.9, 0.9)
        elif aid == "history":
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
            p.drawEllipse(QPointF(cx, cy), 5.5, 5.5)
            semi = QPainterPath()
            semi.moveTo(cx, cy - 5.5)
            semi.arcTo(QRectF(cx - 5.5, cy - 5.5, 11.0, 11.0), 90, 180)
            semi.closeSubpath()
            p.setBrush(fg)
            p.drawPath(semi)
        elif aid == "emo_stage":
            p.drawRoundedRect(QRectF(cx - 6.2, cy - 4.6, 12.4, 9.2), 3.0, 3.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#38BDF8"))
            p.drawRoundedRect(QRectF(cx - 3.6, cy - 2.0, 2.2, 3.6), 1.0, 1.0)
            p.drawRoundedRect(QRectF(cx + 1.4, cy - 2.0, 2.2, 3.6), 1.0, 1.0)
        elif aid == "clipboard":
            p.drawRoundedRect(QRectF(cx - 4.6, cy - 4.2, 9.2, 10.0), 1.6, 1.6)
            p.drawRoundedRect(QRectF(cx - 2.4, cy - 6.0, 4.8, 2.4), 0.9, 0.9)
            p.drawLine(QPointF(cx - 2.4, cy - 0.5), QPointF(cx + 2.4, cy - 0.5))
            p.drawLine(QPointF(cx - 2.4, cy + 2.2), QPointF(cx + 1.8, cy + 2.2))
        elif aid == "canvas":
            p.drawRoundedRect(QRectF(cx - 6.2, cy - 4.6, 12.4, 9.2), 1.8, 1.8)
            p.drawLine(QPointF(cx, cy - 4.6), QPointF(cx, cy + 4.6))
            p.drawLine(QPointF(cx - 4.0, cy - 1.5), QPointF(cx - 1.5, cy - 1.5))
            p.drawLine(QPointF(cx + 1.5, cy + 1.2), QPointF(cx + 4.2, cy + 1.2))
        elif aid == "xray":
            p.drawRoundedRect(QRectF(cx - 6.0, cy - 4.8, 12.0, 9.6), 2.0, 2.0)
            p.drawEllipse(QPointF(cx - 1.0, cy), 2.8, 2.8)
            p.drawLine(QPointF(cx + 1.2, cy + 1.8), QPointF(cx + 4.4, cy + 4.4))
        elif aid == "jarvis":
            p.setBrush(QColor("#22D3EE"))
            p.drawEllipse(QPointF(cx, cy), 4.2, 4.2)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
        elif aid == "teach":
            p.drawEllipse(QPointF(cx, cy - 1.0), 4.6, 4.6)
            p.drawLine(QPointF(cx - 2.0, cy + 4.8), QPointF(cx + 2.0, cy + 4.8))
        elif aid == "meeting":
            p.drawRoundedRect(QRectF(cx - 6.0, cy - 4.5, 12.0, 8.6), 2.2, 2.2)
            p.setBrush(QColor("#34D399"))
            p.drawEllipse(QPointF(cx, cy - 0.2), 2.1, 2.1)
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
            "notch_outfit": "none",
            "seasonal_looks": "on",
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
            ("dashboard", "Hub", False),
            ("canvas", "Canvas Studio", False),
            ("xray", "X-Ray HUD", False),
            ("jarvis", "Jarvis Live", False),
            ("teach", "Teach Me", False),
            ("history", "History", False),
            ("new_chat", "New chat", False),
            ("clipboard", "Magic Paste", False),
            ("meeting", "Meeting Live", False),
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
            ("exit", "Standby", True),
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

        # Page 1: Look customizer matching Nixi screenshots 2 & 3 (bounded scroll for compact displays)
        p_look_scroll = QScrollArea()
        p_look_scroll.setWidgetResizable(True)
        p_look_scroll.setFrameShape(QFrame.Shape.NoFrame)
        p_look_scroll.setMaximumHeight(330)
        p_look_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        p_look_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollBar:vertical { background: transparent; width: 5px; margin: 2px 0; } "
            "QScrollBar::handle:vertical { background: rgba(255,255,255,55); border-radius: 2.5px; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        p_look = QWidget()
        p_look.setStyleSheet("background: transparent;")
        ll = QVBoxLayout(p_look)
        ll.setContentsMargins(0, 0, 4, 0)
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
        ll.addWidget(self._divider())
        ll.addWidget(
            self._build_choice_row(
                "Outfit",
                "notch_outfit",
                [("None", "none"), ("Headphones", "headphones"), ("Shades", "shades"), ("Glasses", "glasses"), ("Bow", "bow")],
            )
        )
        ll.addWidget(
            self._build_choice_row(
                "More flair",
                "notch_outfit",
                [("Cat Ears", "cat_ears"), ("Crown", "crown"), ("Halo", "halo"), ("Party", "party_hat")],
            )
        )
        ll.addWidget(self._divider())
        ll.addWidget(self._build_choice_row("Seasonal", "seasonal_looks", [("On", "on"), ("Off", "off")]))
        p_look_scroll.setWidget(p_look)
        self.stack.addWidget(p_look_scroll)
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
        self._choice_groups.setdefault(key, []).extend(btns)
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
        self.eyes.set_outfit(self._state.get("notch_outfit", "none"))
        self.eyes.set_seasonal(self._state.get("seasonal_looks", "on") != "off")

    def _update_field(self, key: str, value: str) -> None:
        self._state[key] = value
        self.set_look_state(self._state)
        self.look_changed.emit(dict(self._state))


_CODE_BLOCK_RE = re.compile(r"```([A-Za-z0-9_+-]*)\n?(.*?)```", re.DOTALL)


def _extract_first_code_block(text: str) -> str:
    m = _CODE_BLOCK_RE.search(text or "")
    return m.group(2).strip() if m else ""


def _render_rich_reply_html(text: str) -> str:
    """Format replies cleanly with styled code blocks, inline code, and bold spans."""
    parts: list[str] = []
    pos = 0
    for m in _CODE_BLOCK_RE.finditer(text):
        before = text[pos : m.start()]
        if before:
            parts.append(_format_inline_md(before))
        lang = html.escape(m.group(1).strip() or "code")
        code = html.escape(m.group(2).strip("\r\n"))
        parts.append(
            f"<div style='margin:6px 0;padding:8px 10px;background:rgba(0,0,0,0.48);"
            f"border:1px solid rgba(255,255,255,0.16);border-radius:9px;'>"
            f"<div style='font-size:9px;color:#38BDF8;font-weight:700;margin-bottom:3px;'>{lang.upper()}</div>"
            f"<pre style='margin:0;white-space:pre-wrap;font-family:Consolas,monospace;font-size:11px;color:#E2E8F0;'>{code}</pre>"
            f"</div>"
        )
        pos = m.end()
    tail = text[pos:]
    if tail:
        parts.append(_format_inline_md(tail))
    return "".join(parts)


def _format_inline_md(chunk: str) -> str:
    esc = html.escape(chunk)
    esc = re.sub(
        r"`([^`\n]+)`",
        r"<code style='background:rgba(255,255,255,0.14);padding:1px 4px;border-radius:4px;font-family:Consolas,monospace;color:#7DD3FC;'>\1</code>",
        esc,
    )
    esc = re.sub(r"\*\*([^*\n]+)\*\*", r"<b>\1</b>", esc)
    return esc.replace("\n", "<br/>")


class StickyCardWindow(QFrame):
    """Pinnable floating obsidian glass mini-card spawned from Notch replies or snippets."""

    def __init__(self, title: str, text: str, parent=None) -> None:
        super().__init__(parent)
        self._raw_text = text
        self._drag_off: QPoint | None = None
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(330)
        self.setStyleSheet(
            "StickyCardWindow { background-color: rgba(10, 13, 22, 242); "
            "border: 1px solid rgba(56, 189, 248, 95); border-radius: 16px; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        t_lbl = QLabel(title.upper())
        t_lbl.setStyleSheet("color: #38BDF8; font-size: 9.5px; font-weight: 800; background: transparent; border: none;")
        copy_b = QPushButton("Copy")
        copy_b.setCursor(Qt.CursorShape.PointingHandCursor)
        copy_b.setStyleSheet(
            "QPushButton { background: rgba(255,255,255,20); color:#E4E4E7; border:none; border-radius:7px; padding:2px 8px; font-size:10px; }"
        )
        copy_b.clicked.connect(lambda: (QApplication.clipboard().setText(self._raw_text), copy_b.setText("Copied ✓")))
        close_b = QPushButton("×")
        close_b.setCursor(Qt.CursorShape.PointingHandCursor)
        close_b.setStyleSheet("QPushButton { background: transparent; color:#94A3B8; border:none; font-size:13px; padding:0 4px; }")
        close_b.clicked.connect(self.close)
        hdr.addWidget(t_lbl)
        hdr.addStretch()
        hdr.addWidget(copy_b)
        hdr.addWidget(close_b)
        lay.addLayout(hdr)

        body = QLabel(_render_rich_reply_html(text))
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setStyleSheet("color: #F4F4F5; font-size: 12px; background: transparent; border: none;")
        lay.addWidget(body)
        self.adjustSize()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_off = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_off is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_off)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_off = None

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_rounded_window(self, 16)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        apply_rounded_window(self, 16)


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
    canvas_requested = Signal()
    xray_requested = Signal()
    jarvis_call_requested = Signal()
    teach_me_requested = Signal()
    clipboard_requested = Signal()
    meeting_requested = Signal()
    pocket_requested = Signal()
    drop_action_requested = Signal(str, str)
    magic_paste_requested = Signal(str, str)
    abort_computer_use_requested = Signal()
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
        show_text_replies: bool = False,
    ) -> None:
        super().__init__()
        self._show_text_replies = bool(show_text_replies)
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
        self._raw_reply_text = ""
        self._streaming_buf = ""
        self._sticky_cards: list[StickyCardWindow] = []
        self._dropped_paths: list[str] = []
        self._dropped_text = ""
        self._fg_category = "general"
        self._fg_label = ""
        self._clip_entries: list[dict[str, object]] = []
        self._drag_hover = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        # Keep OS layered window at 1.0 opacity; apply user pill opacity inside paintEvent colors
        # to avoid Windows LWA_ALPHA + UpdateLayeredWindow rectangular glitches on laptop GPUs.
        self._pill_opacity = max(0.30, min(1.0, float(opacity)))

        # Single internal content wrapper so OS window bounds never jerk during 60fps morphs
        self.content_wrap = QWidget(self)
        self.content_wrap.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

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

        self.pin_btn = NotchIconButton("pin", "Pin Notch Open / Auto-Hide", size=24, circled=False)
        self.pin_btn.clicked.connect(self._toggle_pin)
        hb_l.addWidget(self.pin_btn)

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

        # --- Expanded Pure-OLED Home Card (Living Eyes + Status Pill + Quick Actions) ---
        self.home_card = QWidget()
        self.home_card.setVisible(False)
        self.home_card.setMinimumWidth(420)
        hc_outer = QVBoxLayout(self.home_card)
        hc_outer.setContentsMargins(2, 2, 2, 4)
        hc_outer.setSpacing(6)
        self.hero_eyes = NovaCoreWidget(framed=False, scale_mode="hero")
        self.hero_eyes.petted.connect(self._on_petted)
        hc_outer.addWidget(self.hero_eyes, alignment=Qt.AlignmentFlag.AlignHCenter)

        # Compact status + language indicator strip
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(6)
        status_row.addStretch(1)

        self._status_pill = QFrame()
        self._status_pill.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(255,255,255,14), stop:1 rgba(56,189,248,14)); "
            "border: 1px solid rgba(255, 255, 255, 28); border-radius: 11px; }"
        )
        sp_l = QHBoxLayout(self._status_pill)
        sp_l.setContentsMargins(9, 3, 9, 3)
        sp_l.setSpacing(6)
        self._status_dot = QLabel("●")
        self._status_dot.setStyleSheet("color: #34D399; font-size: 9px; background: transparent; border: none;")
        self._home_status_lbl = QLabel("Ready")
        self._home_status_lbl.setStyleSheet(
            "color: #E4E4E7; font-size: 10.5px; font-weight: 600; background: transparent; border: none;"
        )
        self._lang_chip = QLabel("AUTO")
        self._lang_chip.setStyleSheet(
            "color: #38BDF8; font-size: 9.5px; font-weight: 700; background: rgba(56, 189, 248, 22); "
            "border-radius: 5px; padding: 1px 5px;"
        )
        sp_l.addWidget(self._status_dot)
        sp_l.addWidget(self._home_status_lbl)
        sp_l.addWidget(self._lang_chip)
        status_row.addWidget(self._status_pill)
        status_row.addStretch(1)
        hc_outer.addLayout(status_row)

        # Chameleon quick-action translucent chips (adapt to active foreground app!)
        qa_row = QHBoxLayout()
        qa_row.setContentsMargins(0, 0, 0, 0)
        qa_row.setSpacing(5)
        qa_row.addStretch(1)
        qa_css = (
            "QPushButton { background: rgba(255, 255, 255, 14); color: #F1F5F9; "
            "border: 1px solid rgba(255, 255, 255, 28); border-radius: 11px; "
            "padding: 4px 11px; font-size: 10.5px; font-weight: 600; } "
            "QPushButton:hover { background: rgba(56, 189, 248, 42); color: #FFFFFF; "
            "border-color: rgba(56, 189, 248, 175); }"
        )
        self._qa_btns: list[QPushButton] = []
        self._qa_actions: list[Callable[[], None]] = []
        for idx_qa in range(6):
            qb = QPushButton("")
            qb.setCursor(Qt.CursorShape.PointingHandCursor)
            qb.setStyleSheet(qa_css)
            qb.clicked.connect(lambda _=False, i=idx_qa: self._trigger_qa_chip(i))
            self._qa_btns.append(qb)
            qa_row.addWidget(qb)
        qa_row.addStretch(1)
        hc_outer.addLayout(qa_row)
        root.addWidget(self.home_card)
        self.set_foreground_context("general", "")

        inner_card_css = (
            "QFrame#NotchCard { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,15), stop:1 rgba(255,255,255,8)); "
            "border: 1px solid rgba(255, 255, 255, 28); border-radius: 16px; }"
        )

        # --- Inline Spotlight Type Bar ---
        self.text_bar_card = QFrame()
        self.text_bar_card.setObjectName("NotchCard")
        self.text_bar_card.setMinimumWidth(420)
        self.text_bar_card.setVisible(False)
        self.text_bar_card.setStyleSheet(inner_card_css)
        tb_outer = QVBoxLayout(self.text_bar_card)
        tb_outer.setContentsMargins(10, 7, 8, 7)
        tb_outer.setSpacing(6)

        tb_l = QHBoxLayout()
        tb_l.setContentsMargins(0, 0, 0, 0)
        tb_l.setSpacing(7)
        cmd_glyph = QLabel("⌘")
        cmd_glyph.setStyleSheet("color: #38BDF8; font-size: 13px; font-weight: 700; background: transparent; border: none;")
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Ask HeyNova anything (Enter send • ↑↓ history • Esc close)...")
        self.text_input.setStyleSheet(
            "QLineEdit { background: transparent; color: #FFFFFF; border: none; font-size: 12.5px; }"
        )
        self.text_input.returnPressed.connect(self._submit_text_bar)
        self.text_input.textChanged.connect(self._on_type_text_changed)
        self.text_input.installEventFilter(self)
        tb_send = QPushButton("Ask")
        tb_send.setCursor(Qt.CursorShape.PointingHandCursor)
        tb_send.clicked.connect(self._submit_text_bar)
        tb_send.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #38BDF8, stop:1 #6366F1); color: #FFFFFF; border: none; "
            "border-radius: 10px; padding: 5px 14px; font-size: 11px; font-weight: 700; } "
            "QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #7DD3FC, stop:1 #818CF8); }"
        )
        tb_l.addWidget(cmd_glyph)
        tb_l.addWidget(self.text_input, stretch=1)
        tb_l.addWidget(tb_send)
        tb_outer.addLayout(tb_l)

        self.suggest_row_w = QWidget()
        sr_l = QHBoxLayout(self.suggest_row_w)
        sr_l.setContentsMargins(2, 0, 2, 1)
        sr_l.setSpacing(5)
        sug_css = (
            "QPushButton { background: rgba(255, 255, 255, 12); color: #CBD5E1; "
            "border: 1px solid rgba(255, 255, 255, 18); border-radius: 8px; "
            "padding: 2px 8px; font-size: 10px; font-weight: 500; } "
            "QPushButton:hover { background: rgba(56, 189, 248, 36); color: #FFFFFF; border-color: rgba(56, 189, 248, 120); }"
        )
        for sug_lbl, sug_cmd in (
            ("Daily briefing", "daily briefing"),
            ("Disk space", "check disk space"),
            ("Rain sounds", "play rain sounds"),
            ("What's on screen", "what is on my screen"),
        ):
            sb = QPushButton(sug_lbl)
            sb.setCursor(Qt.CursorShape.PointingHandCursor)
            sb.setStyleSheet(sug_css)
            sb.clicked.connect(lambda _=False, cmd=sug_cmd: self._run_suggestion(cmd))
            sr_l.addWidget(sb)
        sr_l.addStretch(1)
        tb_outer.addWidget(self.suggest_row_w)
        root.addWidget(self.text_bar_card)

        # --- Reply Drawer (bounded scroll + Copy + Reply follow-up) ---
        self.drawer = QFrame()
        self.drawer.setObjectName("NotchCard")
        self.drawer.setMinimumWidth(420)
        self.drawer.setMaximumWidth(455)
        self.drawer.setVisible(False)
        self.drawer.setStyleSheet(inner_card_css)
        dl = QVBoxLayout(self.drawer)
        dl.setContentsMargins(12, 9, 10, 10)
        dl.setSpacing(6)
        d_hdr = QHBoxLayout()
        d_tag = QLabel("HEYNOVA")
        d_tag.setStyleSheet("color: #34D399; font-size: 9.5px; font-weight: 700; background: transparent; border: none;")
        d_hdr.addWidget(d_tag)
        d_hdr.addStretch()
        drawer_btn_css = (
            "QPushButton { background: rgba(255, 255, 255, 18); color: #E4E4E7; border: none; "
            "border-radius: 8px; padding: 2px 8px; font-size: 10px; font-weight: 600; } "
            "QPushButton:hover { background: rgba(255, 255, 255, 36); color: #FFFFFF; }"
        )
        reply_again_btn = QPushButton("Reply...")
        reply_again_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reply_again_btn.setStyleSheet(drawer_btn_css)
        reply_again_btn.clicked.connect(self._reply_follow_up)
        self.copy_code_btn = QPushButton("Copy Code")
        self.copy_code_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_code_btn.setStyleSheet(drawer_btn_css)
        self.copy_code_btn.setVisible(False)
        self.copy_code_btn.clicked.connect(self._copy_reply_code)
        pin_card_btn = QPushButton("Pin")
        pin_card_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pin_card_btn.setStyleSheet(drawer_btn_css)
        pin_card_btn.clicked.connect(self._pin_reply_card)
        self.copy_reply_btn = QPushButton("Copy")
        self.copy_reply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_reply_btn.clicked.connect(self._copy_reply)
        self.copy_reply_btn.setStyleSheet(drawer_btn_css)
        close_btn = QPushButton("×")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide_reply)
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #71717A; border: none; padding: 2px 5px; font-size: 13px; } "
            "QPushButton:hover { color: #FFFFFF; }"
        )
        d_hdr.addWidget(reply_again_btn)
        d_hdr.addWidget(self.copy_code_btn)
        d_hdr.addWidget(pin_card_btn)
        d_hdr.addWidget(self.copy_reply_btn)
        d_hdr.addWidget(close_btn)
        dl.addLayout(d_hdr)

        self.reply_scroll = QScrollArea()
        self.reply_scroll.setWidgetResizable(True)
        self.reply_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.reply_scroll.setMaximumHeight(210)
        self.reply_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.reply_scroll.setStyleSheet(
            "QScrollArea { background: transparent; border: none; } "
            "QScrollBar:vertical { background: transparent; width: 5px; margin: 2px 0; } "
            "QScrollBar::handle:vertical { background: rgba(255,255,255,55); border-radius: 2.5px; } "
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
        )
        self.reply_card = QLabel("")
        self.reply_card.setTextFormat(Qt.TextFormat.RichText)
        self.reply_card.setWordWrap(True)
        self.reply_card.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.reply_card.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.reply_card.setStyleSheet("color: #F4F4F5; font-size: 12.5px; background: transparent; border: none;")
        self.reply_scroll.setWidget(self.reply_card)
        dl.addWidget(self.reply_scroll)
        root.addWidget(self.drawer)

        # --- Music + Synced Lyrics Card ---
        self.media_card = QFrame()
        self.media_card.setObjectName("NotchCard")
        self.media_card.setMinimumWidth(420)
        self.media_card.setMaximumWidth(455)
        self.media_card.setVisible(False)
        self.media_card.setStyleSheet(
            "QFrame#NotchCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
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
        self.sw_card.setObjectName("NotchCard")
        self.sw_card.setMinimumWidth(420)
        self.sw_card.setVisible(False)
        self.sw_card.setStyleSheet(inner_card_css)
        swl = QHBoxLayout(self.sw_card)
        swl.setContentsMargins(12, 7, 10, 7)
        swl.setSpacing(8)
        self.sw_lbl = QLabel("Stopwatch • 00:00")
        self.sw_lbl.setStyleSheet("color: #FFFFFF; font-size: 12.5px; font-weight: 600; background: transparent; border: none;")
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
        self.tp_card.setObjectName("NotchCard")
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

        # --- Drag & Drop Shelf Card (AirDrop-style File Tray + Quick AI Actions) ---
        self.drop_card = QFrame()
        self.drop_card.setObjectName("NotchCard")
        self.drop_card.setMinimumWidth(420)
        self.drop_card.setMaximumWidth(455)
        self.drop_card.setVisible(False)
        self.drop_card.setStyleSheet(
            "QFrame#NotchCard { background-color: rgba(14, 165, 233, 24); "
            "border: 1.5px dashed rgba(56, 189, 248, 175); border-radius: 15px; }"
        )
        dr_l = QVBoxLayout(self.drop_card)
        dr_l.setContentsMargins(12, 9, 12, 9)
        dr_l.setSpacing(6)
        dr_hdr = QHBoxLayout()
        dr_tag = QLabel("DROP SHELF")
        dr_tag.setStyleSheet("color: #38BDF8; font-size: 9.5px; font-weight: 800; background: transparent; border: none;")
        self.drop_item_lbl = QLabel("Drop any file, PDF, image, audio, or URL here")
        self.drop_item_lbl.setStyleSheet("color: #F4F4F5; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
        dr_close = QPushButton("×")
        dr_close.setCursor(Qt.CursorShape.PointingHandCursor)
        dr_close.clicked.connect(self._clear_drop_shelf)
        dr_close.setStyleSheet("QPushButton { background: transparent; color: #94A3B8; border: none; font-size: 13px; }")
        dr_hdr.addWidget(dr_tag)
        dr_hdr.addWidget(self.drop_item_lbl, stretch=1)
        dr_hdr.addWidget(dr_close)
        dr_l.addLayout(dr_hdr)
        self.drop_btns_row = QHBoxLayout()
        self.drop_btns_row.setSpacing(5)
        dr_l.addLayout(self.drop_btns_row)
        root.addWidget(self.drop_card)

        # --- Clipboard Studio & Magic Paste Card (Ctrl+Alt+V) ---
        self.clipboard_card = QFrame()
        self.clipboard_card.setObjectName("NotchCard")
        self.clipboard_card.setMinimumWidth(420)
        self.clipboard_card.setMaximumWidth(455)
        self.clipboard_card.setVisible(False)
        self.clipboard_card.setStyleSheet(inner_card_css)
        cb_l = QVBoxLayout(self.clipboard_card)
        cb_l.setContentsMargins(12, 9, 12, 10)
        cb_l.setSpacing(6)
        cb_hdr = QHBoxLayout()
        cb_tag = QLabel("CLIPBOARD STUDIO • MAGIC PASTE")
        cb_tag.setStyleSheet("color: #A78BFA; font-size: 9.5px; font-weight: 800; background: transparent; border: none;")
        cb_close = QPushButton("×")
        cb_close.setCursor(Qt.CursorShape.PointingHandCursor)
        cb_close.clicked.connect(self.hide_clipboard_studio)
        cb_close.setStyleSheet("QPushButton { background: transparent; color: #94A3B8; border: none; font-size: 13px; }")
        cb_hdr.addWidget(cb_tag)
        cb_hdr.addStretch()
        cb_hdr.addWidget(cb_close)
        cb_l.addLayout(cb_hdr)

        self.clip_items_col = QVBoxLayout()
        self.clip_items_col.setSpacing(4)
        cb_l.addLayout(self.clip_items_col)

        mp_row = QHBoxLayout()
        mp_row.setSpacing(4)
        mp_css = (
            "QPushButton { background: rgba(167, 139, 250, 28); color: #E9D5FF; "
            "border: 1px solid rgba(167, 139, 250, 80); border-radius: 8px; padding: 3px 7px; font-size: 10px; font-weight: 600; } "
            "QPushButton:hover { background: rgba(167, 139, 250, 58); color: #FFFFFF; }"
        )
        for mode_id, lbl in (
            ("markdown_table", "Table"),
            ("json", "JSON"),
            ("tsv", "Excel TSV"),
            ("polish", "Fix Text"),
            ("summarize", "Brief"),
        ):
            mb = QPushButton(lbl)
            mb.setCursor(Qt.CursorShape.PointingHandCursor)
            mb.setStyleSheet(mp_css)
            mb.clicked.connect(lambda _=False, m=mode_id: self._trigger_magic_paste(m))
            mp_row.addWidget(mb)
        cb_l.addLayout(mp_row)
        root.addWidget(self.clipboard_card)

        # --- Stealth Meeting & Lecture Copilot Card ---
        self.meeting_card = QFrame()
        self.meeting_card.setObjectName("NotchCard")
        self.meeting_card.setMinimumWidth(420)
        self.meeting_card.setMaximumWidth(455)
        self.meeting_card.setVisible(False)
        self.meeting_card.setStyleSheet(inner_card_css)
        mt_l = QVBoxLayout(self.meeting_card)
        mt_l.setContentsMargins(12, 9, 12, 10)
        mt_l.setSpacing(6)
        mt_hdr = QHBoxLayout()
        mt_tag = QLabel("MEETING COPILOT • STEALTH")
        mt_tag.setStyleSheet("color: #34D399; font-size: 9.5px; font-weight: 800; background: transparent; border: none;")
        mt_ask = QPushButton("Ask...")
        mt_ask.setCursor(Qt.CursorShape.PointingHandCursor)
        mt_ask.setStyleSheet(drawer_btn_css)
        mt_ask.clicked.connect(self.toggle_text_bar)
        mt_stop = QPushButton("Summarize & Stop")
        mt_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        mt_stop.setStyleSheet(
            "QPushButton { background: rgba(239, 68, 68, 45); color: #FCA5A5; border: none; "
            "border-radius: 8px; padding: 2px 8px; font-size: 10px; font-weight: 600; }"
        )
        mt_stop.clicked.connect(lambda: self.text_command_submitted.emit("stop meeting copilot"))
        mt_hdr.addWidget(mt_tag)
        mt_hdr.addStretch()
        mt_hdr.addWidget(mt_ask)
        mt_hdr.addWidget(mt_stop)
        mt_l.addLayout(mt_hdr)
        self.meeting_caption_lbl = QLabel("Listening silently to meeting audio...")
        self.meeting_caption_lbl.setWordWrap(True)
        self.meeting_caption_lbl.setStyleSheet("color: #E2E8F0; font-size: 11.5px; background: transparent; border: none;")
        mt_l.addWidget(self.meeting_caption_lbl)
        root.addWidget(self.meeting_card)

        # --- Autonomous Computer-Use Live Stepper ---
        self.cu_card = QFrame()
        self.cu_card.setObjectName("NotchCard")
        self.cu_card.setMinimumWidth(420)
        self.cu_card.setMaximumWidth(455)
        self.cu_card.setVisible(False)
        self.cu_card.setStyleSheet(
            "QFrame#NotchCard { background-color: rgba(56, 189, 248, 20); "
            "border: 1px solid rgba(56, 189, 248, 95); border-radius: 13px; }"
        )
        cu_l = QHBoxLayout(self.cu_card)
        cu_l.setContentsMargins(12, 7, 10, 7)
        cu_l.setSpacing(8)
        self.cu_lbl = QLabel("Autopilot • Working...")
        self.cu_lbl.setStyleSheet("color: #E0F2FE; font-size: 11.5px; font-weight: 600; background: transparent; border: none;")
        cu_stop = QPushButton("Stop (Esc)")
        cu_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        cu_stop.setStyleSheet(
            "QPushButton { background: #EF4444; color: #FFFFFF; border: none; border-radius: 8px; padding: 3px 9px; font-size: 10px; font-weight: 700; }"
        )
        cu_stop.clicked.connect(self.abort_computer_use_requested.emit)
        cu_l.addWidget(self.cu_lbl, stretch=1)
        cu_l.addWidget(cu_stop)
        root.addWidget(self.cu_card)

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
        self._notch_outfit = str(look.get("notch_outfit") or getattr(self, "_notch_outfit", "none"))
        self._seasonal_looks = str(look.get("seasonal_looks") or getattr(self, "_seasonal_looks", "on"))
        self._song_bar_style = str(look.get("song_bar_style") or self._song_bar_style)
        self._in_bar_style = str(look.get("in_bar_style") or self._in_bar_style)
        self._behind_music = str(look.get("behind_music") or self._behind_music)

        for badge in (self.tucked_eyes, self.hero_eyes, self.focus_eyes, self.menu_panel.eyes):
            badge.set_eye_color(self._eye_color)
            badge.set_outfit(self._notch_outfit)
            badge.set_seasonal(self._seasonal_looks != "off")
        self.media_prog.set_bar_style(self._song_bar_style)
        self.tucked_wave.set_bar_style(self._in_bar_style)
        if self._behind_music == "plain":
            self.media_card.setStyleSheet(
                "QFrame#NotchCard { background: rgba(255, 255, 255, 10); border: 1px solid rgba(255, 255, 255, 18); border-radius: 16px; }"
            )
        else:
            self.media_card.setStyleSheet(
                "QFrame#NotchCard { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, "
                "stop:0 rgba(130, 50, 40, 210), stop:0.55 rgba(30, 24, 30, 232), stop:1 rgba(16, 16, 20, 244)); "
                "border: 1px solid rgba(255, 255, 255, 18); border-radius: 16px; }"
            )
        self.menu_panel.set_look_state(
            {
                "notch_shape": self._notch_shape,
                "notch_color": self._notch_color,
                "eye_color": self._eye_color,
                "notch_outfit": self._notch_outfit,
                "seasonal_looks": self._seasonal_looks,
                "song_bar_style": self._song_bar_style,
                "in_bar_style": self._in_bar_style,
                "behind_music": self._behind_music,
            }
        )
        self._sync_notch_layout(animate=False)
        self.update()

    def _all_eye_badges(self) -> tuple[NovaCoreWidget, ...]:
        return (self.tucked_eyes, self.hero_eyes, self.focus_eyes, self.menu_panel.eyes)

    def trigger_heart_eyes(self, duration_ms: int = 4200) -> None:
        self.trigger_emotion("love", duration_ms=duration_ms)

    def trigger_emotion(
        self,
        emotion: str,
        duration_ms: int = 4200,
        caption: str = "",
        open_stage: bool = False,
        pin_stage: bool = False,
    ) -> None:
        for badge in self._all_eye_badges():
            badge.trigger_emotion(emotion, duration_ms=duration_ms)
        self._hold_after_voice = True
        self._hold_timer.start(max(4200, int(duration_ms) + 800))
        self._sync_notch_layout(animate=True)

    def _on_petted(self) -> None:
        self.trigger_emotion("love", duration_ms=4200)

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
        elif action_id == "canvas":
            self.canvas_requested.emit()
        elif action_id == "xray":
            self.xray_requested.emit()
        elif action_id == "jarvis":
            self.jarvis_call_requested.emit()
        elif action_id == "teach":
            self.teach_me_requested.emit()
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
        elif action_id == "clipboard":
            self.clipboard_requested.emit()
        elif action_id == "meeting":
            self.meeting_requested.emit()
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

    def set_pill_opacity(self, opacity: float) -> None:
        self._pill_opacity = max(0.30, min(1.0, float(opacity)))
        self.update()

    def set_show_text_replies(self, enabled: bool) -> None:
        self._show_text_replies = bool(enabled)
        if not self._show_text_replies and self.drawer.isVisible():
            self.drawer.setVisible(False)
            self._sync_notch_layout(animate=False)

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
                self.drop_card,
                self.clipboard_card,
                self.meeting_card,
                self.cu_card,
                self.menu_panel,
            )
        )

    def _ensure_topmost(self) -> None:
        if sys.platform != "win32":
            return
        try:
            from ctypes import wintypes

            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
            u32.SetWindowPos.restype = wintypes.BOOL
            # HWND_TOPMOST = -1, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            u32.SetWindowPos(wintypes.HWND(int(self.winId())), wintypes.HWND(-1), 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0010)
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
            for badge in self._all_eye_badges():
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
            self.content_wrap.setVisible(not slim_line)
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
        self.content_wrap.setVisible(not (self._fade_content or self._closing_to_slim))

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

        if self._closing_to_slim:
            self.content_wrap.setVisible(False)
        elif self._fade_content:
            self.content_wrap.setVisible(self._anim_progress >= 0.34)
        else:
            self.content_wrap.setVisible(self._cur_h >= 20.0)

        if self._anim_progress >= 1.0:
            self._morph_timer.stop()
            closing_done = self._closing_to_slim
            self._closing_to_slim = False
            tw, th = int(round(self._target_w)), int(round(self._target_h))
            self._cur_w, self._cur_h = float(tw), float(th)
            self.content_wrap.setVisible(not closing_done and th >= 20)
            self._apply_window_geometry(tw, th)
            self.content_wrap.setGeometry(0, 0, tw, th)
        self.update()

    def paintEvent(self, event) -> None:
        """Paint pure-black concave-ear MacBook notch centered inside the animation canvas."""
        p = QPainter(self)
        # Explicitly clear layered alpha surface before painting to prevent rectangular residue
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx = w / 2.0
        nw = max(48.0, min(w, self._cur_w))
        nh = max(12.0, min(h, self._cur_h))

        p.setPen(Qt.PenStyle.NoPen)
        alpha_i = max(76, min(255, int(round(255 * self._pill_opacity))))
        base_col = QColor(self._notch_color)
        base_col.setAlpha(alpha_i)
        top_col = QColor(
            min(255, base_col.red() + 20),
            min(255, base_col.green() + 22),
            min(255, base_col.blue() + 28),
            alpha_i,
        )
        mid_col = QColor(
            min(255, base_col.red() + 6),
            min(255, base_col.green() + 8),
            min(255, base_col.blue() + 12),
            alpha_i,
        )
        surf_grad = QLinearGradient(0, 0, 0, nh)
        surf_grad.setColorAt(0.0, top_col)
        surf_grad.setColorAt(0.28, mid_col)
        surf_grad.setColorAt(1.0, base_col)
        p.setBrush(surf_grad)
        rim_pen = {
            "listening": QPen(QColor(249, 115, 22, 200), 1.65),
            "thinking": QPen(QColor(167, 139, 250, 200), 1.65),
            "speaking": QPen(QColor(56, 189, 248, 195), 1.65),
        }.get(self._badge_state, QPen(QColor(255, 255, 255, 48 if self._hovered or self._pinned_open or self.menu_panel.isVisible() else 0), 1.15))
        active_emo = self.tucked_eyes._active_emotion()
        if self._drag_hover:
            rim_pen = QPen(QColor(34, 211, 238, 235), 2.1)
        elif active_emo:
            if active_emo == "dancing":
                hue = int((self.tucked_eyes._phase * 52.0) % 360)
                ec_rim = QColor.fromHsv(hue, 220, 255, 210)
            else:
                ec_base = self.tucked_eyes._EMOTION_ACCENTS.get(active_emo, QColor(56, 189, 248))
                ec_rim = QColor(ec_base.red(), ec_base.green(), ec_base.blue(), 195)
            rim_pen = QPen(ec_rim, 1.55)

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
        QApplication.clipboard().setText(self._raw_reply_text or self.reply_card.text())
        self.copy_reply_btn.setText("Copied ✓")
        QTimer.singleShot(1500, self.copy_reply_btn, lambda: self.copy_reply_btn.setText("Copy"))

    def _copy_reply_code(self) -> None:
        code = _extract_first_code_block(self._raw_reply_text)
        if code:
            QApplication.clipboard().setText(code)
            self.copy_code_btn.setText("Code ✓")
            QTimer.singleShot(1500, self.copy_code_btn, lambda: self.copy_code_btn.setText("Copy Code"))

    def _pin_reply_card(self) -> None:
        txt = self._raw_reply_text or self.reply_card.text()
        if not txt.strip():
            return
        card = StickyCardWindow("Pinned Note", txt)
        scr = self.screen() or QApplication.primaryScreen()
        if scr is not None:
            ag = scr.availableGeometry()
            off = (len(self._sticky_cards) % 4) * 24
            card.move(ag.right() - card.width() - 24 - off, ag.top() + 56 + off)
        self._sticky_cards.append(card)
        card.destroyed.connect(lambda _o=None, c=card: self._sticky_cards.remove(c) if c in self._sticky_cards else None)
        card.show()

    def set_foreground_context(self, category: str, window_label: str = "") -> None:
        """Adapt Notch quick-action chips dynamically to the active foreground Windows app."""
        if category == self._fg_category and window_label == self._fg_label and self._qa_actions:
            return
        self._fg_category = category
        self._fg_label = window_label
        presets: dict[str, list[tuple[str, str, Callable[[], None]]]] = {
            "code": [
                ("Explain Err", "Explain terminal/editor error on screen", lambda: self.text_command_submitted.emit("look at my screen and explain any error or bug")),
                ("Git Status", "Inspect repository status", lambda: self.text_command_submitted.emit("git status")),
                ("Dictate", "Code-aware Voice Dictation", lambda: self.mode_requested.emit("dictate")),
                ("Type", "Spotlight Command", self.toggle_text_bar),
                ("Paste+", "Clipboard Studio & Magic Paste", self.clipboard_requested.emit),
                ("Hub", "Open HeyNova Hub", self.dashboard_requested.emit),
            ],
            "browser": [
                ("Read Page", "Read & summarize active browser tab", lambda: self.text_command_submitted.emit("summarize the active browser page")),
                ("Tabs", "List open CDP browser tabs", lambda: self.text_command_submitted.emit("list browser tabs")),
                ("Ask", "Voice Command", lambda: self.mode_requested.emit("command")),
                ("Paste+", "Clipboard Studio & Magic Paste", self.clipboard_requested.emit),
                ("Meet", "Meeting / Lecture Copilot", self.meeting_requested.emit),
                ("Hub", "Open HeyNova Hub", self.dashboard_requested.emit),
            ],
            "excel": [
                ("Formula", "Explain selected Excel formula or sheet", lambda: self.text_command_submitted.emit("look at my Excel sheet on screen and help with the formula")),
                ("TSV Paste", "Convert clipboard to Excel TSV & paste", lambda: self.magic_paste_requested.emit("tsv", QApplication.clipboard().text())),
                ("Dictate", "Voice Dictate", lambda: self.mode_requested.emit("dictate")),
                ("Type", "Spotlight Command", self.toggle_text_bar),
                ("Focus 25m", "Focus Timer", lambda: self.text_command_submitted.emit("start a 25 minute focus timer")),
                ("Hub", "Open HeyNova Hub", self.dashboard_requested.emit),
            ],
            "word_mail": [
                ("Rewrite", "AI Rewrite selected text", lambda: self.mode_requested.emit("write")),
                ("Polish", "Polish clipboard text & paste", lambda: self.magic_paste_requested.emit("polish", QApplication.clipboard().text())),
                ("Dictate", "Formal Voice Dictation", lambda: self.mode_requested.emit("dictate")),
                ("Translate", "Translate clipboard to English", lambda: self.text_command_submitted.emit("translate my clipboard to English")),
                ("Paste+", "Magic Paste Studio", self.clipboard_requested.emit),
                ("Hub", "Open HeyNova Hub", self.dashboard_requested.emit),
            ],
            "general": [
                ("Ask", "Voice Command (Ctrl+Alt+Space)", lambda: self.mode_requested.emit("command")),
                ("Type", "Spotlight Type Bar (Ctrl+Alt+K)", self.toggle_text_bar),
                ("Dictate", "Voice Dictation (Ctrl+Alt+D)", lambda: self.mode_requested.emit("dictate")),
                ("Briefing", "Run Daily Briefing", lambda: self.text_command_submitted.emit("daily briefing")),
                ("Paste+", "Clipboard Studio (Ctrl+Alt+V)", self.clipboard_requested.emit),
                ("Hub", "Open HeyNova Hub", self.dashboard_requested.emit),
            ],
        }
        items = presets.get(category, presets["general"])
        self._qa_actions = []
        for btn, (lbl, tip, cb) in zip(self._qa_btns, items):
            btn.setText(lbl)
            btn.setToolTip(tip)
            self._qa_actions.append(cb)

    def _trigger_qa_chip(self, idx: int) -> None:
        if 0 <= idx < len(self._qa_actions):
            self._qa_actions[idx]()

    def _fade_in_widget(self, w: QWidget) -> None:
        # Handled smoothly by FloatingPill._content_fx without nested Qt graphics effects
        return

    def center_top(self) -> None:
        self._custom_pos = False
        self._apply_window_geometry(int(round(self._cur_w)), int(round(self._cur_h)))

    def set_language_badge(self, lang_code: str) -> None:
        code = (lang_code or "auto").strip().upper()
        self._lang_chip.setText("AUTO" if code == "AUTO" else code[:5])

    def set_status(self, mode: str, text: str, badge_state: str = "idle") -> None:
        self._active_mode = mode
        self._badge_state = badge_state
        if badge_state in {"listening", "thinking", "speaking"}:
            self._hold_after_voice = True
            self._hold_timer.stop()
        elif badge_state == "idle" and self._hold_after_voice:
            self._hold_timer.start(5000)
        self.tucked_status.setText("")
        dot_map = {
            "listening": ("#F97316", text or "Listening..."),
            "thinking": ("#A78BFA", text or "Thinking..."),
            "speaking": ("#38BDF8", text or "Speaking..."),
            "idle": ("#34D399", self._fg_label[:22] if self._fg_label else "Ready"),
        }
        dot_col, lbl_txt = dot_map.get(badge_state, ("#34D399", text or "Ready"))
        self._status_dot.setStyleSheet(f"color: {dot_col}; font-size: 9px; background: transparent; border: none;")
        self._home_status_lbl.setText(lbl_txt[:34])
        for badge in self._all_eye_badges():
            badge.set_state(badge_state)
        self._apply_button_styles()
        self._sync_notch_layout()

    def set_audio_level(self, level: float) -> None:
        for badge in self._all_eye_badges():
            badge.set_level(level)

    def _apply_reply_text(self, text: str) -> None:
        self._raw_reply_text = text
        self.copy_code_btn.setVisible(bool(_extract_first_code_block(text)))
        self.reply_card.setText(_render_rich_reply_html(text))
        self.reply_card.adjustSize()
        content_h = self.reply_card.heightForWidth(405)
        if content_h <= 0:
            content_h = self.reply_card.sizeHint().height()
        self.reply_scroll.setFixedHeight(max(26, min(210, content_h + 8)))

    def stream_reply_start(self) -> None:
        if not self._show_text_replies:
            return
        self._streaming_buf = ""
        self._hide_card_timer.stop()
        self._apply_reply_text("...")
        if not self.drawer.isVisible():
            self.drawer.setVisible(True)
        self._sync_notch_layout()

    def stream_reply_chunk(self, delta: str) -> None:
        if not self._show_text_replies:
            return
        self._streaming_buf += delta
        self._apply_reply_text(self._streaming_buf)
        sb = self.reply_scroll.verticalScrollBar()
        sb.setValue(sb.maximum())
        if not self.drawer.isVisible():
            self.drawer.setVisible(True)
            self._sync_notch_layout()

    def stream_reply_finish(self, duration_ms: int = 9000) -> None:
        if not self._show_text_replies:
            return
        if duration_ms > 0:
            if self._hovered or self._pinned_open:
                self._reply_hide_pending = True
            else:
                self._hide_card_timer.start(duration_ms)
        self._sync_notch_layout()

    def show_reply(self, text: str, duration_ms: int = 8000) -> None:
        self._raw_reply_text = text
        if not self._show_text_replies:
            if self.drawer.isVisible():
                self.drawer.setVisible(False)
                self._sync_notch_layout(animate=False)
            return
        self._apply_reply_text(text)
        self.copy_reply_btn.setText("Copy")
        if not self.drawer.isVisible():
            self.drawer.setVisible(True)
            self._fade_in_widget(self.drawer)
        self._sync_notch_layout()
        if duration_ms > 0:
            if self._hovered or self._pinned_open:
                self._reply_hide_pending = True
                self._hide_card_timer.stop()
            else:
                self._reply_hide_pending = False
                self._hide_card_timer.start(duration_ms)

    # --- Drag & Drop Shelf ---
    def _clear_drop_layout(self) -> None:
        while self.drop_btns_row.count():
            it = self.drop_btns_row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _clear_drop_shelf(self) -> None:
        self._dropped_paths = []
        self._dropped_text = ""
        self._clear_drop_layout()
        self.drop_card.setVisible(False)
        self._sync_notch_layout()

    def _populate_drop_actions(self, label: str, item_val: str, is_file: bool) -> None:
        self._clear_drop_layout()
        self.drop_item_lbl.setText(label[:42])
        btn_css = (
            "QPushButton { background: rgba(255,255,255,22); color:#FFFFFF; border:none; "
            "border-radius:8px; padding:4px 9px; font-size:10px; font-weight:600; } "
            "QPushButton:hover { background: rgba(56,189,248,90); }"
        )
        actions: list[tuple[str, str]] = []
        multi_count = len(self._dropped_paths)
        if is_file:
            p_obj = Path(item_val)
            ext = p_obj.suffix.lower()
            img_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
            if multi_count > 1 and all(Path(x).suffix.lower() in img_exts for x in self._dropped_paths):
                actions = [
                    ("Images → PDF", "images_pdf"),
                    ("Build Deck (PPTX)", "make_pptx"),
                    ("OCR All", "ocr"),
                    ("Summarize Batch", "summarize"),
                ]
            elif multi_count > 1:
                actions = [
                    ("Summarize Batch", "summarize"),
                    ("Build Deck (PPTX)", "make_pptx"),
                    ("Index 2nd Brain", "index_brain"),
                    ("Open First", "open"),
                ]
            elif p_obj.is_dir():
                actions = [
                    ("Organize Folder", "organize_folder"),
                    ("Find Duplicates", "find_duplicates"),
                    ("Index 2nd Brain", "index_brain"),
                    ("Images → PDF", "images_pdf"),
                    ("Open", "open"),
                ]
            else:
                actions.append(("Summarize / Explain", "summarize"))
                if ext in img_exts:
                    actions.append(("X-Ray / OCR", "ocr"))
                    actions.append(("Palette", "palette"))
                    actions.append(("Make PPTX", "make_pptx"))
                elif ext in {".pdf", ".csv", ".json", ".xlsx"}:
                    actions.append(("To Excel", "to_excel"))
                    actions.append(("Build PPTX", "make_pptx"))
                    actions.append(("Canvas Studio", "canvas"))
                elif ext in {".py", ".js", ".ts", ".html", ".css", ".md"}:
                    actions.append(("Fix Bugs", "review_code"))
                    actions.append(("Canvas Studio", "canvas"))
                elif ext in {".wav", ".mp3", ".m4a"}:
                    actions.append(("Transcribe", "transcribe"))
                actions.append(("Open", "open"))
        else:
            actions = [
                ("Deep Research", "deep_research"),
                ("Canvas Studio", "canvas"),
                ("Summarize URL/Text", "summarize"),
                ("Save Note", "save_note"),
                ("Translate", "translate"),
            ]

        for lbl, act_k in actions[:5]:
            b = QPushButton(lbl)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(btn_css)
            b.clicked.connect(lambda _=False, a=act_k, v=item_val: self.drop_action_requested.emit(a, v))
            self.drop_btns_row.addWidget(b)

        if is_file:
            drag_b = QPushButton("Drag Out ↗")
            drag_b.setCursor(Qt.CursorShape.OpenHandCursor)
            drag_b.setStyleSheet(btn_css)
            drag_b.pressed.connect(self._start_drag_out)
            self.drop_btns_row.addWidget(drag_b)
        self.drop_btns_row.addStretch(1)

    def _start_drag_out(self) -> None:
        if not self._dropped_paths:
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in self._dropped_paths])
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)

    def dragEnterEvent(self, event) -> None:
        md = event.mimeData()
        if md.hasUrls() or md.hasText():
            self._drag_hover = True
            self.drop_item_lbl.setText("Release to drop into HeyNova Shelf...")
            self.drop_card.setVisible(True)
            self._sync_notch_layout(animate=True)
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragLeaveEvent(self, event) -> None:
        self._drag_hover = False
        if not self._dropped_paths and not self._dropped_text:
            self.drop_card.setVisible(False)
            self._sync_notch_layout(animate=True)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._drag_hover = False
        md = event.mimeData()
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            if paths:
                self._dropped_paths = paths
                self._dropped_text = ""
                name_lbl = Path(paths[0]).name if len(paths) == 1 else f"{len(paths)} files dropped"
                self._populate_drop_actions(name_lbl, paths[0], is_file=True)
                self.drop_card.setVisible(True)
                self._sync_notch_layout(animate=True)
                event.acceptProposedAction()
                return
            url_str = md.urls()[0].toString()
            self._dropped_text = url_str
            self._dropped_paths = []
            self._populate_drop_actions(url_str, url_str, is_file=False)
            self.drop_card.setVisible(True)
            self._sync_notch_layout(animate=True)
            event.acceptProposedAction()
            return
        if md.hasText():
            txt = md.text().strip()
            self._dropped_text = txt
            self._dropped_paths = []
            self._populate_drop_actions(txt, txt, is_file=False)
            self.drop_card.setVisible(True)
            self._sync_notch_layout(animate=True)
            event.acceptProposedAction()

    # --- Clipboard Studio & Magic Paste ---
    def show_clipboard_studio(self, entries: list[dict[str, object]]) -> None:
        self._clip_entries = list(entries[:5])
        while self.clip_items_col.count():
            it = self.clip_items_col.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        row_css = (
            "QPushButton { background: rgba(255,255,255,12); color: #E4E4E7; border: 1px solid rgba(255,255,255,16); "
            "border-radius: 8px; padding: 4px 8px; font-size: 11px; text-align: left; } "
            "QPushButton:hover { background: rgba(255,255,255,28); color: #FFFFFF; }"
        )
        if not self._clip_entries:
            lbl = QLabel("Clipboard history is empty.")
            lbl.setStyleSheet("color: #94A3B8; font-size: 11px; background: transparent; border: none;")
            self.clip_items_col.addWidget(lbl)
        for ent in self._clip_entries:
            txt = str(ent.get("text") or "")
            pin_prefix = "★ " if ent.get("pinned") else ""
            preview = pin_prefix + txt.replace("\n", " ")[:54]
            btn = QPushButton(preview)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(row_css)
            btn.clicked.connect(lambda _=False, t=txt: self._paste_clip_item(t))
            self.clip_items_col.addWidget(btn)
        self.clipboard_card.setVisible(True)
        self._sync_notch_layout(animate=True)

    def hide_clipboard_studio(self) -> None:
        self.clipboard_card.setVisible(False)
        self._sync_notch_layout(animate=True)

    def _paste_clip_item(self, text: str) -> None:
        self.hide_clipboard_studio()
        self.magic_paste_requested.emit("raw", text)

    def _trigger_magic_paste(self, mode: str) -> None:
        txt = QApplication.clipboard().text()
        if not txt and self._clip_entries:
            txt = str(self._clip_entries[0].get("text") or "")
        self.hide_clipboard_studio()
        self.magic_paste_requested.emit(mode, txt)

    # --- Meeting Copilot & Computer Use Stepper ---
    def show_meeting_copilot(self, active: bool, caption: str = "") -> None:
        if active:
            self._set_capture_excluded(True)
            if caption:
                self.meeting_caption_lbl.setText(caption)
            self.meeting_card.setVisible(True)
        else:
            self.meeting_card.setVisible(False)
            if not self.tp_card.isVisible():
                self._set_capture_excluded(False)
        self._sync_notch_layout(animate=True)

    def set_computer_use_step(self, step: int, total: int, label: str) -> None:
        if step <= 0 or total <= 0:
            self.cu_card.setVisible(False)
        else:
            self.cu_lbl.setText(f"Autopilot {step}/{total} • {label}")
            self.cu_card.setVisible(True)
        self._sync_notch_layout(animate=True)

    def _reply_follow_up(self) -> None:
        self._hide_card_timer.stop()
        if not self.text_bar_card.isVisible():
            self.toggle_text_bar()
        else:
            self.activateWindow()
            self.text_input.setFocus()

    def _on_type_text_changed(self, txt: str) -> None:
        show_sug = not bool(txt.strip())
        if self.suggest_row_w.isVisible() != show_sug:
            self.suggest_row_w.setVisible(show_sug)
            if self.text_bar_card.isVisible():
                self._sync_notch_layout(animate=True)

    def _run_suggestion(self, command: str) -> None:
        self.text_input.clear()
        self.text_bar_card.setVisible(False)
        self._sync_notch_layout()
        self.text_command_submitted.emit(command)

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
        for badge in self._all_eye_badges():
            badge.set_dancing(False)
        self.media_card.setVisible(False)
        self._sync_notch_layout(animate=True)

    def update_media(
        self, active: bool, title: str, artist: str, lyric: str, progress: float = 0.25
    ) -> None:
        if not active or not title:
            for badge in self._all_eye_badges():
                badge.set_dancing(False)
            if self._media_active or self.media_card.isVisible():
                self._media_active = False
                self._media_peek = False
                self._media_last_title = ""
                self._media_peek_timer.stop()
                self.media_prog.set_active(False)
                self.media_card.setVisible(False)
                self._sync_notch_layout(animate=True)
            return

        for badge in self._all_eye_badges():
            badge.set_dancing(True)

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
        if sys.platform != "win32":
            return
        try:
            from ctypes import wintypes

            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
            u32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            affinity = 0x00000011 if exclude else 0x00000000
            u32.SetWindowDisplayAffinity(wintypes.HWND(int(self.winId())), affinity)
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
        self.pin_btn.set_active(self._pinned_open)
        self._sync_notch_layout()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_text_bar()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            if self.cu_card.isVisible():
                self.abort_computer_use_requested.emit()
                return
            if self.menu_panel.isVisible():
                self._close_menu_panel()
                return
            if self.clipboard_card.isVisible():
                self.hide_clipboard_studio()
                return
            if self.drop_card.isVisible():
                self._clear_drop_shelf()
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
        if event.button() == Qt.MouseButton.MiddleButton:
            self._toggle_pin()
            return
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
