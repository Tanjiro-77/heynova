"""Stonic-matched Sci-Fi Cockpit theme tokens, chamfered frames, and 60fps QPainter canvases."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QAbstractButton, QFrame, QWidget

from heynova.config import ASSETS_DIR


@dataclass(frozen=True)
class CockpitPalette:
    """Theme color palette matching Stonic AI's Cyan, Emerald, and Crimson modes."""

    id: str
    label: str
    accent: str          # Primary HUD neon accent
    accent_rgb: tuple[int, int, int]
    accent_hot: str      # Bright highlight
    secondary: str       # Positive / green status
    void: str            # Outer window void (#000000)
    panel: str           # Card fill (#0b141b / #07140f / #14090c)
    panel_well: str      # Recessed inner card (#081019)
    panel_raised: str    # Hover / elevated card (#101f2b)
    text: str            # Primary text (#E1F8FF)
    text_dim: str        # Secondary text (#8CA9B8)
    text_muted: str      # Muted mono labels (#526B7A)
    warn: str            # Amber (#E7B563)
    danger: str          # Crimson alert (#FF4350)


COCKPIT_THEMES: dict[str, CockpitPalette] = {
    "cyan": CockpitPalette(
        id="cyan",
        label="Cyan",
        accent="#00E5FF",
        accent_rgb=(0, 229, 255),
        accent_hot="#E8FBFF",
        secondary="#00FFA3",
        void="#010305",
        panel="#060B0F",
        panel_well="#03070A",
        panel_raised="#0B161F",
        text="#F2FAFD",
        text_dim="#B6CAD5",
        text_muted="#68808F",
        warn="#FFB454",
        danger="#FF4350",
    ),
    "emerald": CockpitPalette(
        id="emerald",
        label="Emerald",
        accent="#22E58B",
        accent_rgb=(34, 229, 139),
        accent_hot="#D6FFEC",
        secondary="#38BDF8",
        void="#010402",
        panel="#050E0A",
        panel_well="#020805",
        panel_raised="#0A1D14",
        text="#E8FFF5",
        text_dim="#9AC4B0",
        text_muted="#547D6A",
        warn="#FFB454",
        danger="#FF4350",
    ),
    "crimson": CockpitPalette(
        id="crimson",
        label="Crimson",
        accent="#FF3B4E",
        accent_rgb=(255, 59, 78),
        accent_hot="#FFD4D8",
        secondary="#00FFA3",
        void="#040102",
        panel="#0E0608",
        panel_well="#070204",
        panel_raised="#1A0B10",
        text="#FFECEE",
        text_dim="#C29BA1",
        text_muted="#7A5258",
        warn="#FFB454",
        danger="#FF3B4E",
    ),
}


def get_cockpit_palette(theme_id: str | None = None) -> CockpitPalette:
    """Resolve a theme key ('cyan' | 'emerald' | 'crimson') safely."""
    key = (theme_id or "cyan").strip().lower()
    return COCKPIT_THEMES.get(key, COCKPIT_THEMES["cyan"])


def chamfer_polygon(rect: QRectF, cut: float = 16.0) -> QPolygonF:
    """Build an 8-point octagonal chamfered-corner polygon matching Stonic .hud-clip."""
    x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
    c = max(2.0, min(cut, rect.width() * 0.25, rect.height() * 0.25))
    return QPolygonF(
        [
            QPointF(x0 + c, y0),
            QPointF(x1 - c, y0),
            QPointF(x1, y0 + c),
            QPointF(x1, y1 - c),
            QPointF(x1 - c, y1),
            QPointF(x0 + c, y1),
            QPointF(x0, y1 - c),
            QPointF(x0, y0 + c),
        ]
    )


def build_cockpit_qss(pal: CockpitPalette) -> str:
    """Build cohesive dark sci-fi QSS matching the active Stonic palette."""
    r, g, b = pal.accent_rgb
    return f"""
QWidget#CockpitRoot, QDialog#FirstContactRoot {{
    background-color: {pal.void};
    color: {pal.text};
    font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif;
    font-size: 12px;
}}
QLabel {{
    color: {pal.text};
    background: transparent;
}}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
    background-color: {pal.panel_well};
    color: {pal.text};
    border: 1px solid rgba({r}, {g}, {b}, 56);
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: rgba({r}, {g}, {b}, 85);
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{
    border: 1px solid rgba({r}, {g}, {b}, 165);
}}
QComboBox QAbstractItemView {{
    background-color: {pal.panel};
    color: {pal.text};
    border: 1px solid rgba({r}, {g}, {b}, 90);
    selection-background-color: rgba({r}, {g}, {b}, 65);
}}
QScrollArea, QScrollArea > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: rgba({r}, {g}, {b}, 52);
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba({r}, {g}, {b}, 115);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0px;
}}
QPushButton#HudActionBtn {{
    background-color: rgba({r}, {g}, {b}, 14);
    color: {pal.text_dim};
    border: 1px solid rgba({r}, {g}, {b}, 55);
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QPushButton#HudActionBtn:hover {{
    background-color: rgba({r}, {g}, {b}, 34);
    color: {pal.text};
    border-color: rgba({r}, {g}, {b}, 145);
}}
QPushButton#HudTabBtn {{
    background: transparent;
    color: {pal.text_muted};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 5px 8px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QPushButton#HudTabBtn:hover {{
    color: {pal.text_dim};
}}
QPushButton#HudTabBtn[active="true"] {{
    color: {pal.accent};
    border-bottom: 2px solid {pal.accent};
}}
"""


class ChamferFrame(QFrame):
    """Chamfered-corner HUD panel matching Stonic's .hud-frame + .hud-body grid."""

    def __init__(
        self,
        palette: CockpitPalette | None = None,
        *,
        cut: float = 16.0,
        show_grid: bool = True,
        well: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.cut = cut
        self.show_grid = show_grid
        self.well = well
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.75, 0.75, max(2.0, self.width() - 1.5), max(2.0, self.height() - 1.5))
        poly = chamfer_polygon(rect, self.cut)

        path = QPainterPath()
        path.addPolygon(poly)

        pal = self.palette_cfg
        r, g, b = pal.accent_rgb
        bg = QColor(pal.panel_well if self.well else pal.panel)
        p.fillPath(path, bg)

        if self.show_grid:
            p.save()
            p.setClipPath(path)
            p.setPen(QPen(QColor(r, g, b, 9), 1.0))
            step = 30
            w, h = self.width(), self.height()
            for x in range(step, w, step):
                p.drawLine(x, 0, x, h)
            for y in range(step, h, step):
                p.drawLine(0, y, w, y)
            p.restore()

        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor(r, g, b, 76))
        grad.setColorAt(0.35, QColor(r, g, b, 22))
        grad.setColorAt(0.70, QColor(r, g, b, 18))
        grad.setColorAt(1.0, QColor(r, g, b, 68))
        p.setPen(QPen(grad, 1.0))
        p.drawPolygon(poly)


class ChamferButton(QAbstractButton):
    """Chamfered HUD button for rail modules (MEMORY/SKILLS/SOUL/SETTING) & START AI."""

    hovered_changed = Signal(bool)

    def __init__(
        self,
        label: str,
        *,
        dot_color: str | None = None,
        wash_color: str | None = None,
        icon_kind: str = "",
        palette: CockpitPalette | None = None,
        cut: float = 10.0,
        primary: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setText(label)
        self.dot_color = dot_color
        self.wash_color = wash_color or dot_color
        self.icon_kind = icon_kind
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.cut = cut
        self.primary = primary
        self._active = False
        self._hover_t = 0.0
        self._hovered = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(40)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.update()

    def _step(self) -> None:
        target = 1.0 if self._hovered else 0.0
        self._hover_t += (target - self._hover_t) * 0.28
        if abs(target - self._hover_t) < 0.02:
            self._hover_t = target
            self._timer.stop()
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.hovered_changed.emit(True)
        if not self._timer.isActive():
            self._timer.start(16)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.hovered_changed.emit(False)
        if not self._timer.isActive():
            self._timer.start(16)
        super().leaveEvent(event)

    def _draw_icon(self, p: QPainter, cx: float, cy: float, color: QColor) -> None:
        p.save()
        p.setPen(QPen(color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        k = self.icon_kind
        if k == "memory":
            p.drawRoundedRect(QRectF(cx - 6, cy - 6, 12, 12), 2.5, 2.5)
            p.drawRect(QRectF(cx - 2.5, cy - 2.5, 5, 5))
        elif k == "skills":
            p.drawRoundedRect(QRectF(cx - 6.5, cy - 5.5, 6, 11), 1.2, 1.2)
            p.drawRoundedRect(QRectF(cx + 0.5, cy - 5.5, 6, 11), 1.2, 1.2)
        elif k == "soul":
            path = QPainterPath()
            path.moveTo(cx - 5.5, cy + 5.5)
            path.lineTo(cx - 5.5, cy - 1)
            path.arcTo(QRectF(cx - 5.5, cy - 6.5, 11, 11), 180, -180)
            path.lineTo(cx + 5.5, cy + 5.5)
            path.lineTo(cx + 2, cy + 3.5)
            path.lineTo(cx, cy + 5.5)
            path.lineTo(cx - 2, cy + 3.5)
            path.closeSubpath()
            p.drawPath(path)
            p.setBrush(color)
            p.drawEllipse(QPointF(cx - 2, cy - 1.5), 1.0, 1.0)
            p.drawEllipse(QPointF(cx + 2, cy - 1.5), 1.0, 1.0)
        elif k == "setting":
            p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
            for i in range(6):
                a = i * math.pi / 3.0
                p.drawLine(
                    QPointF(cx + math.cos(a) * 4.5, cy + math.sin(a) * 4.5),
                    QPointF(cx + math.cos(a) * 6.5, cy + math.sin(a) * 6.5),
                )
        p.restore()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(1.0, 1.0, max(2.0, self.width() - 2.0), max(2.0, self.height() - 2.0))
        poly = chamfer_polygon(rect, self.cut)
        path = QPainterPath()
        path.addPolygon(poly)

        pal = self.palette_cfg
        r, g, b = pal.accent_rgb
        dot_q = QColor(self.dot_color) if self.dot_color else QColor(pal.accent)
        dr, dg, db = dot_q.red(), dot_q.green(), dot_q.blue()

        if self.primary:
            alpha_bg = int(28 + 38 * self._hover_t) if self.isEnabled() else 12
            p.fillPath(path, QColor(r, g, b, alpha_bg))
            border_a = int(150 + 95 * self._hover_t) if self.isEnabled() else 55
            p.setPen(QPen(QColor(r, g, b, border_a), 1.3))
            p.drawPolygon(poly)
            f = QFont("Segoe UI", 10, QFont.Weight.Bold)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.2)
            p.setFont(f)
            p.setPen(QColor(pal.accent_hot if self._hovered else pal.accent) if self.isEnabled() else QColor(pal.text_muted))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
            return

        active_boost = 1.0 if self._active else self._hover_t
        wc = QColor(self.wash_color) if self.wash_color else QColor(dr, dg, db)
        wr, wg, wb = wc.red(), wc.green(), wc.blue()

        # Stonic colored horizontal gradient wash across rail modules
        p.fillPath(path, QColor(pal.panel_well))
        wash = QLinearGradient(rect.topLeft(), rect.topRight())
        base_a = int((52 if self.icon_kind else 22) + 42 * active_boost)
        wash.setColorAt(0.0, QColor(wr, wg, wb, base_a))
        wash.setColorAt(0.55, QColor(wr, wg, wb, int(base_a * 0.42)))
        wash.setColorAt(1.0, QColor(wr, wg, wb, 8))
        p.fillPath(path, wash)

        border_a = int(78 + 135 * active_boost)
        p.setPen(QPen(QColor(wr, wg, wb, border_a), 1.1))
        p.drawPolygon(poly)

        if self.icon_kind:
            icon_box = QRectF(10, (self.height() - 26) / 2.0, 26, 26)
            p.setPen(QPen(QColor(dr, dg, db, 125), 1.0))
            p.setBrush(QColor(dr, dg, db, 32))
            p.drawRoundedRect(icon_box, 5, 5)
            self._draw_icon(p, icon_box.center().x(), icon_box.center().y(), dot_q)
            text_left = 46
        else:
            text_left = 14

        f = QFont("Cascadia Mono", 10, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.0 if self.icon_kind else 1.2)
        p.setFont(f)
        p.setPen(QColor(pal.text if (self._hovered or self._active or self.icon_kind) else pal.text_dim))
        if self.icon_kind:
            p.drawText(
                QRectF(text_left, 0, self.width() - text_left - 22, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(dot_q)
            p.drawEllipse(QPointF(self.width() - 14, self.height() / 2.0), 2.3, 2.3)
        else:
            p.drawText(
                QRectF(8, 0, self.width() - 16, self.height()),
                Qt.AlignmentFlag.AlignCenter,
                self.text(),
            )
            if self.dot_color:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(dot_q)
                p.drawEllipse(QPointF(self.width() - 12, self.height() / 2.0), 2.2, 2.2)


class StonicBracketButton(QAbstractButton):
    """Exact replica of Stonic's .ob-btn signature bracket button ([ CONTINUE ])."""

    def __init__(
        self,
        label: str,
        *,
        palette: CockpitPalette | None = None,
        primary: bool = False,
        quiet: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setText(label)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.primary = primary
        self.quiet = quiet
        self._hovered = False
        self._hover_t = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(42 if primary else 38)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def _step(self) -> None:
        tgt = 1.0 if self._hovered else 0.0
        self._hover_t += (tgt - self._hover_t) * 0.30
        if abs(tgt - self._hover_t) < 0.02:
            self._hover_t = tgt
            self._timer.stop()
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        if not self._timer.isActive():
            self._timer.start(16)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if not self._timer.isActive():
            self._timer.start(16)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb
        en = self.isEnabled()

        if self.primary:
            bg_a = int(38 + 32 * self._hover_t) if en else 14
        elif self.quiet:
            bg_a = int(18 * self._hover_t) if en else 0
        else:
            bg_a = int(14 + 20 * self._hover_t) if en else 6

        if bg_a > 0:
            p.fillRect(QRectF(1, 1, w - 2, h - 2), QColor(r, g, b, bg_a))

        if self.primary and en:
            glow = QRadialGradient(w / 2.0, h / 2.0, max(w, h) * 0.65)
            glow.setColorAt(0.0, QColor(r, g, b, int(38 + 25 * self._hover_t)))
            glow.setColorAt(1.0, QColor(r, g, b, 0))
            p.fillRect(QRectF(0, 0, w, h), glow)

        # Signature left & right corner brackets matching .ob-btn:before / :after
        hot = QColor(pal.accent_hot)
        hr, hg, hb = hot.red(), hot.green(), hot.blue()
        cap_w = 7.0 + 4.0 * self._hover_t
        if self.primary:
            br_col = QColor(hr, hg, hb, 228 if en else 80)
        elif self.quiet:
            br_col = QColor(r, g, b, int((66 + 110 * self._hover_t) if en else 35))
        else:
            br_col = QColor(r, g, b, int((140 + 90 * self._hover_t) if en else 60))

        p.setPen(QPen(br_col, 1.15))
        p.drawPolyline(QPolygonF([QPointF(cap_w, 1), QPointF(1, 1), QPointF(1, h - 1), QPointF(cap_w, h - 1)]))
        p.drawPolyline(QPolygonF([QPointF(w - cap_w, 1), QPointF(w - 1, 1), QPointF(w - 1, h - 1), QPointF(w - cap_w, h - 1)]))

        f = QFont("Bahnschrift SemiCondensed", 11 if self.primary else 10, QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.4)
        p.setFont(f)
        if not en:
            p.setPen(QColor(r, g, b, 85))
        elif self.primary or self._hovered:
            p.setPen(QColor(pal.text))
        elif self.quiet:
            p.setPen(QColor(pal.text_muted))
        else:
            p.setPen(QColor(pal.text_dim))
        p.drawText(QRectF(8, 0, w - 16, h), Qt.AlignmentFlag.AlignCenter, self.text().upper())


class CircuitTraceWidget(QWidget):
    """Animated PCB circuit traces connecting rail buttons to the central Orb."""

    _COLORS = ("#00E5FF", "#F59E0B", "#10B981", "#64748B")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(52)
        self.setMaximumWidth(86)
        self._t = 0.0
        self._active_idx: int | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    def set_active_index(self, idx: int | None) -> None:
        self._active_idx = idx
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._t = (self._t + 0.025) % 1.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        if w < 10 or h < 40:
            return

        # 4 row origins matching the 4 rail buttons vertically
        y_starts = [h * 0.14, h * 0.38, h * 0.62, h * 0.86]
        y_ends = [h * 0.44, h * 0.48, h * 0.52, h * 0.56]
        elbow_xs = [w * 0.42, w * 0.54, w * 0.54, w * 0.42]

        for idx in range(4):
            col = QColor(self._COLORS[idx])
            boost = 220 if self._active_idx == idx else 135
            col.setAlpha(boost)

            path = QPainterPath()
            ys, ye, ex = y_starts[idx], y_ends[idx], elbow_xs[idx]
            dx_bend = ex + abs(ye - ys) * 0.35
            dx_bend = min(w - 8.0, dx_bend)
            path.moveTo(0.0, ys)
            path.lineTo(ex, ys)
            path.lineTo(dx_bend, ye)
            path.lineTo(w - 2.0, ye)

            p.setPen(QPen(col, 1.8 if self._active_idx == idx else 1.25))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)

            # Travelling pulse dot along trace
            pulse_t = (self._t + idx * 0.23) % 1.0
            pt = path.pointAtPercent(pulse_t)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col.red(), col.green(), col.blue(), 235))
            p.drawEllipse(pt, 2.4, 2.4)

            # Terminal node
            p.drawEllipse(QPointF(w - 2.5, ye), 2.1, 2.1)


class ParticleOrbWidget(QWidget):
    """60fps 3D volumetric holographic dust sphere (Stonic core centerpiece)."""

    def __init__(self, palette: CockpitPalette | None = None, *, num_points: int = 820, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self._phase = 0.0
        self._level = 0.0
        self._thinking = False
        self._active = False
        self._points: list[tuple[float, float, float, float]] = []
        rng = random.Random(42)
        for i in range(num_points):
            u = rng.random()
            r_shell = 0.16 + 0.84 * (u ** 0.55)
            theta = rng.uniform(0.0, math.tau)
            phi = math.acos(rng.uniform(-1.0, 1.0))
            x = r_shell * math.sin(phi) * math.cos(theta)
            y = r_shell * math.cos(phi)
            z = r_shell * math.sin(phi) * np.sin(theta) if hasattr(np, "sin") else r_shell * math.sin(phi) * math.sin(theta)
            self._points.append((float(x), float(y), float(z), rng.uniform(0.65, 1.45)))

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def set_audio_level(self, lvl: float) -> None:
        self._level = max(self._level * 0.7, min(1.0, float(lvl)))

    def set_thinking(self, thinking: bool) -> None:
        self._thinking = bool(thinking)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        speed = 0.032 if (self._thinking or self._active) else 0.011
        self._phase = (self._phase + speed) % (math.tau * 100.0)
        self._level *= 0.88
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        radius = min(w, h) * 0.34 * (1.0 + 0.09 * self._level + (0.04 * math.sin(self._phase * 3.0) if self._active else 0.0))
        if radius < 8:
            return

        r, g, b = self.palette_cfg.accent_rgb
        # Soft radial nebula halo matching Stonic core sphere
        halo = QRadialGradient(cx, cy, radius * 1.45)
        core_alpha = 88 if (self._active or self._thinking) else 56
        halo.setColorAt(0.0, QColor(r, g, b, core_alpha))
        halo.setColorAt(0.45, QColor(r, g, b, int(core_alpha * 0.40)))
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), radius * 1.45, radius * 1.45)

        # Whisper-thin outer ring
        p.setPen(QPen(QColor(r, g, b, 22 if not self._active else 58), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), radius * 1.05, radius * 1.05)

        ca, sa = math.cos(self._phase), math.sin(self._phase)
        cb, sb = math.cos(self._phase * 0.47), math.sin(self._phase * 0.47)

        projected: list[tuple[float, float, float, float]] = []
        for x, y, z, sz in self._points:
            # Rotate Y then slight X tilt
            x1 = x * ca - z * sa
            z1 = x * sa + z * ca
            y2 = y * cb - z1 * sb
            z2 = y * sb + z1 * cb
            projected.append((z2, cx + x1 * radius, cy + y2 * radius, sz))

        projected.sort(key=lambda item: item[0])
        p.setPen(Qt.PenStyle.NoPen)
        for z2, sx, sy, sz in projected:
            depth = (z2 + 1.15) / 2.3
            depth = max(0.08, min(1.0, depth))
            alpha = int((35 + 210 * (depth ** 1.4)) * (1.0 if not self._active else 1.1))
            alpha = min(255, alpha)
            if depth > 0.86:
                p.setBrush(QColor(235, 252, 255, alpha))
            else:
                p.setBrush(QColor(r, g, b, alpha))
            dot_r = sz * (0.55 + 0.65 * depth)
            p.drawEllipse(QPointF(sx, sy), dot_r, dot_r)


_WORLD_CONTINENTS: tuple[tuple[tuple[float, float], ...], ...] = (
    # North America
    ((-135, 62), (-125, 50), (-118, 35), (-105, 22), (-90, 20), (-82, 26), (-76, 36), (-66, 45), (-56, 52), (-70, 62), (-95, 68), (-125, 70)),
    # South America
    ((-78, 10), (-64, 10), (-50, 2), (-36, -6), (-40, -22), (-54, -36), (-68, -52), (-74, -40), (-72, -18), (-80, -4)),
    # Africa
    ((-16, 16), (-6, 34), (12, 36), (32, 30), (42, 12), (50, 10), (40, -10), (32, -28), (20, -34), (12, -20), (8, 4), (-8, 6)),
    # Europe & Eurasia
    ((-9, 38), (4, 46), (14, 54), (28, 60), (48, 66), (82, 70), (118, 66), (140, 56), (132, 38), (118, 22), (104, 12), (96, 18), (80, 10), (68, 24), (56, 26), (40, 32), (28, 40), (16, 40), (2, 42)),
    # Australia
    ((114, -22), (130, -14), (144, -18), (152, -28), (146, -38), (130, -34), (116, -32)),
)

_HOTSPOT_POLYS: tuple[tuple[tuple[float, float], ...], ...] = (
    # Sudan / Red Sea zone
    ((22, 22), (38, 20), (36, 8), (24, 10)),
    # Levant / Iran zone
    ((44, 38), (60, 36), (58, 26), (46, 28)),
)


class GlobeCanvasWidget(QWidget):
    """Animated 2D/3D Sat-Link tactical Earth with world continents matching stonic-theme-cyan."""

    def __init__(self, palette: CockpitPalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.mode_3d = True
        self._rot = -0.35
        self._nodes = [
            (-0.4, 0.3, "#F59E0B"),
            (0.25, 0.45, "#00E5FF"),
            (0.50, -0.15, "#EF4444"),
            (-0.15, -0.40, "#22E58B"),
            (0.10, 0.08, "#F59E0B"),
            (-0.62, -0.1, "#00E5FF"),
        ]
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def set_mode_3d(self, is_3d: bool) -> None:
        self.mode_3d = bool(is_3d)
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._rot = (self._rot + 0.012) % math.tau
        self.update()

    def _project_lonlat(self, lon_deg: float, lat_deg: float, cx: float, cy: float, rad: float) -> tuple[float, float, float]:
        lon = math.radians(lon_deg) + self._rot
        lat = math.radians(lat_deg)
        clat, slat = math.cos(lat), math.sin(lat)
        clon, slon = math.cos(lon), math.sin(lon)
        tilt = 0.25
        ct, st = math.cos(tilt), math.sin(tilt)
        x = clat * slon
        y0 = slat
        z0 = clat * clon
        y = y0 * ct - z0 * st
        z = y0 * st + z0 * ct
        return cx + x * rad, cy - y * rad, z

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb
        p.fillRect(QRectF(0, 0, w, h), QColor("#03070B"))

        cx, cy = w / 2.0, h / 2.0
        rad = max(20.0, min(w, h) * 0.44)

        if not self.mode_3d:
            p.setPen(QPen(QColor(r, g, b, 24), 1.0))
            for i in range(1, 6):
                y = h * i / 6.0
                p.drawLine(QPointF(8, y), QPointF(w - 8, y))
            for i in range(1, 8):
                x = w * i / 8.0
                p.drawLine(QPointF(x, 8), QPointF(x, h - 8))
            p.setPen(QPen(QColor(r, g, b, 90), 1.0))
            p.setBrush(QColor(11, 42, 68, 200))
            for poly_ll in _WORLD_CONTINENTS:
                pts = [QPointF(w * 0.5 + (lo / 180.0) * w * 0.45, h * 0.5 - (la / 90.0) * h * 0.42) for lo, la in poly_ll]
                p.drawPolygon(QPolygonF(pts))
            p.setPen(Qt.PenStyle.NoPen)
            for _nx, _ny, ncol in self._nodes:
                p.setBrush(QColor(ncol))
                p.drawEllipse(QPointF(cx + _nx * w * 0.36, cy + _ny * h * 0.34), 3.4, 3.4)
            return

        # Outer atmospheric halo
        glow = QRadialGradient(cx, cy, rad * 1.24)
        glow.setColorAt(0.0, QColor(12, 46, 82, 120))
        glow.setColorAt(0.75, QColor(r, g, b, 28))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), rad * 1.24, rad * 1.24)

        sphere = QPainterPath()
        sphere.addEllipse(QPointF(cx, cy), rad, rad)
        p.save()
        p.setClipPath(sphere)

        # Deep tactical ocean shading
        sg = QRadialGradient(cx - rad * 0.28, cy - rad * 0.28, rad * 1.22)
        sg.setColorAt(0.0, QColor(14, 52, 88))
        sg.setColorAt(0.65, QColor(5, 19, 36))
        sg.setColorAt(1.0, QColor(2, 7, 14))
        p.fillPath(sphere, sg)

        # Subtle lat/lon graticule
        p.setPen(QPen(QColor(r, g, b, 24), 0.9))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for frac in (-0.6, -0.3, 0.0, 0.3, 0.6):
            yy = cy + frac * rad
            xr = math.sqrt(max(0.0, 1.0 - frac * frac)) * rad
            p.drawEllipse(QPointF(cx, yy), xr, max(2.0, xr * 0.24))

        # World continents projected in 3D orthographic space
        for poly_ll in _WORLD_CONTINENTS:
            pts: list[QPointF] = []
            vis_count = 0
            for lo, la in poly_ll:
                px, py, pz = self._project_lonlat(lo, la, cx, cy, rad)
                if pz >= -0.05:
                    vis_count += 1
                else:
                    dx, dy = px - cx, py - cy
                    mag = max(1e-4, math.hypot(dx, dy))
                    px = cx + (dx / mag) * rad * 0.99
                    py = cy + (dy / mag) * rad * 0.99
                pts.append(QPointF(px, py))
            if vis_count >= 2:
                p.setPen(QPen(QColor(34, 134, 184, 175), 1.0))
                p.setBrush(QColor(11, 44, 70, 215))
                p.drawPolygon(QPolygonF(pts))

        # Highlight geopolitical alert polygons (crimson outlines like stonic-theme-cyan)
        for poly_ll in _HOTSPOT_POLYS:
            pts_h: list[QPointF] = []
            vis = 0
            for lo, la in poly_ll:
                px, py, pz = self._project_lonlat(lo, la, cx, cy, rad)
                if pz > 0.0:
                    vis += 1
                pts_h.append(QPointF(px, py))
            if vis >= 2:
                p.setPen(QPen(QColor(239, 68, 68, 220), 1.15))
                p.setBrush(QColor(239, 68, 68, 52))
                p.drawPolygon(QPolygonF(pts_h))

        # Glowing telemetry markers
        p.setPen(Qt.PenStyle.NoPen)
        for idx, (lon_off, lat_y, ncol) in enumerate(self._nodes):
            ang = self._rot + lon_off * math.pi
            z = math.sin(ang)
            if z > -0.1:
                px = cx + math.cos(ang) * rad * math.sqrt(max(0.0, 1.0 - lat_y * lat_y)) * 0.85
                py = cy + lat_y * rad * 0.85
                c = QColor(ncol)
                c.setAlpha(int(130 + 125 * max(0.0, z)))
                p.setBrush(c)
                p.drawEllipse(QPointF(px, py), 3.2, 3.2)
                c.setAlpha(48)
                p.setBrush(c)
                p.drawEllipse(QPointF(px, py), 7.5, 7.5)

        p.restore()
        p.setPen(QPen(QColor(r, g, b, 92), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), rad, rad)

        # BETA pill top-right & floating zoom +/- stack matching stonic-theme-cyan
        beta_r = QRectF(w - 50, 8, 42, 16)
        p.setPen(QPen(QColor("#00FFA3"), 0.9))
        p.setBrush(QColor(4, 38, 28, 225))
        p.drawRoundedRect(beta_r, 4, 4)
        p.setFont(QFont("Cascadia Mono", 7.5, QFont.Weight.Bold))
        p.setPen(QColor("#22E58B"))
        p.drawText(beta_r, Qt.AlignmentFlag.AlignCenter, "BETA")

        ctrl_r = QRectF(w - 30, cy - 30, 22, 60)
        p.setPen(QPen(QColor(r, g, b, 68), 1.0))
        p.setBrush(QColor(6, 12, 18, 225))
        p.drawRoundedRect(ctrl_r, 5, 5)
        p.setPen(QColor(pal.text_dim))
        p.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        for i, sym in enumerate(("+", "-", "⌂")):
            p.drawText(QRectF(ctrl_r.left(), ctrl_r.top() + i * 20, 22, 20), Qt.AlignmentFlag.AlignCenter, sym)


class AgentTownWidget(QWidget):
    """Tactical pixel-inspired Agent Town canvas matching Stonic's bottom-center hub."""

    def __init__(self, palette: CockpitPalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self._tick_n = 0
        self._agents = [
            {"name": "Nova", "x": 0.50, "y": 0.56, "color": "#00E5FF", "state": "READY"},
            {"name": "Alice", "x": 0.20, "y": 0.28, "color": "#38BDF8", "state": "IDLE"},
            {"name": "Bob", "x": 0.36, "y": 0.26, "color": "#F59E0B", "state": "IDLE"},
            {"name": "Carol", "x": 0.62, "y": 0.28, "color": "#10B981", "state": "IDLE"},
            {"name": "Dave", "x": 0.80, "y": 0.34, "color": "#A78BFA", "state": "IDLE"},
        ]
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(80)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def set_nova_status(self, state: str) -> None:
        self._agents[0]["state"] = state.upper()
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _step(self) -> None:
        self._tick_n += 1
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb

        # 16-bit Pixel Studio Office Floor matching stonic-theme-cyan.png
        p.fillRect(QRectF(0, 0, w, h), QColor("#090F1A"))
        p.setPen(QPen(QColor(24, 38, 58, 130), 1.0))
        tile = 20
        for x in range(0, int(w), tile):
            p.drawLine(x, 0, x, int(h))
        for y in range(0, int(h), tile):
            p.drawLine(0, y, int(w), y)

        # Rooms / blueprint walls with cyan inner wall strips
        p.setPen(QPen(QColor("#1B3B54"), 2.0))
        p.setBrush(QColor("#0F1927"))
        top_bay = QRectF(10, 32, w - 20, h * 0.39)
        left_bay = QRectF(10, h * 0.45, w * 0.50 - 12, h * 0.51)
        right_bay = QRectF(w * 0.50 + 4, h * 0.45, w * 0.50 - 14, h * 0.51)
        for bay in (top_bay, left_bay, right_bay):
            p.drawRoundedRect(bay, 4, 4)

        # Cyan wall baseboard highlight along hallways
        p.setPen(QPen(QColor(r, g, b, 110), 1.5))
        p.drawLine(QPointF(14, top_bay.bottom()), QPointF(w - 14, top_bay.bottom()))
        p.drawLine(QPointF(14, left_bay.top()), QPointF(left_bay.right() - 4, left_bay.top()))
        p.drawLine(QPointF(right_bay.left() + 4, right_bay.top()), QPointF(w - 14, right_bay.top()))

        # Subtle pixel-art wall posters / monitors inside bays
        for px_f in (0.14, 0.30, 0.55, 0.72):
            px = px_f * w - 16
            p.setPen(QPen(QColor(r, g, b, 90), 1.0))
            p.setBrush(QColor("#092234"))
            p.drawRect(QRectF(px, 37, 26, 9))

        # 4 Dual-monitor oak workstations + swivel chairs + potted plants in top bay
        desk_xs = [0.16, 0.34, 0.58, 0.77]
        for idx, dx in enumerate(desk_xs):
            rx = dx * w - 28
            ry = 56
            # Swivel chair back behind desk
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#233247"))
            p.drawRoundedRect(QRectF(rx + 18, ry + 18, 20, 12), 3, 3)
            # Dark oak desk top + keyboard mat
            p.setPen(QPen(QColor("#3D2B22"), 1.0))
            p.setBrush(QColor("#2A1E1A"))
            p.drawRoundedRect(QRectF(rx, ry, 56, 20), 2, 2)
            # Glowing dual monitors
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 229, 255, 190) if idx % 2 == 0 else QColor(245, 158, 11, 185))
            p.drawRect(QRectF(rx + 7, ry + 4, 18, 8))
            p.drawRect(QRectF(rx + 29, ry + 4, 18, 8))
            # Green pixel plant next to desk 1 & 3
            if idx in (0, 2):
                plx = rx - 14
                p.setBrush(QColor("#3E2723"))
                p.drawRect(QRectF(plx, ry + 10, 8, 8))
                p.setBrush(QColor("#10B981"))
                p.drawEllipse(QPointF(plx + 4, ry + 8), 6, 5)

        # Command lounge carpet & desk in bottom-left room
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 36, 56, 180))
        p.drawRect(QRectF(left_bay.left() + 14, left_bay.top() + 16, left_bay.width() - 28, left_bay.height() - 32))
        p.setPen(QPen(QColor(r, g, b, 80), 1.0))
        p.setBrush(QColor("#281D1B"))
        p.drawRoundedRect(QRectF(left_bay.left() + 26, left_bay.top() + 28, 76, 30), 4, 4)
        # Water cooler + plants
        p.setBrush(QColor("#38BDF8"))
        p.drawRect(QRectF(left_bay.right() - 26, left_bay.top() + 16, 12, 16))
        p.setBrush(QColor("#0F172A"))
        p.drawRect(QRectF(left_bay.right() - 26, left_bay.top() + 32, 12, 14))

        # Server racks & lab benches in bottom-right bay
        for i in range(4):
            sx = right_bay.left() + 20 + i * 32
            sy = right_bay.top() + 20
            p.setBrush(QColor("#0B1320"))
            p.setPen(QPen(QColor(r, g, b, 95), 1.0))
            p.drawRect(QRectF(sx, sy, 22, 38))
            led_col = QColor(pal.secondary if (self._tick_n + i) % 3 != 0 else pal.accent)
            p.setBrush(led_col)
            p.setPen(Qt.PenStyle.NoPen)
            for row_i in range(3):
                p.drawRect(QRectF(sx + 4, sy + 6 + row_i * 9, 5, 3))
                p.drawRect(QRectF(sx + 13, sy + 6 + row_i * 9, 4, 3))

        # Floating top agent chips bar (Alice | Bob | Carol | Dave)
        bar_x = max(16.0, w * 0.5 - 165.0)
        for idx, ag in enumerate(self._agents[1:]):
            bx = bar_x + idx * 84.0
            by = 5.0
            p.setPen(QPen(QColor(r, g, b, 68), 1.0))
            p.setBrush(QColor(11, 20, 31, 235))
            p.drawRoundedRect(QRectF(bx, by, 76, 22), 4, 4)
            p.setBrush(QColor(ag["color"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(bx + 11, by + 11), 3.0, 3.0)
            p.setPen(QColor(pal.text_dim))
            p.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
            p.drawText(QRectF(bx + 18, by, 54, 22), Qt.AlignmentFlag.AlignVCenter, ag["name"])

        # Pixel-art chibi characters + interactive hints
        for idx, ag in enumerate(self._agents):
            bob = math.sin(self._tick_n * 0.25 + idx * 1.4) * 1.8
            ax = ag["x"] * w
            ay = ag["y"] * h + bob
            col = QColor(ag["color"])
            p.setPen(Qt.PenStyle.NoPen)
            # Shadow & cyan selection ring for Nova
            p.setBrush(QColor(col.red(), col.green(), col.blue(), 60 if idx == 0 else 40))
            p.drawEllipse(QPointF(ax, ay + 8), 14 if idx == 0 else 10, 6 if idx == 0 else 4.5)
            # Torso
            p.setBrush(col)
            p.drawRect(QRectF(ax - 6, ay - 3, 12, 11))
            # Head + hair pixels
            p.setBrush(QColor("#FCD9B6"))
            p.drawRect(QRectF(ax - 5, ay - 13, 10, 9))
            p.setBrush(QColor("#5B3A29") if idx % 2 == 1 else QColor("#2B3040"))
            p.drawRect(QRectF(ax - 6, ay - 16, 12, 4))
            # Eyes
            p.setBrush(QColor("#0F172A"))
            p.drawRect(QRectF(ax - 3, ay - 9, 2, 2))
            p.drawRect(QRectF(ax + 1, ay - 9, 2, 2))

            if idx == 0:
                p.setPen(QPen(QColor(pal.warn), 1.0))
                p.setBrush(QColor(15, 22, 32, 220))
                p.drawRoundedRect(QRectF(ax + 10, ay - 18, 46, 15), 3, 3)
                p.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
                p.setPen(QColor(pal.warn))
                p.drawText(QRectF(ax + 10, ay - 18, 46, 15), Qt.AlignmentFlag.AlignCenter, "Press E")

            p.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
            p.setPen(QColor("#E2E8F0"))
            p.drawText(QRectF(ax - 24, ay + 9, 48, 12), Qt.AlignmentFlag.AlignCenter, ag["name"])


class OnboardingRingsCanvas(QWidget):
    """Concentric HUD radar reticle + rotating ticks + 3D Particle Orb for First Contact."""

    def __init__(self, palette: CockpitPalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self._angle = 0.0
        self._orb = ParticleOrbWidget(self.palette_cfg, num_points=320, parent=self)
        self._orb.set_active(True)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self._orb.set_palette_cfg(palette)
        self.update()

    def set_audio_level(self, lvl: float) -> None:
        self._orb.set_audio_level(lvl)

    def stop_anim(self) -> None:
        self._timer.stop()
        self._orb.stop_anim()

    def _tick(self) -> None:
        self._angle = (self._angle + 0.14) % 360.0
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        side = min(self.width(), self.height()) * 0.72
        self._orb.setGeometry(
            int((self.width() - side) / 2.0),
            int((self.height() - side) / 2.0),
            int(side),
            int(side),
        )

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        r_max = min(w, h) * 0.45
        if r_max < 24:
            return

        r, g, b = self.palette_cfg.accent_rgb
        # Atmospheric radial glow matching .ob-root:before
        atmo = QRadialGradient(cx, cy, r_max * 1.25)
        atmo.setColorAt(0.0, QColor(r, g, b, 34))
        atmo.setColorAt(0.55, QColor(r, g, b, 10))
        atmo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(atmo)
        p.drawEllipse(QPointF(cx, cy), r_max * 1.25, r_max * 1.25)

        # Base concentric rings (.ob-ring-base, .ob-ring-inner)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(r, g, b, 52), 1.0))
        p.drawEllipse(QPointF(cx, cy), r_max, r_max)
        p.setPen(QPen(QColor(r, g, b, 22), 1.0))
        p.drawEllipse(QPointF(cx, cy), r_max * 0.82, r_max * 0.82)
        p.drawEllipse(QPointF(cx, cy), r_max * 0.64, r_max * 0.64)

        # Rotating tick ring (.ob-ring-spin + .ob-ring-ticks)
        p.save()
        p.translate(cx, cy)
        p.rotate(self._angle)
        for i in range(72):
            ang = i * (2.0 * math.pi / 72.0)
            major = (i % 6 == 0)
            r0 = r_max * (0.87 if major else 0.90)
            r1 = r_max * 0.94
            p.setPen(QPen(QColor(r, g, b, 155 if major else 62), 1.3 if major else 0.9))
            p.drawLine(
                QPointF(math.cos(ang) * r0, math.sin(ang) * r0),
                QPointF(math.cos(ang) * r1, math.sin(ang) * r1),
            )
        p.restore()


_AVATAR_CACHE: dict[tuple[str, str, str], QPixmap] = {}


_MALE_PARTICLE_CACHE: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None


def _build_male_bust_particles(n: int = 2400) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sample a 3D volumetric particle point cloud from nova_male_particle.png (Screenshot 30)."""
    global _MALE_PARTICLE_CACHE
    if _MALE_PARTICLE_CACHE is not None:
        return _MALE_PARTICLE_CACHE
    path = ASSETS_DIR / "avatars" / "nova_male_particle.png"
    rng = np.random.default_rng(77)
    if path.exists():
        img = Image.open(path).convert("RGBA").resize((128, 128), Image.Resampling.BILINEAR)
        arr = np.asarray(img, dtype=np.float32)
        lum = (0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]) * (arr[..., 3] / 255.0)
        weights = np.power(np.maximum(0.0, lum), 1.35).ravel()
        total = float(weights.sum())
        if total > 1e-3:
            probs = weights / total
            chosen = rng.choice(128 * 128, size=n, replace=True, p=probs)
            ys = ((chosen // 128).astype(np.float32) + rng.uniform(-0.5, 0.5, n)) / 64.0 - 1.0
            xs = ((chosen % 128).astype(np.float32) + rng.uniform(-0.5, 0.5, n)) / 64.0 - 1.0
            zs = rng.normal(0.0, 0.14, n).astype(np.float32)
            _MALE_PARTICLE_CACHE = (xs, ys, zs)
            return _MALE_PARTICLE_CACHE
    # Fallback procedural bust cloud
    theta = rng.uniform(0.0, math.tau, n)
    ys = rng.uniform(-0.7, 0.75, n).astype(np.float32)
    rx = np.where(ys < 0.05, 0.34, 0.62)
    xs = (rx * np.cos(theta) * rng.uniform(0.2, 1.0, n)).astype(np.float32)
    zs = (0.28 * np.sin(theta)).astype(np.float32)
    _MALE_PARTICLE_CACHE = (xs, ys, zs)
    return _MALE_PARTICLE_CACHE


def load_avatar_pixmap(gender: str, hair: str, palette: CockpitPalette) -> QPixmap:
    """Load, theme-tint, and apply Stonic's feathered .ob-hero-light radial+bottom mask."""
    g_key = "male" if gender == "male" else "female"
    h_key = hair if (g_key == "female" and hair in ("straight", "bob", "wavy")) else ("particle" if g_key == "male" else "bob")
    cache_key = (g_key, h_key, palette.id)
    if cache_key in _AVATAR_CACHE:
        return _AVATAR_CACHE[cache_key]

    fname = "nova_male_particle.png" if g_key == "male" else f"nova_female_{h_key}.png"
    path = ASSETS_DIR / "avatars" / fname
    if not path.exists():
        pm = QPixmap(512, 512)
        pm.fill(Qt.GlobalColor.transparent)
        _AVATAR_CACHE[cache_key] = pm
        return pm

    img = Image.open(path).convert("RGBA")
    arr = np.asarray(img, dtype=np.float32)
    H, W = arr.shape[:2]

    # Soft feathered radial + bottom vignette matching .ob-hero-light CSS mask
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W * 0.5) / (W * 0.5)
    ny = (yy - H * 0.48) / (H * 0.5)
    rad = np.sqrt(nx * nx + ny * ny)
    rad_mask = np.clip((0.92 - rad) / 0.34, 0.0, 1.0)
    yf = yy / float(H)
    bot_mask = np.clip((0.94 - yf) / 0.28, 0.0, 1.0)
    top_mask = np.clip((yf - 0.04) / 0.08, 0.0, 1.0)
    feather = rad_mask * bot_mask * top_mask
    arr[..., 3] = arr[..., 3] * feather

    if palette.id != "cyan":
        lum = (0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]) / 255.0
        ar, ag, ab = palette.accent_rgb
        tint = np.array([ar, ag, ab], dtype=np.float32)
        white = np.array([255.0, 255.0, 255.0], dtype=np.float32)
        mix_w = np.clip((lum - 0.55) / 0.45, 0.0, 1.0)[..., None]
        col = tint[None, None] * lum[..., None] * 1.15 * (1.0 - mix_w) + white[None, None] * mix_w
        arr[..., :3] = np.clip(col, 0.0, 255.0)
    out = np.ascontiguousarray(arr.astype(np.uint8))
    qimg = QImage(out.data, out.shape[1], out.shape[0], out.shape[1] * 4, QImage.Format.Format_RGBA8888).copy()
    pm = QPixmap.fromImage(qimg)
    _AVATAR_CACHE[cache_key] = pm
    return pm


def draw_radar_reticle(p: QPainter, cx: float, cy: float, r_max: float, angle: float, palette: CockpitPalette, *, grid: bool = False) -> None:
    """Draw Stonic's whisper-subtle concentric HUD rings & 72 rotating ticks."""
    r, g, b = palette.accent_rgb
    atmo = QRadialGradient(cx, cy, r_max * 1.20)
    atmo.setColorAt(0.0, QColor(r, g, b, 24))
    atmo.setColorAt(0.50, QColor(r, g, b, 8))
    atmo.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(atmo)
    p.drawEllipse(QPointF(cx, cy), r_max * 1.20, r_max * 1.20)

    if grid:
        clip = QPainterPath()
        clip.addEllipse(QPointF(cx, cy), r_max * 0.74, r_max * 0.74)
        p.save()
        p.setClipPath(clip)
        p.setPen(QPen(QColor(r, g, b, 7), 1.0))
        step = max(20.0, r_max * 0.16)
        x = cx - r_max
        while x <= cx + r_max:
            p.drawLine(QPointF(x, cy - r_max), QPointF(x, cy + r_max))
            x += step
        y = cy - r_max
        while y <= cy + r_max:
            p.drawLine(QPointF(cx - r_max, y), QPointF(cx + r_max, y))
            y += step
        p.restore()

    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(r, g, b, 34), 1.0))
    p.drawEllipse(QPointF(cx, cy), r_max, r_max)
    p.setPen(QPen(QColor(r, g, b, 14), 1.0))
    p.drawEllipse(QPointF(cx, cy), r_max * 0.86, r_max * 0.86)

    p.save()
    p.translate(cx, cy)
    p.rotate(angle)
    for i in range(72):
        ang = i * (2.0 * math.pi / 72.0)
        major = i % 6 == 0
        r0 = r_max * (0.915 if major else 0.945)
        r1 = r_max * 0.975
        p.setPen(QPen(QColor(r, g, b, 105 if major else 36), 1.2 if major else 0.85))
        p.drawLine(
            QPointF(math.cos(ang) * r0, math.sin(ang) * r0),
            QPointF(math.cos(ang) * r1, math.sin(ang) * r1),
        )
    p.restore()


class HologramAvatarCanvas(QWidget):
    """Unified 60fps First Contact stage: renders either the dense Galaxy Core or volumetric Hologram Bust."""

    def __init__(self, palette: CockpitPalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.mode = "galaxy"  # "galaxy" | "avatar"
        self.gender = "female"
        self.hair = "bob"
        self.subtitle_primary = ""
        self.subtitle_secondary = ""
        self._angle = 0.0
        self._phase = 0.0
        self._level = 0.0

        # Precompute 1,900 galaxy micro-particles (x, y, z, radius, shell) for Screenshot 29 density
        rng = np.random.default_rng(2026)
        n = 1900
        shells = rng.choice([0, 1, 2], size=n, p=[0.26, 0.34, 0.40])
        radii = np.where(shells == 0, rng.uniform(0.02, 0.34, n), np.where(shells == 1, rng.uniform(0.30, 0.68, n), rng.uniform(0.55, 1.0, n)))
        theta = rng.uniform(0.0, math.tau, n)
        phi = np.arccos(rng.uniform(-1.0, 1.0, n))
        self._gx = (radii * np.sin(phi) * np.cos(theta)).astype(np.float32)
        self._gy = (radii * np.cos(phi)).astype(np.float32)
        self._gz = (radii * np.sin(phi) * np.sin(theta)).astype(np.float32)
        self._gshell = shells
        self._gsize = rng.uniform(0.7, 1.75, n).astype(np.float32)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def set_galaxy_mode(self) -> None:
        self.mode = "galaxy"
        self.update()

    def set_avatar(self, gender: str, hair: str = "bob") -> None:
        self.mode = "avatar"
        self.gender = gender
        self.hair = hair
        self.update()

    def set_mode(self, mode: str, gender: str | None = None, hair: str | None = None) -> None:
        self.mode = "galaxy" if mode == "galaxy" else "avatar"
        if gender is not None:
            self.gender = gender
        if hair is not None:
            self.hair = hair
        self.update()

    def set_subtitles(self, primary: str = "", secondary: str = "") -> None:
        self.subtitle_primary = primary
        self.subtitle_secondary = secondary
        self.update()

    def set_audio_level(self, lvl: float) -> None:
        self._level = max(self._level * 0.72, min(1.0, float(lvl)))

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._angle = (self._angle + 0.12) % 360.0
        self._phase = (self._phase + 0.015) % math.tau
        self._level *= 0.88
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0
        r_max = min(w, h) * 0.45
        if r_max < 24:
            return

        pal = self.palette_cfg
        r, g, b = pal.accent_rgb
        draw_radar_reticle(p, cx, cy, r_max, self._angle, pal, grid=(self.mode == "avatar"))

        if self.mode == "galaxy":
            rad = r_max * 0.78 * (1.0 + 0.08 * self._level)
            core = QRadialGradient(cx, cy, rad * 0.42)
            core.setColorAt(0.0, QColor(245, 252, 255, 245))
            core.setColorAt(0.28, QColor(145, 215, 255, 165) if pal.id == "cyan" else QColor(r, g, b, 175))
            core.setColorAt(0.65, QColor(45, 130, 235, 65) if pal.id == "cyan" else QColor(r, g, b, 60))
            core.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(core)
            p.drawEllipse(QPointF(cx, cy), rad * 0.48, rad * 0.48)

            ca, sa = math.cos(self._phase), math.sin(self._phase)
            cb, sb = math.cos(self._phase * 0.35), math.sin(self._phase * 0.35)
            x1 = self._gx * ca - self._gz * sa
            z1 = self._gx * sa + self._gz * ca
            y2 = self._gy * cb - z1 * sb
            z2 = self._gy * sb + z1 * cb

            xs = cx + x1 * rad
            ys = cy + y2 * rad
            depths = np.clip((z2 + 1.1) / 2.2, 0.12, 1.0)
            p.setPen(Qt.PenStyle.NoPen)
            c_outer = QColor(68, 138, 255) if pal.id == "cyan" else QColor(r, g, b)
            c_mid = QColor(145, 215, 255) if pal.id == "cyan" else QColor(pal.accent_hot)
            c_core = QColor(240, 250, 255)
            for i in range(0, len(xs), 1):
                al = int(38 + 185 * depths[i])
                sh = self._gshell[i]
                col = c_core if sh == 0 else (c_mid if sh == 1 else c_outer)
                col.setAlpha(al)
                p.setBrush(col)
                dr = float(self._gsize[i]) * (0.55 + 0.55 * float(depths[i]))
                p.drawEllipse(QPointF(float(xs[i]), float(ys[i])), dr, dr)
        else:
            if self.gender == "male":
                # Volumetric 3D particle silhouette bust matching Screenshot (30)
                mx, my, mz = _build_male_bust_particles()
                ca, sa = math.cos(math.sin(self._phase * 0.7) * 0.14), math.sin(math.sin(self._phase * 0.7) * 0.14)
                x1 = mx * ca - mz * sa
                z1 = mx * sa + mz * ca
                scale = r_max * (0.86 + 0.03 * self._level)
                pxs = cx + x1 * scale
                pys = cy + my * scale * 0.92 + math.sin(self._phase * 1.4) * 2.5
                p.setPen(Qt.PenStyle.NoPen)
                c_hi = QColor(175, 226, 255) if pal.id == "cyan" else QColor(pal.accent_hot)
                c_lo = QColor(58, 134, 245) if pal.id == "cyan" else QColor(r, g, b)
                for i in range(len(pxs)):
                    dep = float(np.clip((z1[i] + 0.35) / 0.70, 0.15, 1.0))
                    al = int(45 + 165 * dep)
                    c = QColor(c_hi if (i % 5 == 0) else c_lo)
                    c.setAlpha(al)
                    p.setBrush(c)
                    dr = 0.8 + 0.9 * dep
                    p.drawEllipse(QPointF(float(pxs[i]), float(pys[i])), dr, dr)
            else:
                # Soft cyan core mist behind feathered hologram bust
                mist = QRadialGradient(cx, cy - r_max * 0.06, r_max * 0.82)
                mist.setColorAt(0.0, QColor(r, g, b, 34))
                mist.setColorAt(0.55, QColor(r, g, b, 12))
                mist.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(mist)
                p.drawEllipse(QPointF(cx, cy - r_max * 0.06), r_max * 0.82, r_max * 0.82)

                pm = load_avatar_pixmap(self.gender, self.hair, pal)
                bob = math.sin(self._phase * 1.4) * 2.5
                pulse = 1.0 + 0.015 * math.sin(self._phase * 2.0) + 0.04 * self._level
                box_d = r_max * 1.68 * pulse
                dst = QRectF(cx - box_d / 2.0, cy - box_d * 0.52 + bob, box_d, box_d)
                p.drawPixmap(dst, pm, QRectF(pm.rect()))

        if self.subtitle_primary or self.subtitle_secondary:
            sw = max(260.0, r_max * 1.72)
            sy = cy + r_max * 0.50
            p.setFont(QFont("Bahnschrift SemiCondensed", 12, QFont.Weight.DemiBold))
            p.setPen(QColor("#F2FAFD"))
            p.drawText(
                QRectF(cx - sw / 2.0, sy, sw, 26),
                Qt.AlignmentFlag.AlignCenter,
                self.subtitle_primary,
            )
            if self.subtitle_secondary:
                p.setFont(QFont("Bahnschrift SemiCondensed", 11, QFont.Weight.Normal))
                p.setPen(QColor("#5B7382"))
                p.drawText(
                    QRectF(cx - sw / 2.0, sy + 24, sw, 30),
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                    self.subtitle_secondary,
                )


class HairstyleCarouselWidget(QWidget):
    """3-card holographic hairstyle chooser matching Screenshot (32)."""

    hair_changed = Signal(str)
    confirmed = Signal(str)

    _STYLES = (
        ("straight", "Straight hair", "Long, silky flowing straight silhouette"),
        ("bob", "Short bob", "Short, soft chin-length bob"),
        ("wavy", "Wavy hair", "Soft natural shoulder-length waves"),
    )

    def __init__(self, palette: CockpitPalette | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self._idx = 1  # default: Short bob
        self._phase = 0.0
        self.setMinimumHeight(290)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(24)

    def sizeHint(self) -> QSize:
        return QSize(820, 320)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def set_hair(self, hair: str) -> None:
        for i, (hid, _, _) in enumerate(self._STYLES):
            if hid == hair:
                self._idx = i
                self.update()
                return

    @property
    def selected_hair(self) -> str:
        return self._STYLES[self._idx][0]

    @property
    def selected_title(self) -> str:
        return self._STYLES[self._idx][1]

    @property
    def selected_desc(self) -> str:
        return self._STYLES[self._idx][2]

    def step(self, delta: int) -> None:
        self._idx = (self._idx + delta) % len(self._STYLES)
        self.hair_changed.emit(self.selected_hair)
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.03) % math.tau
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.position().x()
            w = float(self.width())
            if x < w * 0.34:
                self.step(-1)
            elif x > w * 0.66:
                self.step(1)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = float(self.width()), float(self.height())
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb

        # Perspective wireframe floor vanishing subtly at edges (Screenshot 32)
        p.setPen(QPen(QColor(r, g, b, 12), 1.0))
        floor_y = h * 0.68
        for k in range(7):
            yy = floor_y + k * (h - floor_y) / 6.5
            p.drawLine(QPointF(w * 0.08, yy), QPointF(w * 0.92, yy))
        for k in range(-5, 6):
            p.drawLine(QPointF(w * 0.5 + k * w * 0.055, floor_y), QPointF(w * 0.5 + k * w * 0.125, h))

        slots = [
            ((self._idx - 1) % 3, w * 0.22, h * 0.43, min(w * 0.24, h * 0.58), 0.36, False),
            ((self._idx + 1) % 3, w * 0.78, h * 0.43, min(w * 0.24, h * 0.58), 0.36, False),
            (self._idx, w * 0.50, h * 0.42, min(w * 0.36, h * 0.80), 1.0, True),
        ]
        for s_idx, cx, cy, sz, alpha, is_center in slots:
            hid, title, _ = self._STYLES[s_idx]
            pm = load_avatar_pixmap("female", hid, pal)
            bob = math.sin(self._phase + s_idx) * (2.2 if is_center else 1.0)
            ped_y = cy + sz * 0.44

            p.save()
            p.setOpacity(alpha)
            if is_center:
                # Overhead cyan spotlight bloom (Screenshot 32)
                spot = QRadialGradient(cx, cy - sz * 0.12, sz * 0.65)
                spot.setColorAt(0.0, QColor(r, g, b, 34))
                spot.setColorAt(0.6, QColor(r, g, b, 10))
                spot.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(spot)
                p.drawEllipse(QPointF(cx, cy), sz * 0.65, sz * 0.65)

            for mult, pa in ((0.46, 105 if is_center else 48), (0.36, 58 if is_center else 26), (0.24, 34 if is_center else 15)):
                p.setPen(QPen(QColor(r, g, b, pa), 1.1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, ped_y), sz * mult, sz * mult * 0.20)
            if is_center:
                glow = QRadialGradient(cx, ped_y, sz * 0.34)
                glow.setColorAt(0.0, QColor(r, g, b, 125))
                glow.setColorAt(1.0, QColor(r, g, b, 0))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(glow)
                p.drawEllipse(QPointF(cx, ped_y), sz * 0.34, sz * 0.12)
                # Center cyan indicator dash under pedestal
                p.setBrush(QColor(pal.accent))
                p.drawRect(QRectF(cx - 10, ped_y + sz * 0.13, 20, 2.0))

            dst = QRectF(cx - sz / 2.0, cy - sz * 0.50 + bob, sz, sz)
            p.drawPixmap(dst, pm, QRectF(pm.rect()))
            if not is_center:
                p.setFont(QFont("Bahnschrift SemiCondensed", 10, QFont.Weight.DemiBold))
                p.setPen(QColor(pal.text_muted))
                p.drawText(QRectF(cx - 80, ped_y + 18, 160, 22), Qt.AlignmentFlag.AlignCenter, title)
            p.restore()


class VoiceNotePillWidget(QWidget):
    """Animated glowing capsule voice-note player matching Screenshot (43)."""

    finished = Signal()

    def __init__(self, palette: CockpitPalette | None = None, duration_s: int = 15, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.duration_s = duration_s
        self._playing = False
        self._progress = 0.28
        self._bars = [
            0.35, 0.72, 0.50, 0.90, 0.62, 0.85, 0.45, 0.78, 0.96, 0.55, 0.70, 0.40,
            0.60, 0.32, 0.52, 0.68, 0.42, 0.58, 0.30, 0.48, 0.72, 0.50, 0.38, 0.62,
            0.44, 0.30, 0.55, 0.42, 0.28, 0.40, 0.25, 0.32,
        ]
        self.setFixedHeight(54)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def set_palette_cfg(self, palette: CockpitPalette) -> None:
        self.palette_cfg = palette
        self.update()

    def start_playing(self) -> None:
        self._playing = True
        self._progress = 0.0
        self._timer.start(50)
        self.update()

    def start_play(self) -> None:
        self.start_playing()

    def stop_play(self) -> None:
        self.stop_anim()

    def toggle_play(self) -> None:
        self._playing = not self._playing
        if self._playing:
            if self._progress >= 1.0:
                self._progress = 0.0
            self._timer.start(50)
        else:
            self._timer.stop()
        self.update()

    def stop_anim(self) -> None:
        self._playing = False
        self._timer.stop()

    def _tick(self) -> None:
        self._progress += 0.05 / float(max(1, self.duration_s))
        if self._progress >= 1.0:
            self._progress = 1.0
            self._playing = False
            self._timer.stop()
            self.finished.emit()
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_play()
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb

        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        p.setBrush(QColor(8, 22, 32, 235))
        p.setPen(QPen(QColor(r, g, b, 155), 1.3))
        p.drawRoundedRect(rect, h / 2.0, h / 2.0)

        # Play/Pause circle button on left
        btn_r = 16.0
        bx, by = 27.0, h / 2.0
        p.setPen(QPen(QColor(r, g, b, 180), 1.1))
        p.setBrush(QColor(r, g, b, 40))
        p.drawEllipse(QPointF(bx, by), btn_r, btn_r)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.text))
        if self._playing:
            p.drawRect(QRectF(bx - 4.5, by - 5.5, 3.0, 11.0))
            p.drawRect(QRectF(bx + 1.5, by - 5.5, 3.0, 11.0))
        else:
            tri = QPolygonF([QPointF(bx - 3.5, by - 6.0), QPointF(bx + 6.5, by), QPointF(bx - 3.5, by + 6.0)])
            p.drawPolygon(tri)

        # Waveform bars
        wx0, wx1 = 56.0, w - 62.0
        n = len(self._bars)
        slot = max(4.0, (wx1 - wx0) / n)
        bar_w = max(2.0, min(3.5, slot * 0.56))
        for i, val in enumerate(self._bars):
            frac = i / float(max(1, n - 1))
            active = frac <= self._progress
            bh = max(4.0, (h - 22.0) * val)
            p.setBrush(QColor(pal.text if active else QColor(r, g, b, 75)))
            p.drawRoundedRect(QRectF(wx0 + i * slot, by - bh / 2.0, bar_w, bh), bar_w / 2.0, bar_w / 2.0)

        rem = max(0, int(round(self.duration_s * (1.0 - self._progress)))) if self._playing else self.duration_s
        p.setFont(QFont("Consolas", 9.5))
        p.setPen(QColor(pal.text_dim))
        p.drawText(QRectF(w - 56.0, 0, 44.0, h), Qt.AlignmentFlag.AlignCenter, f"0:{rem:02d}")


class PhoneRemoteMockupWidget(QWidget):
    """Floating HEYNOVA REMOTE smartphone mockup matching Screenshot (52)."""

    def __init__(
        self,
        palette: CockpitPalette | None = None,
        *,
        assistant_name: str = "Nova",
        gender: str = "female",
        hair: str = "bob",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.assistant_name = assistant_name or "Nova"
        self.gender = gender
        self.hair = hair
        self._phase = 0.0
        self.setFixedSize(188, 344)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)

    def set_state(self, palette: CockpitPalette, name: str, gender: str, hair: str) -> None:
        self.palette_cfg = palette
        self.assistant_name = name or "Nova"
        self.gender = gender
        self.hair = hair
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.08) % math.tau
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = float(self.width()), float(self.height())
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb

        p.save()
        p.translate(w / 2.0, h / 2.0)
        p.rotate(-5.0)
        p.translate(-w / 2.0, -h / 2.0)

        phone_rect = QRectF(14, 14, w - 28, h - 28)
        p.setPen(QPen(QColor(r, g, b, 150), 1.6))
        p.setBrush(QColor(5, 11, 18, 248))
        p.drawRoundedRect(phone_rect, 24, 24)

        # Dynamic island pill
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#020407"))
        p.drawRoundedRect(QRectF(w / 2.0 - 22, 22, 44, 11), 5.5, 5.5)

        p.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
        p.setPen(QColor(pal.accent))
        p.drawText(QRectF(14, 40, w - 28, 14), Qt.AlignmentFlag.AlignCenter, "HEYNOVA REMOTE")

        p.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        p.setPen(QColor(pal.text))
        p.drawText(QRectF(14, 54, w - 28, 20), Qt.AlignmentFlag.AlignCenter, self.assistant_name)

        p.setFont(QFont("Consolas", 7.5))
        p.setPen(QColor(pal.secondary))
        p.drawText(QRectF(14, 75, w - 28, 14), Qt.AlignmentFlag.AlignCenter, "● Your PC · 0:06")

        # Avatar inside phone screen
        pm = load_avatar_pixmap(self.gender, self.hair, pal)
        av_rect = QRectF(w / 2.0 - 54, 92, 108, 108)
        p.drawPixmap(av_rect, pm, QRectF(pm.rect()))

        # Animated call waveform
        wy = 224.0
        for i in range(9):
            bx = w / 2.0 - 30.0 + i * 7.5
            bh = 5.0 + 13.0 * abs(math.sin(self._phase + i * 0.65))
            p.setBrush(QColor(pal.text))
            p.drawRoundedRect(QRectF(bx, wy - bh / 2.0, 3.6, bh), 1.8, 1.8)

        # Call control circles (mic, speaker, end)
        cy = 272.0
        for cx_off, bg_c, sym in ((-36, QColor(30, 48, 66), "🎙"), (0, QColor(30, 48, 66), "🔊"), (36, QColor("#EF4444"), "✕")):
            p.setBrush(bg_c)
            p.drawEllipse(QPointF(w / 2.0 + cx_off, cy), 14, 14)
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            p.drawText(QRectF(w / 2.0 + cx_off - 14, cy - 14, 28, 28), Qt.AlignmentFlag.AlignCenter, sym)
            p.setPen(Qt.PenStyle.NoPen)

        p.restore()
