"""Capture-excluded 'SHOW ME' live desktop control cinema demo overlay."""

from __future__ import annotations

import ctypes
import math
import os
import time
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPen,
    QPolygonF,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import QApplication, QWidget

from heynova.cockpit_theme import (
    CockpitPalette,
    draw_radar_reticle,
    get_cockpit_palette,
    load_avatar_pixmap,
)

WDA_EXCLUDEFROMCAPTURE = 0x11


class ShowMeDemoOverlay(QWidget):
    """Fullscreen capture-excluded live desktop demonstration matching Screenshots 45-50."""

    finished = Signal()

    def __init__(
        self,
        *,
        palette: CockpitPalette | None = None,
        assistant_name: str = "Nova",
        operator_name: str = "Operator",
        gender: str = "female",
        hair: str = "bob",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.palette_cfg = palette or get_cockpit_palette("cyan")
        self.assistant_name = assistant_name or "Nova"
        self.operator_name = operator_name or "Operator"
        self.gender = gender
        self.hair = hair
        self._t0 = 0.0
        self._duration_s = 9.0
        self._running = False
        self._on_finished: Callable[[], None] | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

        self._esc_sc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._esc_sc.activated.connect(self.stop)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self, on_finished: Callable[[], None] | None = None) -> None:
        self._on_finished = on_finished
        scr = QApplication.primaryScreen()
        if scr is not None:
            self.setGeometry(scr.geometry())
        else:
            self.setGeometry(0, 0, 1920, 1080)
        self._t0 = time.monotonic()
        self._running = True
        self.show()
        self.raise_()
        self.activateWindow()
        self._apply_capture_exclusion()
        self._timer.start(16)

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._timer.stop()
        self.hide()
        cb, self._on_finished = self._on_finished, None
        self.finished.emit()
        if cb is not None:
            cb()

    def _apply_capture_exclusion(self) -> None:
        if os.name != "nt":
            return
        try:
            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            pass

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.stop()
            return
        super().keyPressEvent(event)

    def _tick(self) -> None:
        if not self._running:
            return
        if time.monotonic() - self._t0 >= self._duration_s:
            self.stop()
            return
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w, h = float(self.width()), float(self.height())
        el = max(0.0, time.monotonic() - self._t0) if self._t0 > 0 else 0.0
        pal = self.palette_cfg
        r, g, b = pal.accent_rgb

        # Subtle dark cinema veil + edge glow
        p.fillRect(QRectF(0, 0, w, h), QColor(2, 6, 12, 72))

        edge_pulse = 0.65 + 0.35 * math.sin(el * 2.2)
        border_w = 24.0
        for rect, p1, p2 in (
            (QRectF(0, 0, w, border_w), QPointF(0, 0), QPointF(0, border_w)),
            (QRectF(0, h - border_w, w, border_w), QPointF(0, h), QPointF(0, h - border_w)),
            (QRectF(0, 0, border_w, h), QPointF(0, 0), QPointF(border_w, 0)),
            (QRectF(w - border_w, 0, border_w, h), QPointF(w, 0), QPointF(w - border_w, 0)),
        ):
            grad = QLinearGradient(p1, p2)
            grad.setColorAt(0.0, QColor(r, g, b, int(130 * edge_pulse)))
            grad.setColorAt(1.0, QColor(r, g, b, 0))
            p.fillRect(rect, grad)

        # 4 cyan corner L-brackets
        m = 18.0
        bl = 28.0
        p.setPen(QPen(QColor(r, g, b, 210), 2.0))
        for cx, cy, dx, dy in (
            (m, m, 1, 1),
            (w - m, m, -1, 1),
            (m, h - m, 1, -1),
            (w - m, h - m, -1, -1),
        ):
            p.drawLine(QPointF(cx, cy), QPointF(cx + dx * bl, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy * bl))

        # Top-right ESC STOP pill
        esc_rect = QRectF(w - 134, 24, 108, 30)
        p.setPen(QPen(QColor(r, g, b, 110), 1.0))
        p.setBrush(QColor(8, 16, 26, 215))
        p.drawRoundedRect(esc_rect, 5, 5)
        p.setPen(QPen(QColor(255, 255, 255, 160), 1.0))
        p.drawRoundedRect(QRectF(esc_rect.left() + 8, esc_rect.top() + 5, 36, 20), 3, 3)
        p.setFont(QFont("Consolas", 8.5, QFont.Weight.Bold))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(esc_rect.left() + 8, esc_rect.top() + 5, 36, 20), Qt.AlignmentFlag.AlignCenter, "ESC")
        p.setPen(QColor(pal.text_muted))
        p.drawText(QRectF(esc_rect.left() + 48, esc_rect.top(), 52, 30), Qt.AlignmentFlag.AlignCenter, "STOP")

        # Timeline states
        apps_done = el >= 1.2
        disp_prog = min(1.0, max(0.0, (el - 1.5) / 2.6))
        snd_prog = min(1.0, max(0.0, (el - 4.3) / 2.6))
        disp_pct = int(100 - 60 * disp_prog)
        snd_pct = int(11 + 19 * snd_prog) if el >= 4.3 else 30

        # Top-left HEYNOVA SYSTEM CONTROL card
        sc_rect = QRectF(36, 36, 316, 152)
        p.setPen(QPen(QColor(r, g, b, 120), 1.1))
        p.setBrush(QColor(8, 16, 25, 224))
        p.drawRoundedRect(sc_rect, 6, 6)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(r, g, b, 230))
        p.drawRect(QRectF(sc_rect.left() + 14, sc_rect.top() + 17, 7, 7))

        f_hdr = QFont("Consolas", 10, QFont.Weight.Bold)
        f_hdr.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(f_hdr)
        p.setPen(QColor(pal.accent))
        p.drawText(QRectF(sc_rect.left() + 28, sc_rect.top() + 12, 270, 18), Qt.AlignmentFlag.AlignVCenter, "HEYNOVA SYSTEM CONTROL")

        p.setFont(QFont("Consolas", 8))
        p.setPen(QColor(pal.text_muted))
        p.drawText(
            QRectF(sc_rect.left() + 14, sc_rect.top() + 34, 280, 16),
            Qt.AlignmentFlag.AlignVCenter,
            f"CONTROLLED BY {self.assistant_name.upper()}",
        )

        rows = [
            ("APPS", "2 windows moved aside" if apps_done else "Standing by", pal.secondary if apps_done else pal.text_muted),
            (
                "DISPLAY",
                f"Brightness 100% → {disp_pct}%" if el >= 1.5 else "Standing by",
                pal.secondary if disp_prog >= 1.0 else (pal.warn if el >= 1.5 else pal.text_muted),
            ),
            (
                "SOUND",
                f"Volume 11% → {snd_pct}%" if el >= 4.3 else "Standing by",
                pal.secondary if snd_prog >= 1.0 else (pal.warn if el >= 4.3 else pal.text_muted),
            ),
        ]
        for idx, (tag, desc, col) in enumerate(rows):
            ry = sc_rect.top() + 62 + idx * 28
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            p.drawRect(QRectF(sc_rect.left() + 16, ry + 5, 6, 6))
            p.setFont(QFont("Consolas", 8.5, QFont.Weight.Bold))
            p.setPen(QColor(pal.text_dim))
            p.drawText(QRectF(sc_rect.left() + 30, ry, 72, 18), Qt.AlignmentFlag.AlignVCenter, tag)
            p.setFont(QFont("Segoe UI", 9.5, QFont.Weight.DemiBold))
            p.setPen(QColor(pal.text if col != pal.text_muted else pal.text_muted))
            p.drawText(QRectF(sc_rect.left() + 108, ry, 195, 18), Qt.AlignmentFlag.AlignVCenter, desc)

        # Center Hologram Avatar + title (appears from t=1.0s onwards)
        if el >= 0.8:
            av_alpha = min(1.0, (el - 0.8) / 0.8)
            p.save()
            p.setOpacity(av_alpha)
            cx, cy = w * 0.50, h * 0.43
            rad = min(w, h) * 0.19
            draw_radar_reticle(p, cx, cy, rad, el * 14.0, pal, grid=True)
            pm = load_avatar_pixmap(self.gender, self.hair, pal)
            d = rad * 1.62
            p.drawPixmap(QRectF(cx - d / 2.0, cy - d / 2.0, d, d), pm, QRectF(pm.rect()))

            f_name = QFont("Segoe UI", 22, QFont.Weight.Bold)
            f_name.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 7.0)
            p.setFont(f_name)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(cx - 240, cy + rad + 10, 480, 34), Qt.AlignmentFlag.AlignCenter, self.assistant_name.upper())

            f_sub = QFont("Consolas", 9.5, QFont.Weight.Bold)
            f_sub.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.2)
            p.setFont(f_sub)
            p.setPen(QColor(pal.accent))
            p.drawText(
                QRectF(cx - 280, cy + rad + 44, 560, 20),
                Qt.AlignmentFlag.AlignCenter,
                f"RUNNING AT HALF POWER  ·  FOR {self.operator_name.upper()}",
            )
            p.restore()

        # Bottom-right QUICK CONTROLS card + animated cursor
        qc_rect = QRectF(w - 360, h - 200, 316, 122)
        p.setPen(QPen(QColor(r, g, b, 130), 1.1))
        p.setBrush(QColor(7, 15, 24, 232))
        p.drawRoundedRect(qc_rect, 6, 6)

        p.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(qc_rect.left() + 16, qc_rect.top() + 12, 160, 18), Qt.AlignmentFlag.AlignVCenter, "QUICK CONTROLS")
        p.setPen(QColor(pal.accent))
        p.drawText(QRectF(qc_rect.right() - 120, qc_rect.top() + 12, 104, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.assistant_name.upper())

        sliders = [("☀", disp_pct), ("🔊", snd_pct)]
        slider_positions: list[QPointF] = []
        for idx, (ico, val) in enumerate(sliders):
            sy = qc_rect.top() + 54 + idx * 38
            p.setFont(QFont("Segoe UI", 11))
            p.setPen(QColor(pal.accent))
            p.drawText(QRectF(qc_rect.left() + 14, sy - 10, 24, 20), Qt.AlignmentFlag.AlignCenter, ico)

            sx0, sx1 = qc_rect.left() + 48, qc_rect.right() - 62
            p.setPen(QPen(QColor(255, 255, 255, 36), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(sx0, sy), QPointF(sx1, sy))
            knob_x = sx0 + (sx1 - sx0) * (val / 100.0)
            p.setPen(QPen(QColor(pal.accent), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(sx0, sy), QPointF(knob_x, sy))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(knob_x, sy), 5.5, 5.5)
            slider_positions.append(QPointF(knob_x, sy))

            p.setFont(QFont("Consolas", 9.5, QFont.Weight.Bold))
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(sx1 + 10, sy - 10, 44, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{val}%")

        # Animated synthetic cursor + assistant badge
        if el < 4.2:
            cur = slider_positions[0]
        else:
            cur = slider_positions[1]
        arrow = QPolygonF([cur, QPointF(cur.x() + 14, cur.y() + 8), QPointF(cur.x() + 7, cur.y() + 10), QPointF(cur.x() + 4, cur.y() + 17)])
        p.setPen(QPen(QColor("#FFFFFF"), 1.4))
        p.setBrush(QColor(pal.accent))
        p.drawPolygon(arrow)

        bx = min(cur.x() + 12, qc_rect.right() - 126)
        by = (cur.y() - 26) if el < 4.2 else (cur.y() + 14)
        badge_rect = QRectF(bx, by, 62, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.accent))
        p.drawRoundedRect(badge_rect, 4, 4)
        p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        p.setPen(QColor("#020810"))
        p.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, self.assistant_name[:10])

        # Bottom cinema subtitles
        if el < 4.2:
            sub_txt = "Lights down. System under my control..."
        elif el < 7.2:
            sub_txt = f"One click... and the whole desktop responds for {self.operator_name}."
        else:
            sub_txt = "Restoring your workspace cleanly — press Esc anytime to stop."
        p.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        p.setPen(QColor("#F8FAFC"))
        p.drawText(QRectF(40, h - 66, w - 80, 32), Qt.AlignmentFlag.AlignCenter, sub_txt)
