"""Crisp, zero-glitch 60 FPS Apple-clean onboarding wizard for HeyNova."""

from __future__ import annotations

import ctypes
import math

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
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
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from heynova.audio import list_input_devices
from heynova.config import DOCS_DIR, SUPPORTED_LANGUAGES, HeyNovaConfig
from heynova.llm import LocalLLM
from heynova.startup import is_startup_enabled, register_start_menu_shortcut, set_startup_enabled


def _ease_in_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def _load_agreement_text() -> str:
    parts = []
    for name in ("EULA.md", "PRIVACY.md"):
        p = DOCS_DIR / name
        if p.exists():
            parts.append(p.read_text(encoding="utf-8"))
    if not parts:
        return (
            "HeyNova End-User License & Privacy Notice\n\n"
            "• Created by Arnav Khari.\n"
            "• All memories, tasks, notes, and history stay locally on your PC.\n"
            "• AI features use your Google Gemini API key (or a local model server).\n"
            "• Always review confirmation prompts before risky system actions."
        )
    return "\n\n---\n\n".join(parts)


class IOSToggle(QAbstractButton):
    """Smooth spring-animated iOS green toggle switch."""

    def __init__(self, checked: bool = False) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(48, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._vel = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self.toggled.connect(lambda _c: self._timer.start(16))

    def _step(self) -> None:
        target = 1.0 if self.isChecked() else 0.0
        force = (target - self._pos) * 0.28
        self._vel = (self._vel + force) * 0.62
        self._pos += self._vel
        if abs(target - self._pos) < 0.008 and abs(self._vel) < 0.008:
            self._pos = target
            self._vel = 0.0
            self._timer.stop()
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = max(0.0, min(1.0, self._pos))
        r = int(229 + (52 - 229) * t)
        g = int(229 + (199 - 229) * t)
        b = int(234 + (89 - 234) * t)
        p.setBrush(QColor(r, g, b))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(0, 1, 48, 26), 13, 13)
        kx = 3.0 + self._pos * 20.0
        p.setBrush(QColor(0, 0, 0, 24))
        p.drawEllipse(QRectF(kx, 4.5, 21, 21))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(kx, 3.5, 21, 21))


class AnimatedDotsBar(QWidget):
    """Morphing pagination dots."""

    def __init__(self, count: int = 5) -> None:
        super().__init__()
        self.count = count
        self.setFixedSize(120, 16)
        self._active = 0.0
        self._target = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)

    def set_active(self, idx: int) -> None:
        self._target = float(max(0, min(self.count - 1, idx)))
        if not self._timer.isActive():
            self._timer.start(16)

    def _step(self) -> None:
        diff = self._target - self._active
        if abs(diff) < 0.015:
            self._active = self._target
            self._timer.stop()
        else:
            self._active += diff * 0.25
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        cy = self.height() / 2.0
        gap = 8.0
        widths = [6.5 + max(0.0, 1.0 - abs(self._active - i)) * 14.0 for i in range(self.count)]
        total_w = sum(widths) + gap * (self.count - 1)
        x = (self.width() - total_w) / 2.0
        for i, w in enumerate(widths):
            dist = max(0.0, 1.0 - abs(self._active - i))
            gray = int(203 - dist * 185)
            p.setBrush(QColor(gray, gray, gray))
            p.drawRoundedRect(QRectF(x, cy - 3.2, w, 6.4), 3.2, 3.2)
            x += w + gap


class NovaMascotPill(QWidget):
    """Floating obsidian Nova pill mascot with cursor-tracking eyes, expressive mouth & sparkles."""

    def __init__(self, happy: bool = False, sleepy: bool = False) -> None:
        super().__init__()
        self.setFixedSize(164, 72)
        self.happy = happy
        self.sleepy = sleepy
        self.speaking_demo = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.055) % (math.tau * 8)
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx = self.width() / 2.0
        cy = self.height() / 2.0 + math.sin(self._phase * 1.25) * 2.4
        pill_rect = QRectF(cx - 46, cy - 23, 92, 46)

        p.setPen(Qt.PenStyle.NoPen)
        glow_col = QColor(56, 189, 248, 42) if (self.happy or self.speaking_demo) else QColor(15, 23, 42, 30)
        p.setBrush(glow_col)
        p.drawRoundedRect(pill_rect.adjusted(-3, 4, 3, 8), 25, 25)
        p.setBrush(QColor("#090A0F"))
        rim_col = QColor(56, 189, 248, 120) if self.speaking_demo else QColor(255, 255, 255, 34)
        p.setPen(QPen(rim_col, 1.15))
        p.drawRoundedRect(pill_rect, 23, 23)
        p.setPen(Qt.PenStyle.NoPen)

        # Gentle cursor-aware glance when user hovers near the mascot
        gpos = QCursor.pos()
        wcenter = self.mapToGlobal(QPoint(int(cx), int(cy)))
        cur_lx = max(-3.2, min(3.2, (gpos.x() - wcenter.x()) / 90.0))
        cur_ly = max(-2.2, min(2.2, (gpos.y() - wcenter.y()) / 70.0))
        look_x = cur_lx * 0.7 + math.sin(self._phase * 0.55) * 1.1
        look_y = cur_ly * 0.65

        blink = math.sin(self._phase * 0.85) > 0.96
        p.setBrush(QColor("#FFFFFF"))
        if self.sleepy:
            p.drawRoundedRect(QRectF(cx - 17, cy - 1.5, 10, 2.8), 1.4, 1.4)
            p.drawRoundedRect(QRectF(cx + 7, cy - 1.5, 10, 2.8), 1.4, 1.4)
        elif self.speaking_demo:
            eye_y = cy - 6.0 + look_y * 0.6
            p.drawRoundedRect(QRectF(cx - 14.5 + look_x, eye_y - 5.2, 7.2, 10.4), 3.6, 3.6)
            p.drawRoundedRect(QRectF(cx + 7.3 + look_x, eye_y - 5.2, 7.2, 10.4), 3.6, 3.6)
            open_amt = 0.25 + 0.75 * abs(math.sin(self._phase * 3.1))
            mw, mh = 11.0 + open_amt * 5.0, 3.0 + open_amt * 7.5
            p.drawRoundedRect(QRectF(cx - mw / 2.0, cy + 4.2, mw, mh), mw * 0.35, mh * 0.45)
        else:
            eh = 2.4 if blink else 11.6
            ew = 9.0 if blink else 7.4
            ey = cy - eh / 2.0 + look_y - (2.0 if self.happy else 0.0)
            p.drawRoundedRect(QRectF(cx - 14.5 + look_x, ey, ew, eh), 3.7, 3.7)
            p.drawRoundedRect(QRectF(cx + 7.2 + look_x, ey, ew, eh), 3.7, 3.7)

        if self.happy and not self.speaking_demo:
            smile = QPainterPath()
            smile.moveTo(cx - 6.5, cy + 6.5)
            smile.quadTo(cx, cy + 12.0, cx + 6.5, cy + 6.5)
            p.setPen(QPen(QColor("#FFFFFF"), 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(smile)
            p.setPen(Qt.PenStyle.NoPen)
            for idx, (ox, oy, spd, col) in enumerate(
                ((-27, -11, 2.2, "#FACC15"), (29, -13, 1.7, "#38BDF8"), (-33, 10, 2.5, "#34D399"))
            ):
                s = 5.4 * (0.55 + 0.45 * math.sin(self._phase * spd + idx))
                sx, sy = cx + ox, cy + oy
                p.setBrush(QColor(col))
                star = QPainterPath()
                star.moveTo(sx, sy - s)
                star.lineTo(sx + s * 0.3, sy - s * 0.3)
                star.lineTo(sx + s, sy)
                star.lineTo(sx + s * 0.3, sy + s * 0.3)
                star.lineTo(sx, sy + s)
                star.lineTo(sx - s * 0.3, sy + s * 0.3)
                star.lineTo(sx - s, sy)
                star.lineTo(sx - s * 0.3, sy - s * 0.3)
                star.closeSubpath()
                p.drawPath(star)


class AnimatedHeroCanvas(QWidget):
    """Zero-glitch 60 FPS Windows 11 Bloom sky + top-docked MacBook notch showcase."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(318)
        self.slide_id = "meet"
        self._t = 0.0
        self._slide_alpha = 1.0
        self._nw = 220.0
        self._nh = 64.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_slide(self, slide_id: str) -> None:
        self.slide_id = slide_id
        self._t = 0.0
        self._slide_alpha = 0.05
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._t += 0.016
        if self._slide_alpha < 1.0:
            self._slide_alpha = min(1.0, self._slide_alpha + 0.08)
        self.update()

    def _draw_bloom_sky(self, p: QPainter, w: float, h: float) -> None:
        # Full-bleed sky (SetWindowRgn already clips the dialog smoothly -> zero white corner slivers)
        lid_h = 26.0
        sky = QLinearGradient(0, lid_h, 0, h)
        sky.setColorAt(0.0, QColor("#A5C2DC"))
        sky.setColorAt(0.55, QColor("#C8DEF1"))
        sky.setColorAt(1.0, QColor("#FFFFFF"))
        p.fillRect(QRectF(0, 0, w, h), sky)

        # Layered translucent Windows 11 Bloom petals matching the reference screenshots
        sh1 = math.sin(self._t * 0.75) * 11.0
        sh2 = math.cos(self._t * 0.60) * 9.0
        layers = (
            (0.47, "#0660C2", "#3598F4", 215, sh1),
            (0.56, "#1680EA", "#62B8FF", 195, sh2),
            (0.66, "#38A2FF", "#A3DCFF", 170, -sh1 * 0.65),
        )
        for y_frac, c_deep, c_edge, alpha, sh in layers:
            by = h * y_frac + sh * 0.35
            wg = QLinearGradient(w * 0.30, by - 95, w * 0.95, h)
            c1 = QColor(c_edge)
            c1.setAlpha(alpha)
            c2 = QColor(c_deep)
            c2.setAlpha(min(255, alpha + 30))
            wg.setColorAt(0.0, c1)
            wg.setColorAt(0.55, c2)
            wg.setColorAt(1.0, QColor(12, 82, 178, alpha))
            path = QPainterPath()
            path.moveTo(w * 0.24, h)
            path.cubicTo(w * 0.44, by - 58, w * 0.72, by - 94 + sh, w + 24, by - 16)
            path.lineTo(w + 24, h)
            path.closeSubpath()
            p.fillPath(path, wg)

        # Silky white mist fading cleanly into the text area below
        fade = QLinearGradient(0, h * 0.56, 0, h * 0.96)
        fade.setColorAt(0.0, QColor(255, 255, 255, 0))
        fade.setColorAt(0.58, QColor(255, 255, 255, 205))
        fade.setColorAt(1.0, QColor(255, 255, 255, 255))
        p.fillRect(QRectF(0, h * 0.54, w, h * 0.46), fade)

        # Brushed-aluminum laptop lid rim across top rounded corners (eliminates black-on-white edge bleed)
        lid = QLinearGradient(0, 0, 0, lid_h)
        lid.setColorAt(0.0, QColor("#F8FAFC"))
        lid.setColorAt(0.55, QColor("#E4E8EE"))
        lid.setColorAt(1.0, QColor("#C1C7D0"))
        p.fillRect(QRectF(0, 0, w, lid_h), lid)

    def _draw_bezel_notch(
        self, p: QPainter, w: float, target_nw: float, target_nh: float, radius: float = 20.0
    ) -> tuple[float, float, float]:
        self._nw += (target_nw - self._nw) * 0.20
        self._nh += (target_nh - self._nh) * 0.20
        nw, nh = self._nw, self._nh
        cx = w / 2.0
        lid_h = 26.0
        bezel_bottom = lid_h + 21.0
        ear = min(15.0, nh * 0.45)

        p.setPen(Qt.PenStyle.NoPen)

        def _notch_path(dx: float = 0.0, dy: float = 0.0, pad: float = 0.0) -> QPainterPath:
            pt = QPainterPath()
            left, right = cx - nw / 2.0 - pad + dx, cx + nw / 2.0 + pad + dx
            bottom = bezel_bottom + nh + pad + dy
            b_y = bezel_bottom + dy
            r_cur = radius + pad
            pt.moveTo(0, lid_h)
            pt.lineTo(w, lid_h)
            pt.lineTo(w, b_y)
            pt.lineTo(right + ear, b_y)
            pt.quadTo(right, b_y, right, b_y + ear)
            pt.lineTo(right, bottom - r_cur)
            pt.quadTo(right, bottom, right - r_cur, bottom)
            pt.lineTo(left + r_cur, bottom)
            pt.quadTo(left, bottom, left, bottom - r_cur)
            pt.lineTo(left, b_y + ear)
            pt.quadTo(left, b_y, left - ear, b_y)
            pt.lineTo(0, b_y)
            pt.closeSubpath()
            return pt

        # Soft ambient drop shadow beneath the notch
        for dy, alp in ((7.0, 12), (3.5, 20)):
            p.setBrush(QColor(15, 23, 42, alp))
            p.drawPath(_notch_path(dy=dy, pad=2.0))

        p.setBrush(QColor("#06070B"))
        p.drawPath(_notch_path())

        # Subtle centered camera lens dot in the top black bezel strip
        p.setBrush(QColor("#1A1E26"))
        p.drawEllipse(QRectF(cx - 2.4, lid_h + 8.5, 4.8, 4.8))
        p.setBrush(QColor("#333B4A"))
        p.drawEllipse(QRectF(cx - 0.9, lid_h + 9.8, 1.8, 1.8))
        return cx, bezel_bottom, nh

    def _draw_eyes(
        self, p: QPainter, cx: float, cy: float, blink: bool = False, look_x: float = 0.0, look_y: float = 0.0
    ) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        eh = 2.6 if blink else 14.0
        ew = 10.0 if blink else 9.0
        ey = cy - eh / 2.0 + look_y
        # Subtle glow per eye so there is no visible oval halo ring
        for ex in (cx - 14.0 + look_x, cx + 14.0 + look_x):
            g = QRadialGradient(ex, cy + look_y, 13)
            g.setColorAt(0.0, QColor(255, 255, 255, 38))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(g)
            p.drawEllipse(QRectF(ex - 13, cy + look_y - 13, 26, 26))

        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(cx - 18.5 + look_x, ey, ew, eh), 4.5, 4.5)
        p.drawRoundedRect(QRectF(cx + 9.5 + look_x, ey, ew, eh), 4.5, 4.5)

    def _draw_mini_glyph(self, p: QPainter, kind: str, cx: float, cy: float, color: str = "#CBD5E1") -> None:
        p.save()
        c = QColor(color)
        p.setPen(QPen(c, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind == "ask":
            star = QPainterPath()
            star.moveTo(cx, cy - 5.2)
            star.quadTo(cx, cy, cx + 5.2, cy)
            star.quadTo(cx, cy, cx, cy + 5.2)
            star.quadTo(cx, cy, cx - 5.2, cy)
            star.quadTo(cx, cy, cx, cy - 5.2)
            p.setBrush(c)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPath(star)
        elif kind == "mic":
            p.drawRoundedRect(QRectF(cx - 2.1, cy - 5.0, 4.2, 6.2), 2.1, 2.1)
            p.drawArc(QRectF(cx - 4.0, cy - 2.4, 8.0, 6.0), 180 * 16, 180 * 16)
            p.drawLine(QPointF(cx, cy + 3.6), QPointF(cx, cy + 5.2))
        elif kind == "write":
            p.drawLine(QPointF(cx - 3.6, cy + 3.8), QPointF(cx + 3.8, cy - 3.8))
            p.drawLine(QPointF(cx + 2.0, cy - 4.4), QPointF(cx + 4.4, cy - 2.0))
        p.restore()

    def _draw_cursor(self, p: QPainter, x: float, y: float) -> None:
        arrow = QPainterPath()
        arrow.moveTo(x, y)
        arrow.lineTo(x, y + 20)
        arrow.lineTo(x + 5, y + 15)
        arrow.lineTo(x + 10, y + 23)
        arrow.lineTo(x + 13, y + 21)
        arrow.lineTo(x + 8, y + 13)
        arrow.lineTo(x + 15, y + 13)
        arrow.closeSubpath()
        p.setPen(QPen(QColor("#0F172A"), 1.6))
        p.setBrush(QColor("#FFFFFF"))
        p.drawPath(arrow)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        self._draw_bloom_sky(p, w, h)
        p.setOpacity(self._slide_alpha)
        p.setPen(Qt.PenStyle.NoPen)

        blink = (self._t % 3.4) > 3.26

        if self.slide_id == "meet":
            cx, bz, nh = self._draw_bezel_notch(p, w, 232, 66, 20)
            if nh > 32:
                self._draw_eyes(p, cx, bz + nh * 0.45, blink=blink, look_x=math.sin(self._t * 1.4) * 2.8)
                # Friendly animated welcome arc below eyes on first launch
                sw = 11.0 + math.sin(self._t * 2.6) * 1.6
                smile = QPainterPath()
                smile.moveTo(cx - sw / 2.0, bz + nh * 0.72)
                smile.quadTo(cx, bz + nh * 0.86, cx + sw / 2.0, bz + nh * 0.72)
                p.setPen(QPen(QColor("#38BDF8"), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(smile)
                p.setPen(Qt.PenStyle.NoPen)

        elif self.slide_id == "peek":
            raw = (math.sin(self._t * 1.6 - 1.2) + 1.0) / 2.0
            eased = _ease_in_out_cubic(raw)
            cx, bz, nh = self._draw_bezel_notch(p, w, 96.0 + eased * 134.0, 5.0 + eased * 62.0, 18)
            cur_x = cx + 65 - eased * 24
            cur_y = 104 - eased * 54
            if nh > 26:
                lx = max(-4.0, min(4.0, (cur_x - cx) * 0.08))
                ly = max(-2.0, min(3.0, (cur_y - (bz + nh * 0.5)) * 0.04))
                self._draw_eyes(p, cx, bz + nh * 0.50, blink=blink, look_x=lx, look_y=ly)
            self._draw_cursor(p, cur_x, cur_y)

        elif self.slide_id == "drag":
            cx = w / 2.0
            self._draw_bezel_notch(p, w, 84, 5, 4)
            bob_x = math.sin(self._t * 1.1) * 44.0
            bob_y = math.cos(self._t * 1.5) * 9.0
            px, py = cx + bob_x, 122.0 + bob_y
            pill = QRectF(px - 75, py - 42, 150, 84)
            p.setBrush(QColor(15, 23, 42, 36))
            p.drawRoundedRect(pill.adjusted(-3, 5, 3, 8), 26, 26)
            p.setBrush(QColor("#06070B"))
            p.drawRoundedRect(pill, 24, 24)
            self._draw_eyes(p, px, py - 12, blink=blink, look_x=math.cos(self._t * 1.1) * 2.5)
            self._draw_mini_glyph(p, "ask", px - 38, py + 22, "#E2E8F0")
            self._draw_mini_glyph(p, "mic", px, py + 22, "#E2E8F0")
            self._draw_mini_glyph(p, "write", px + 38, py + 22, "#E2E8F0")
            self._draw_cursor(p, px + 14, py + 28)

        elif self.slide_id == "voice":
            cycle = self._t % 5.2
            if cycle < 2.6:
                cx, bz, nh = self._draw_bezel_notch(p, w, 416, 62, 20)
                self._draw_eyes(p, cx - self._nw * 0.36, bz + nh * 0.44, blink=blink)
                phrase = "Make a sales deck & summarize"
                shown = phrase[: int(min(1.0, cycle / 2.0) * len(phrase))]
                p.setPen(QColor("#F8FAFC"))
                f = p.font()
                f.setPointSize(11)
                p.setFont(f)
                p.drawText(QRectF(cx - 102, bz + 10, 225, 42), Qt.AlignmentFlag.AlignVCenter, shown)
                p.setPen(Qt.PenStyle.NoPen)
                for i in range(6):
                    bh = 6.0 + abs(math.sin(self._t * 9.5 + i * 0.85)) * 16.0
                    p.setBrush(QColor("#FB923C") if i in (2, 3) else QColor("#F97316"))
                    p.drawRoundedRect(QRectF(cx + 132 + i * 6.5, bz + 31 - bh / 2, 3.4, bh), 1.7, 1.7)
            else:
                cx, bz, nh = self._draw_bezel_notch(p, w, 250, 62, 20)
                self._draw_eyes(p, cx - 64, bz + nh * 0.38, blink=False)
                # Animated speaking mouth beside confirmation badge
                open_m = 2.6 + abs(math.sin(self._t * 8.0)) * 5.8
                p.setBrush(QColor("#FFFFFF"))
                p.drawRoundedRect(QRectF(cx - 70, bz + nh * 0.64, 12, open_m), 4, 4)
                p.setPen(QColor("#34D399"))
                f = p.font()
                f.setPointSize(12)
                f.setBold(True)
                p.setFont(f)
                p.drawText(QRectF(cx - 24, bz + 10, 120, 42), Qt.AlignmentFlag.AlignVCenter, "✓ Done")

        elif self.slide_id == "office":
            cx, bz, nh = self._draw_bezel_notch(p, w, 244, 58, 19)
            self._draw_eyes(p, cx, bz + nh * 0.50, blink=blink, look_x=math.sin(self._t * 1.5) * 2.0)

            cards_data = (
                ("PPTX", "#F97316", "#FB923C", "16:9 Slides", cx - 188),
                ("XLSX", "#10B981", "#34D399", "Live Formulas", cx - 58),
                ("CODE", "#38BDF8", "#818CF8", "Multi-File + Run", cx + 72),
            )
            for idx, (tag, c1, c2, lbl_t, x_pos) in enumerate(cards_data):
                bob = math.sin(self._t * 2.2 + idx * 1.1) * 4.5
                rect = QRectF(x_pos, 122 + bob, 116, 122)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(15, 23, 42, 24))
                p.drawRoundedRect(rect.adjusted(-2, 4, 2, 7), 16, 16)
                p.setBrush(QColor("#FFFFFF"))
                p.setPen(QPen(QColor("#E2E8F0"), 1.0))
                p.drawRoundedRect(rect, 14, 14)

                badge_g = QLinearGradient(rect.left() + 12, rect.top() + 12, rect.left() + 68, rect.top() + 34)
                badge_g.setColorAt(0.0, QColor(c1))
                badge_g.setColorAt(1.0, QColor(c2))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(badge_g)
                p.drawRoundedRect(QRectF(rect.left() + 12, rect.top() + 12, 54, 22), 7, 7)

                p.setPen(QColor("#FFFFFF"))
                bf = p.font()
                bf.setPointSize(8.5)
                bf.setBold(True)
                p.setFont(bf)
                p.drawText(QRectF(rect.left() + 12, rect.top() + 12, 54, 22), Qt.AlignmentFlag.AlignCenter, tag)

                # Mini animated content lines inside each showcase card
                p.setPen(Qt.PenStyle.NoPen)
                for li in range(3):
                    fill_prog = max(0.25, min(1.0, 0.5 + 0.5 * math.sin(self._t * 2.5 - idx - li * 0.5)))
                    lw = (88.0 - li * 16.0) * (0.7 + 0.3 * fill_prog)
                    p.setBrush(QColor("#E2E8F0") if li > 0 else QColor("#CBD5E1"))
                    p.drawRoundedRect(QRectF(rect.left() + 12, rect.top() + 46 + li * 13, lw, 6), 3, 3)

                p.setPen(QColor("#0F172A"))
                tf = p.font()
                tf.setPointSize(9)
                tf.setBold(True)
                p.setFont(tf)
                p.drawText(QRectF(rect.left() + 12, rect.bottom() - 32, 94, 22), Qt.AlignmentFlag.AlignVCenter, lbl_t)

        elif self.slide_id == "features":
            cx, bz, nh = self._draw_bezel_notch(p, w, 480, 148, 22)
            if self._nw > 380:
                self._draw_mini_glyph(p, "ask", cx - 202, bz + 18, "#94A3B8")
                self._draw_mini_glyph(p, "mic", cx - 178, bz + 18, "#94A3B8")
                self._draw_mini_glyph(p, "write", cx - 154, bz + 18, "#94A3B8")
                p.setPen(QColor("#94A3B8"))
                f = p.font()
                f.setPointSize(9)
                p.setFont(f)
                p.drawText(
                    QRectF(cx + 70, bz + 8, 150, 20),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    "Sun 29 Nov 18:36",
                )
                grad_card = QLinearGradient(cx - 220, bz + 32, cx + 220, bz + 134)
                grad_card.setColorAt(0.0, QColor(145, 58, 42, 215))
                grad_card.setColorAt(0.55, QColor(36, 28, 34, 225))
                grad_card.setColorAt(1.0, QColor(20, 20, 26, 235))
                p.setBrush(grad_card)
                p.drawRoundedRect(QRectF(cx - 220, bz + 32, 440, 102), 16, 16)

                art = QLinearGradient(cx - 204, bz + 44, cx - 156, bz + 92)
                art.setColorAt(0.0, QColor("#FDE047"))
                art.setColorAt(0.5, QColor("#F97316"))
                art.setColorAt(1.0, QColor("#7E22CE"))
                p.setBrush(art)
                p.drawRoundedRect(QRectF(cx - 204, bz + 44, 48, 48), 10, 10)

                p.setPen(QColor("#FFFFFF"))
                f2 = p.font()
                f2.setPointSize(10.5)
                f2.setBold(True)
                p.setFont(f2)
                p.drawText(QRectF(cx - 144, bz + 44, 150, 20), Qt.AlignmentFlag.AlignVCenter, "Golden Hour")
                p.setPen(QColor("#CBD5E1"))
                f3 = p.font()
                f3.setPointSize(8.5)
                p.setFont(f3)
                p.drawText(QRectF(cx - 144, bz + 64, 150, 18), Qt.AlignmentFlag.AlignVCenter, "The Quiet Hours")

                p.setPen(QPen(QColor("#FB7185"), 2.0))
                for sx in range(0, 72, 3):
                    y1 = bz + 104 + math.sin((sx * 0.25) - self._t * 5.0) * 3.2
                    y2 = bz + 104 + math.sin(((sx + 3) * 0.25) - self._t * 5.0) * 3.2
                    p.drawLine(QPoint(int(cx - 190 + sx), int(y1)), QPoint(int(cx - 187 + sx), int(y2)))
                p.setPen(QPen(QColor(255, 255, 255, 65), 2.0))
                p.drawLine(QPoint(int(cx - 115), int(bz + 104)), QPoint(int(cx - 22), int(bz + 104)))

                p.setPen(QColor("#94A3B8"))
                p.drawText(QRectF(cx + 18, bz + 44, 185, 22), Qt.AlignmentFlag.AlignVCenter, "The light comes in low")
                p.setPen(QColor("#FFFFFF"))
                p.drawText(QRectF(cx + 18, bz + 68, 185, 22), Qt.AlignmentFlag.AlignVCenter, "And everything slows")
                p.setPen(QColor("#94A3B8"))
                p.drawText(QRectF(cx + 18, bz + 92, 185, 22), Qt.AlignmentFlag.AlignVCenter, "We follow it home")

        elif self.slide_id == "dictate":
            cx, bz, nh = self._draw_bezel_notch(p, w, 240, 56, 18)
            tile = QLinearGradient(cx - 94, bz + 13, cx - 64, bz + 43)
            tile.setColorAt(0.0, QColor("#FB923C"))
            tile.setColorAt(0.55, QColor("#E11D48"))
            tile.setColorAt(1.0, QColor("#31102F"))
            p.setBrush(tile)
            p.drawRoundedRect(QRectF(cx - 94, bz + 13, 30, 30), 7, 7)
            p.setBrush(QColor("#FDE047"))
            p.drawEllipse(QRectF(cx - 84, bz + 21, 10, 10))
            self._draw_eyes(p, cx, bz + nh * 0.50, blink=blink)
            p.setBrush(QColor("#F97316"))
            for i in range(4):
                bh = 5.0 + abs(math.sin(self._t * 8.5 + i)) * 12.0
                p.drawRoundedRect(QRectF(cx + 62 + i * 7, bz + 28 - bh / 2, 3.6, bh), 1.8, 1.8)

            note_rect = QRectF(cx - 198, 118, 396, 134)
            p.setBrush(QColor(15, 23, 42, 26))
            p.drawRoundedRect(note_rect.adjusted(-2, 4, 2, 8), 14, 14)
            p.setBrush(QColor("#FFFFFF"))
            p.setPen(QPen(QColor("#E2E8F0"), 1.0))
            p.drawRoundedRect(note_rect, 12, 12)
            p.setPen(QColor("#64748B"))
            f = p.font()
            f.setPointSize(9)
            p.setFont(f)
            p.drawText(QRectF(note_rect.left() + 14, note_rect.top() + 8, 120, 22), Qt.AlignmentFlag.AlignVCenter, "Notes")
            p.drawText(QRectF(note_rect.right() - 88, note_rect.top() + 8, 74, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "—   □   ×")

            sample = "Running ten minutes late. Start without me, and I'll catch up."
            idx = int(((self._t * 0.55) % 1.25) * len(sample))
            typed = sample[: min(len(sample), idx)]
            p.setPen(QColor("#0F172A"))
            f2 = p.font()
            f2.setPointSize(11)
            p.setFont(f2)
            p.drawText(
                QRectF(note_rect.left() + 16, note_rect.top() + 38, note_rect.width() - 32, 84),
                Qt.TextFlag.TextWordWrap,
                typed + ("|" if int(self._t * 3) % 2 == 0 else ""),
            )


class SetupWizardDialog(QDialog):
    """Crisp, zero-glitch Apple-clean onboarding wizard (runs strictly on first launch)."""

    _WIZARD_CSS = """
    QDialog { background-color: #FFFFFF; font-family: 'Segoe UI Variable', 'Segoe UI'; }
    QLabel { color: #0F172A; background: transparent; }
    QLabel#Sub { color: #64748B; font-size: 13px; }
    QFrame#WhitePanel {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
    }
    QLineEdit, QComboBox {
        background-color: #F8FAFC;
        color: #0F172A;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
        padding: 7px 10px;
        font-size: 12.5px;
    }
    QLineEdit:focus, QComboBox:focus { border: 1.5px solid #0F172A; }
    QPushButton#ContinueBtn {
        background-color: #18181B;
        color: #FFFFFF;
        border: none;
        border-radius: 21px;
        padding: 11px 38px;
        font-size: 13.5px;
        font-weight: 600;
    }
    QPushButton#ContinueBtn:hover { background-color: #27272A; }
    QPushButton#ContinueBtn:disabled { background-color: #CBD5E1; color: #64748B; }
    QPushButton#GhostBtn {
        background: transparent;
        color: #64748B;
        border: none;
        font-size: 12.5px;
        padding: 6px 10px;
    }
    QPushButton#GhostBtn:hover { color: #0F172A; }
    QPushButton#SoftBtn {
        background-color: #F1F5F9;
        color: #0F172A;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 500;
    }
    QPushButton#SoftBtn:hover { background-color: #E2E8F0; }
    """

    _TOUR_SLIDES = [
        ("meet", "Meet HeyNova", "HeyNova lives at the top of your screen — built by Arnav Khari."),
        ("peek", "Always close, never in the way", "When idle, it tucks into a thin line — point at the top and it peeks out."),
        ("drag", "Take HeyNova anywhere", "Drag the notch out onto your desktop, with Ask, Dictate, and Write one click away."),
        ("voice", "Just say “Hey Nova”", "Speak naturally — HeyNova listens with real-time waves and replies aloud."),
        ("office", "PowerPoint, Excel, Word & Code", "Generate 16:9 decks, formula spreadsheets, Word/PDF reports, and tested code projects."),
        ("features", "Music, with live lyrics", "See the song, sing along with synced lyrics, and pause or skip right from the notch."),
        ("dictate", "Dictate anywhere", "Hold Ctrl+Alt+D or click Dictate. HeyNova types cleanly into the app you're in."),
    ]

    def __init__(self, cfg: HeyNovaConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._drag_offset = None
        self._mascots: list[NovaMascotPill] = []

        # Solid crisp frameless window (no WA_TranslucentBackground -> zero UpdateLayeredWindowIndirect errors!)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setFixedSize(740, 540)
        self.setStyleSheet(self._WIZARD_CSS)
        try:
            rgn = ctypes.windll.gdi32.CreateRoundRectRgn(0, 0, 741, 541, 44, 44)
            ctypes.windll.user32.SetWindowRgn(int(self.winId()), rgn, True)
        except Exception:
            pass

        shell_l = QVBoxLayout(self)
        shell_l.setContentsMargins(0, 0, 0, 18)
        shell_l.setSpacing(0)

        self.stack = QStackedWidget()
        shell_l.addWidget(self.stack, stretch=1)

        # 0: Tour Page
        self.tour_page = QWidget()
        tp_l = QVBoxLayout(self.tour_page)
        tp_l.setContentsMargins(0, 0, 0, 0)
        tp_l.setSpacing(6)
        self.hero = AnimatedHeroCanvas()
        tp_l.addWidget(self.hero)
        self.tour_title = QLabel("")
        self.tour_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tour_title.setStyleSheet("font-size: 25px; font-weight: 800; color: #0F172A;")
        self.tour_sub = QLabel("")
        self.tour_sub.setObjectName("Sub")
        self.tour_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tour_sub.setWordWrap(True)
        self.tour_sub.setContentsMargins(52, 0, 52, 0)
        tp_l.addWidget(self.tour_title)
        tp_l.addWidget(self.tour_sub)
        tp_l.addStretch()
        self.stack.addWidget(self.tour_page)

        # 1: Personalize HeyNova + Voice Preview
        p_title = QWidget()
        pt_l = QVBoxLayout(p_title)
        pt_l.setContentsMargins(48, 22, 48, 10)
        pt_l.setSpacing(8)
        m1 = NovaMascotPill()
        self._preview_mascot = m1
        self._preview_voice = None
        self._mascots.append(m1)
        pt_l.addWidget(m1, alignment=Qt.AlignmentFlag.AlignHCenter)
        h_title = QLabel("Personalize your Nova")
        h_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_title.setStyleSheet("font-size: 25px; font-weight: 800;")
        s_title = QLabel("Choose how HeyNova addresses you, speaks, and behaves on your desktop.")
        s_title.setObjectName("Sub")
        s_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pt_l.addWidget(h_title)
        pt_l.addWidget(s_title)

        p1_cols = QHBoxLayout()
        p1_cols.setSpacing(14)

        card_t = QFrame()
        card_t.setObjectName("WhitePanel")
        ct_l = QVBoxLayout(card_t)
        ct_l.setContentsMargins(16, 13, 16, 13)
        ct_l.setSpacing(10)
        ct_l.addWidget(QLabel("<b>How should I address you?</b>"))

        self.sir_toggle = IOSToggle(cfg.user_title == "sir")
        self.maam_toggle = IOSToggle(cfg.user_title == "maam")
        self.sir_toggle.toggled.connect(lambda on: self.maam_toggle.setChecked(False) if on else None)
        self.maam_toggle.toggled.connect(lambda on: self.sir_toggle.setChecked(False) if on else None)

        for lbl_txt, tog in (("Sir", self.sir_toggle), ("Ma'am", self.maam_toggle)):
            row = QHBoxLayout()
            l = QLabel(lbl_txt)
            l.setStyleSheet("font-size: 13.5px; font-weight: 500;")
            row.addWidget(l)
            row.addStretch()
            row.addWidget(tog)
            ct_l.addLayout(row)

        hear_btn = QPushButton("🔊  Test Nova's Voice")
        hear_btn.setObjectName("SoftBtn")
        hear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        hear_btn.clicked.connect(self._test_voice_preview)
        ct_l.addStretch()
        ct_l.addWidget(hear_btn)

        card_pref = QFrame()
        card_pref.setObjectName("WhitePanel")
        cp1_l = QVBoxLayout(card_pref)
        cp1_l.setContentsMargins(16, 13, 16, 13)
        cp1_l.setSpacing(10)
        cp1_l.addWidget(QLabel("<b>Experience & Notch Behavior</b>"))

        self.voice_toggle = IOSToggle(cfg.voice_enabled)
        self.tuck_toggle = IOSToggle(cfg.idle_tuck_line)
        self.fullscreen_toggle = IOSToggle(cfg.hide_in_fullscreen)
        for lbl_txt, tog in (
            ("Spoken Voice Replies", self.voice_toggle),
            ("Auto-Tuck into Top Line When Idle", self.tuck_toggle),
            ("Auto-Hide in Fullscreen Apps/Games", self.fullscreen_toggle),
        ):
            row = QHBoxLayout()
            l = QLabel(lbl_txt)
            l.setStyleSheet("font-size: 12.5px; font-weight: 500;")
            row.addWidget(l)
            row.addStretch()
            row.addWidget(tog)
            cp1_l.addLayout(row)

        lang_row = QHBoxLayout()
        lang_lbl = QLabel("Language")
        lang_lbl.setStyleSheet("font-size: 12.5px; font-weight: 500;")
        self.lang_combo = QComboBox()
        for code, label in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(label, code)
        pos_l = self.lang_combo.findData(cfg.language)
        if pos_l >= 0:
            self.lang_combo.setCurrentIndex(pos_l)
        lang_row.addWidget(lang_lbl)
        lang_row.addStretch()
        lang_row.addWidget(self.lang_combo)
        cp1_l.addLayout(lang_row)
        cp1_l.addStretch()

        p1_cols.addWidget(card_t, stretch=1)
        p1_cols.addWidget(card_pref, stretch=1)
        pt_l.addSpacing(4)
        pt_l.addLayout(p1_cols)
        pt_l.addStretch()
        self.stack.addWidget(p_title)

        # 2: Private by design + Agreements
        p_priv = QWidget()
        pp_l = QVBoxLayout(p_priv)
        pp_l.setContentsMargins(60, 24, 60, 8)
        pp_l.setSpacing(8)
        m2 = NovaMascotPill(sleepy=True)
        self._mascots.append(m2)
        pp_l.addWidget(m2, alignment=Qt.AlignmentFlag.AlignHCenter)
        h_priv = QLabel("Private by design")
        h_priv.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_priv.setStyleSheet("font-size: 25px; font-weight: 800;")
        s_priv = QLabel("Memories, tasks, and notes stay on this PC. You're always in control.")
        s_priv.setObjectName("Sub")
        s_priv.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pp_l.addWidget(h_priv)
        pp_l.addWidget(s_priv)

        card_p = QFrame()
        card_p.setObjectName("WhitePanel")
        card_p.setMaximumWidth(430)
        cp_l = QVBoxLayout(card_p)
        cp_l.setContentsMargins(18, 12, 18, 12)
        cp_l.setSpacing(11)

        self.wake_toggle = IOSToggle(cfg.wake_word_enabled)
        self.startup_toggle = IOSToggle(True if not cfg.setup_completed else is_startup_enabled())
        self.agree_toggle = IOSToggle(cfg.accepted_eula)
        self.agree_toggle.toggled.connect(lambda _c: self._refresh_step())

        for txt, tog in (
            ('Listen for "Hey Nova"', self.wake_toggle),
            ("Start with Windows", self.startup_toggle),
        ):
            r = QHBoxLayout()
            r.addWidget(QLabel(txt))
            r.addStretch()
            r.addWidget(tog)
            cp_l.addLayout(r)

        mic_r = QHBoxLayout()
        mic_r.addWidget(QLabel("Microphone"))
        mic_r.addStretch()
        self.mic_combo = QComboBox()
        self.mic_combo.setMinimumWidth(215)
        self.mic_combo.addItem("Default microphone", None)
        for idx, name in list_input_devices():
            self.mic_combo.addItem(name[:30], idx)
        mic_r.addWidget(self.mic_combo)
        cp_l.addLayout(mic_r)

        ag_r = QHBoxLayout()
        ag_lbl = QLabel("Agree to License & Privacy Notice")
        ag_btn = QPushButton("View")
        ag_btn.setObjectName("SoftBtn")
        ag_btn.clicked.connect(self._show_terms_modal)
        ag_r.addWidget(ag_lbl)
        ag_r.addWidget(ag_btn)
        ag_r.addStretch()
        ag_r.addWidget(self.agree_toggle)
        cp_l.addLayout(ag_r)

        pp_l.addSpacing(4)
        pp_l.addWidget(card_p, alignment=Qt.AlignmentFlag.AlignHCenter)
        pp_l.addStretch()
        self.stack.addWidget(p_priv)

        # 3: Connect Gemini Brain
        p_brain = QWidget()
        pb_l = QVBoxLayout(p_brain)
        pb_l.setContentsMargins(38, 20, 38, 8)
        pb_l.setSpacing(8)
        m3 = NovaMascotPill()
        self._mascots.append(m3)
        pb_l.addWidget(m3, alignment=Qt.AlignmentFlag.AlignHCenter)
        h_brain = QLabel("Give HeyNova a brain")
        h_brain.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_brain.setStyleSheet("font-size: 25px; font-weight: 800;")
        s_brain = QLabel("Connect your Google Gemini API key for fast voice, vision, and PC automation.")
        s_brain.setObjectName("Sub")
        s_brain.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pb_l.addWidget(h_brain)
        pb_l.addWidget(s_brain)

        split = QHBoxLayout()
        split.setSpacing(14)

        left_card = QFrame()
        left_card.setObjectName("WhitePanel")
        lc_l = QVBoxLayout(left_card)
        lc_l.setContentsMargins(16, 14, 16, 14)
        lc_l.setSpacing(9)
        lc_l.addWidget(QLabel("<b>Gemini API Key</b>"))
        self.key_edit = QLineEdit(cfg.gemini_api_key)
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Paste key from aistudio.google.com")
        lc_l.addWidget(self.key_edit)
        lc_l.addWidget(QLabel("<b>Model</b>"))
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        for m in ("gemini-3.5-flash-lite", "gemini-3-flash", "gemini-2.5-flash"):
            self.model_combo.addItem(m)
        self.model_combo.setCurrentText(cfg.gemini_model or "gemini-3.5-flash-lite")
        lc_l.addWidget(self.model_combo)

        t_row = QHBoxLayout()
        test_btn = QPushButton("Test Key")
        test_btn.setObjectName("SoftBtn")
        test_btn.clicked.connect(self._test_key)
        self.test_lbl = QLabel("")
        self.test_lbl.setWordWrap(True)
        t_row.addWidget(test_btn)
        t_row.addWidget(self.test_lbl, stretch=1)
        lc_l.addLayout(t_row)
        lc_l.addStretch()

        right_card = QFrame()
        right_card.setObjectName("WhitePanel")
        rc_l = QVBoxLayout(right_card)
        rc_l.setContentsMargins(16, 14, 16, 14)
        rc_l.setSpacing(6)
        rc_l.addWidget(QLabel("<b>Everything unlocked with Gemini</b>"))
        for feat in (
            "✓  Natural two-way voice conversation & follow-ups",
            "✓  PowerPoint, Excel (formulas), Word & PDF creation",
            "✓  Multi-file software coding, Git & port inspection",
            "✓  Screen Vision, OCR, cursor tracking & automation",
            "✓  Built-in Music, synced lyrics & ambient focus audio",
            "✓  Total-Recall permanent local PC memory & journal",
        ):
            fl = QLabel(feat)
            fl.setStyleSheet("color: #334155; font-size: 12px;")
            rc_l.addWidget(fl)
        rc_l.addStretch()

        split.addWidget(left_card, stretch=1)
        split.addWidget(right_card, stretch=1)
        pb_l.addLayout(split)
        pb_l.addStretch()
        self.stack.addWidget(p_brain)

        # 4: You're all set
        p_done = QWidget()
        pd_l = QVBoxLayout(p_done)
        pd_l.setContentsMargins(48, 18, 48, 8)
        pd_l.setSpacing(6)
        m4 = NovaMascotPill(happy=True)
        self._mascots.append(m4)
        pd_l.addWidget(m4, alignment=Qt.AlignmentFlag.AlignHCenter)
        h_done = QLabel("You're all set")
        h_done.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_done.setStyleSheet("font-size: 26px; font-weight: 800;")
        self.done_sub_lbl = QLabel("HeyNova lives at the top of your screen. Click any prompt below to copy & try:")
        self.done_sub_lbl.setObjectName("Sub")
        self.done_sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pd_l.addWidget(h_done)
        pd_l.addWidget(self.done_sub_lbl)

        chips = QGridLayout()
        chips.setSpacing(8)
        for text, r, c in (
            ('📊  "Make a PowerPoint on AI in 2026"', 0, 0),
            ('📈  "Create an Excel monthly budget sheet"', 0, 1),
            ('🎵  "Play rain sounds"  or  "Play Blinding Lights"', 1, 0),
            ('📶  "What is my Wi-Fi password?"', 1, 1),
            ('🧹  "Organize my Downloads folder"', 2, 0),
            ('💻  "Check my PC specs & startup apps"', 2, 1),
        ):
            btn_chip = QPushButton(text)
            btn_chip.setObjectName("SoftBtn")
            btn_chip.setCursor(Qt.CursorShape.PointingHandCursor)
            prompt_only = text.split('"', 1)[1].split('"', 1)[0]
            btn_chip.clicked.connect(lambda _=False, p_txt=prompt_only: self._copy_starter_prompt(p_txt))
            chips.addWidget(btn_chip, r, c)
        pd_l.addSpacing(4)
        pd_l.addLayout(chips)

        hk_bar = QLabel("Shortcuts:  Ctrl+Alt+Space Ask   •   Ctrl+Alt+D Dictate   •   Ctrl+Alt+W Write   •   Ctrl+Alt+K Type")
        hk_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hk_bar.setStyleSheet("color: #64748B; font-size: 11px; padding-top: 4px;")
        pd_l.addWidget(hk_bar)
        pd_l.addStretch()
        self.stack.addWidget(p_done)

        # Bottom navigation
        nav_col = QVBoxLayout()
        nav_col.setContentsMargins(28, 4, 28, 0)
        nav_col.setSpacing(8)

        btn_row = QHBoxLayout()
        self.back_btn = QPushButton("‹")
        self.back_btn.setObjectName("GhostBtn")
        self.back_btn.setStyleSheet("font-size: 22px; color: #64748B; background: transparent; border: none;")
        self.back_btn.setFixedWidth(40)
        self.back_btn.clicked.connect(self._prev)

        self.continue_btn = QPushButton("Continue")
        self.continue_btn.setObjectName("ContinueBtn")
        self.continue_btn.setMinimumWidth(230)
        self.continue_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.continue_btn.clicked.connect(self._next)

        self.skip_btn = QPushButton("Skip")
        self.skip_btn.setObjectName("GhostBtn")
        self.skip_btn.setFixedWidth(52)
        self.skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_btn.clicked.connect(self._skip_tour)

        btn_row.addWidget(self.back_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.continue_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.skip_btn)
        nav_col.addLayout(btn_row)

        self.dots_bar = AnimatedDotsBar(count=5)
        nav_col.addWidget(self.dots_bar, alignment=Qt.AlignmentFlag.AlignHCenter)
        shell_l.addLayout(nav_col)

        self._step_idx = 0
        self._total_steps = len(self._TOUR_SLIDES) + 4
        self._refresh_step()

    def _test_voice_preview(self) -> None:
        from heynova.voice import VoicePlayer

        self._preview_mascot.speaking_demo = True
        lang_code = str(self.lang_combo.currentData() or "auto")
        if self._preview_voice is None:
            self._preview_voice = VoicePlayer(enabled=True, language=lang_code)
        else:
            self._preview_voice.language = lang_code
        title_txt = "Sir" if self.sir_toggle.isChecked() else ("Ma'am" if self.maam_toggle.isChecked() else "")
        samples = {
            "hi": "नमस्ते, मैं हेनोवा हूँ। जब भी आपको ज़रूरत हो मैं तैयार हूँ।",
            "ja": "こんにちは、ヘイノヴァです。いつでもお手伝いします。",
            "es": "Hola, soy HeyNova, lista para ayudarte cuando quieras.",
            "fr": "Bonjour, je suis HeyNova, prête à vous aider à tout moment.",
        }
        greeting = samples.get(
            lang_code.split("-")[0].lower(),
            f"Hello {title_txt}, I am HeyNova, ready whenever you need me.".replace(" ,", ","),
        )
        self._preview_voice.speak_text(greeting)
        if not hasattr(self, "_preview_reset_timer"):
            self._preview_reset_timer = QTimer(self)
            self._preview_reset_timer.setSingleShot(True)
            self._preview_reset_timer.timeout.connect(lambda: setattr(self._preview_mascot, "speaking_demo", False))
        self._preview_reset_timer.start(3400)

    def _copy_starter_prompt(self, prompt_text: str) -> None:
        QApplication.clipboard().setText(prompt_text)
        self.done_sub_lbl.setText(f'Copied "{prompt_text}" — press Ctrl+Alt+K anytime to try it!')

    def _show_terms_modal(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("HeyNova License & Privacy Notice")
        dlg.resize(520, 420)
        dlg.setStyleSheet("QDialog { background: #FFFFFF; } QTextEdit { color: #0F172A; background: #F8FAFC; }")
        l = QVBoxLayout(dlg)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setPlainText(_load_agreement_text())
        l.addWidget(te)
        ok = QPushButton("Close")
        ok.clicked.connect(dlg.accept)
        l.addWidget(ok)
        dlg.exec()

    def _test_key(self) -> None:
        key = self.key_edit.text().strip().strip('"').strip("'")
        model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        tester = LocalLLM(provider="gemini", gemini_api_key=key, gemini_model=model)
        reply = tester.chat("Reply with only: OK", "Test", max_tokens=16)
        if reply:
            self.test_lbl.setStyleSheet("color: #16A34A; font-weight: 600;")
            self.test_lbl.setText(f"● Connected ({model})")
        else:
            self.test_lbl.setStyleSheet("color: #DC2626;")
            self.test_lbl.setText(tester.last_error or "Invalid key.")

    def _refresh_step(self) -> None:
        n_tour = len(self._TOUR_SLIDES)
        if self._step_idx < n_tour:
            slide_id, title, sub = self._TOUR_SLIDES[self._step_idx]
            self.hero.set_slide(slide_id)
            self.tour_title.setText(title)
            self.tour_sub.setText(sub)
            self.stack.setCurrentIndex(0)
            self.skip_btn.setVisible(True)
            self.continue_btn.setEnabled(True)
            self.continue_btn.setText("Continue")
        else:
            offset = self._step_idx - n_tour
            self.stack.setCurrentIndex(1 + offset)
            self.skip_btn.setVisible(offset < 3)
            if offset == 1:
                self.continue_btn.setEnabled(self.agree_toggle.isChecked())
                self.continue_btn.setText("Agree & Continue")
            elif offset == 3:
                self.continue_btn.setEnabled(True)
                self.continue_btn.setText("Start using HeyNova")
            else:
                self.continue_btn.setEnabled(True)
                self.continue_btn.setText("Continue")

        self.back_btn.setVisible(self._step_idx > 0)
        active_dot = min(4, int((self._step_idx / max(1, self._total_steps - 1)) * 4 + 0.25))
        self.dots_bar.set_active(active_dot)

    def _prev(self) -> None:
        if self._step_idx > 0:
            self._step_idx -= 1
            self._refresh_step()

    def _skip_tour(self) -> None:
        n_tour = len(self._TOUR_SLIDES)
        if self._step_idx < n_tour:
            self._step_idx = n_tour
            self._refresh_step()
        elif self._step_idx == n_tour:
            self._step_idx += 1
            self._refresh_step()
        elif self._step_idx == n_tour + 2:
            self._step_idx += 1
            self._refresh_step()

    def _next(self) -> None:
        if self._step_idx < self._total_steps - 1:
            self._step_idx += 1
            self._refresh_step()
            return
        self._finish()

    def _stop_all_anims(self) -> None:
        self.hero.stop_anim()
        for m in self._mascots:
            m.stop_anim()
        if hasattr(self, "_preview_reset_timer"):
            self._preview_reset_timer.stop()
        if self._preview_voice is not None:
            self._preview_voice.stop_speaking()

    def _finish(self) -> None:
        self._stop_all_anims()
        if self.sir_toggle.isChecked():
            self.cfg.user_title = "sir"
        elif self.maam_toggle.isChecked():
            self.cfg.user_title = "maam"
        else:
            self.cfg.user_title = ""

        self.cfg.voice_enabled = self.voice_toggle.isChecked()
        self.cfg.language = str(self.lang_combo.currentData() or "auto")
        self.cfg.idle_tuck_line = self.tuck_toggle.isChecked()
        self.cfg.hide_in_fullscreen = self.fullscreen_toggle.isChecked()
        self.cfg.accepted_eula = self.agree_toggle.isChecked()
        self.cfg.setup_completed = True
        self.cfg.ai_provider = "gemini"
        self.cfg.stt_mode = "gemini"
        self.cfg.gemini_api_key = self.key_edit.text().strip().strip('"').strip("'")
        self.cfg.gemini_model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self.cfg.mic_device = self.mic_combo.currentData()
        self.cfg.wake_word_enabled = self.wake_toggle.isChecked()
        self.cfg.save()
        set_startup_enabled(self.startup_toggle.isChecked())
        register_start_menu_shortcut()
        self.accept()

    def reject(self) -> None:
        self._stop_all_anims()
        super().reject()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 80:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
