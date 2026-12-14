"""Crisp, zero-glitch 60 FPS Apple-clean onboarding & setup wizard for HeyNova."""

from __future__ import annotations

import math
import sys
import threading
import time

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QDesktopServices,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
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
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from heynova.audio import list_input_devices
from heynova.config import APP_VERSION, DOCS_DIR, SUPPORTED_LANGUAGES, HeyNovaConfig
from heynova.llm import (
    LocalLLM,
    detect_local_ai_summary,
    install_ollama_and_model,
    parse_api_keys,
    recommend_ai_setup,
)
from heynova.startup import is_startup_enabled, register_start_menu_shortcut, set_startup_enabled
from heynova.theme import apply_app_theme, apply_rounded_window, get_theme_tokens, is_dark_theme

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


class LocalAIBrainHelper(QObject):
    """Background hardware spec inspector and Ollama/model installer shared by Wizard and Settings."""

    specs_ready = Signal(dict)
    install_progress = Signal(int, str)
    install_done = Signal(bool, str, list)
    test_done = Signal(bool, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._checking = False
        self._installing = False
        self._cancelled = False
        self._threads: list[threading.Thread] = []

    def cancel(self, wait_s: float = 0.8) -> None:
        """Stop pending signal delivery and briefly join spec/test workers before dialog teardown."""
        self._cancelled = True
        deadline = time.monotonic() + max(0.0, wait_s)
        for t in list(self._threads):
            rem = max(0.0, deadline - time.monotonic())
            if t.is_alive() and rem > 0:
                t.join(timeout=rem)
        self._threads = [t for t in self._threads if t.is_alive()]

    @property
    def is_installing(self) -> bool:
        return self._installing

    @staticmethod
    def apply_models_to_combo(combo: QComboBox, models: list[str], preferred: str = "") -> None:
        if not models:
            return
        cur = preferred or combo.currentText().strip()
        combo.clear()
        for m in models:
            combo.addItem(m)
        combo.setCurrentText(cur if cur in models else models[0])

    def check_specs_async(self, preferred_url: str = "") -> None:
        if self._checking or self._cancelled:
            return
        self._checking = True

        def _worker() -> None:
            try:
                rec = recommend_ai_setup(preferred_url)
                if not self._cancelled:
                    self.specs_ready.emit(rec)
            except RuntimeError:
                pass
            finally:
                self._checking = False

        t = threading.Thread(target=_worker, daemon=True)
        self._threads.append(t)
        t.start()

    def install_async(self, model: str, cfg: HeyNovaConfig | None = None) -> bool:
        if self._installing:
            return False
        self._installing = True

        def _safe_progress(pct: int, text: str) -> None:
            try:
                self.install_progress.emit(pct, text)
            except RuntimeError:
                pass

        def _worker() -> None:
            try:
                ok, msg, models = install_ollama_and_model(
                    model,
                    on_progress=_safe_progress,
                )
                try:
                    self.install_done.emit(ok, msg, models)
                except RuntimeError:
                    pass
            finally:
                self._installing = False

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def test_connection_async(
        self,
        *,
        base_url: str,
        model: str,
        provider: str,
        gemini_api_key: str,
        gemini_model: str,
        gemini_fallback_keys: list[str],
        local_auto_fallback: bool = True,
    ) -> None:
        """Run LLM connectivity test off the GUI thread and emit test_done(ok, message)."""

        def _worker() -> None:
            t0 = time.perf_counter()
            tester = LocalLLM(
                base_url=base_url or "http://127.0.0.1:11434/v1",
                model=model,
                provider=provider,
                gemini_api_key=gemini_api_key,
                gemini_model=gemini_model,
                gemini_fallback_keys=gemini_fallback_keys,
                local_auto_fallback=local_auto_fallback,
            )
            try:
                reply = tester.chat("Reply with only: OK", "Test", max_tokens=16)
                backend = tester.active_backend or provider
                err = tester.last_error or "AI engine unavailable."
            except Exception as exc:
                reply = None
                backend = provider
                err = str(exc)
            finally:
                tester.shutdown()
            ms = int((time.perf_counter() - t0) * 1000)
            try:
                if reply:
                    self.test_done.emit(True, f"● Connected ({backend}) • {ms} ms")
                else:
                    self.test_done.emit(False, err)
            except RuntimeError:
                pass

        threading.Thread(target=_worker, daemon=True).start()


def _ease_in_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _load_agreement_text() -> str:
    parts = []
    for name in ("EULA.md", "PRIVACY.md"):
        p = DOCS_DIR / name
        if p.exists():
            parts.append(p.read_text(encoding="utf-8"))
    if not parts:
        return (
            f"HeyNova v{APP_VERSION} End-User License Agreement & Privacy Notice\n\n"
            "• Created by Arnav Khari — Free personal & productivity desktop license.\n"
            "• 100% Local-First Architecture: All memories, tasks, notes, Semantic Second-Brain data, "
            "Atomic Undo Vault snapshots, and chat history stay strictly in %LOCALAPPDATA%\\HeyNova.\n"
            "• Zero HeyNova Telemetry: No hosted tracking, analytics, or backend servers.\n"
            "• Bring-Your-Own AI Keys & Local AI: Requests go only to your configured local engine "
            "(Ollama/llama.cpp) or your Google Gemini / OpenAI-compatible key.\n"
            "• Desktop Automation & Computer Use: Always inspect confirmation prompts before "
            "destructive file, shell, browser, or cursor actions."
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
        off_rgb = (51, 65, 85) if is_dark_theme() else (229, 229, 234)
        r = int(off_rgb[0] + (52 - off_rgb[0]) * t)
        g = int(off_rgb[1] + (199 - off_rgb[1]) * t)
        b = int(off_rgb[2] + (89 - off_rgb[2]) * t)
        p.setBrush(QColor(r, g, b))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(0, 1, 48, 26), 13, 13)
        kx = 3.0 + self._pos * 20.0
        p.setBrush(QColor(0, 0, 0, 32))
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
    """Floating obsidian Nova pill mascot with cursor-tracking eyes, expressive mouth & look theming."""

    def __init__(
        self,
        happy: bool = False,
        sleepy: bool = False,
        notch_color: str = "#090A0F",
        eye_color: str = "#FFFFFF",
        shape: str = "island",
    ) -> None:
        super().__init__()
        self.setFixedSize(164, 72)
        self.happy = happy
        self.sleepy = sleepy
        self.speaking_demo = False
        self.notch_color = notch_color
        self.eye_color = eye_color
        self.shape = shape
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_look(self, *, notch_color: str | None = None, eye_color: str | None = None, shape: str | None = None) -> None:
        if notch_color is not None:
            self.notch_color = notch_color
        if eye_color is not None:
            self.eye_color = eye_color
        if shape is not None:
            self.shape = shape
        self.update()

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
        pill_rect = QRectF(cx - 48, cy - 23, 96, 46)
        radius = 16.0 if self.shape == "notch" else 23.0

        p.setPen(Qt.PenStyle.NoPen)
        eye_q = QColor(self.eye_color or "#FFFFFF")
        if self.happy or self.speaking_demo:
            glow_col = QColor(eye_q.red(), eye_q.green(), eye_q.blue(), 46)
        else:
            glow_col = QColor(15, 23, 42, 30)
        p.setBrush(glow_col)
        p.drawRoundedRect(pill_rect.adjusted(-3, 4, 3, 8), radius + 2, radius + 2)

        body_col = QColor(self.notch_color if self.notch_color != "#000000" else "#090A0F")
        p.setBrush(body_col)
        rim_col = (
            QColor(56, 189, 248, 130)
            if self.speaking_demo
            else QColor(255, 255, 255, 42)
        )
        p.setPen(QPen(rim_col, 1.15))
        if self.shape == "notch":
            # Subtle mini top-bezel strip + true MacBook concave-ear notch silhouette
            bezel_h = 8.0
            bezel_top = pill_rect.top() - 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(body_col)
            p.drawRoundedRect(QRectF(cx - 64, bezel_top, 128, bezel_h), 4.0, 4.0)
            p.setPen(QPen(rim_col, 1.15))
            npath = QPainterPath()
            left, right = pill_rect.left(), pill_rect.right()
            top, bot = bezel_top + bezel_h - 1.0, pill_rect.bottom()
            ear = 9.0
            npath.moveTo(left - ear, top)
            npath.quadTo(left, top, left, top + ear)
            npath.lineTo(left, bot - radius)
            npath.quadTo(left, bot, left + radius, bot)
            npath.lineTo(right - radius, bot)
            npath.quadTo(right, bot, right, bot - radius)
            npath.lineTo(right, top + ear)
            npath.quadTo(right, top, right + ear, top)
            p.drawPath(npath)
        else:
            p.drawRoundedRect(pill_rect, radius, radius)
        p.setPen(Qt.PenStyle.NoPen)

        gpos = QCursor.pos()
        wcenter = self.mapToGlobal(QPoint(int(cx), int(cy)))
        cur_lx = max(-3.2, min(3.2, (gpos.x() - wcenter.x()) / 90.0))
        cur_ly = max(-2.2, min(2.2, (gpos.y() - wcenter.y()) / 70.0))
        look_x = cur_lx * 0.7 + math.sin(self._phase * 0.55) * 1.1
        look_y = cur_ly * 0.65

        blink = math.sin(self._phase * 0.85) > 0.96
        p.setBrush(eye_q)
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
            p.setPen(QPen(eye_q, 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(smile)
            p.setPen(Qt.PenStyle.NoPen)
            for idx, (ox, oy, spd, col) in enumerate(
                ((-57, -15, 2.2, "#FACC15"), (58, -16, 1.7, "#38BDF8"), (-61, 13, 2.5, "#34D399"), (60, 12, 2.0, "#A78BFA"))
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
    """Zero-glitch 60 FPS Windows 11 Bloom + Aurora sky with top-docked Dynamic Notch showcase."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(286)
        self.slide_id = "meet"
        self._t = 0.0
        self._slide_alpha = 1.0
        self._nw = 220.0
        self._nh = 64.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def set_slide(self, slide_id: str) -> None:
        if self.slide_id == slide_id:
            return
        self.slide_id = slide_id
        self._t = 0.0
        self._slide_alpha = 0.12
        self.update()

    def stop_anim(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._t += 0.016
        if self._slide_alpha < 1.0:
            self._slide_alpha = min(1.0, self._slide_alpha + 0.09)
        self.update()

    def _draw_bloom_sky(self, p: QPainter, w: float, h: float) -> None:
        lid_h = 22.0
        dark = is_dark_theme()
        sky = QLinearGradient(0, lid_h, 0, h)
        if dark:
            sky.setColorAt(0.0, QColor("#060B17"))
            sky.setColorAt(0.58, QColor("#0A1324"))
            sky.setColorAt(1.0, QColor("#07090F"))
        else:
            sky.setColorAt(0.0, QColor("#9EC0DE"))
            sky.setColorAt(0.55, QColor("#CBE0F3"))
            sky.setColorAt(1.0, QColor("#F2F6FC"))
        p.fillRect(QRectF(0, 0, w, h), sky)

        # Ambient floating Aurora glow behind the notch
        orb_x = w * 0.5 + math.sin(self._t * 0.65) * 42.0
        orb = QRadialGradient(orb_x, lid_h + 74.0, 185.0)
        orb.setColorAt(0.0, QColor(56, 189, 248, 92 if dark else 74))
        orb.setColorAt(0.5, QColor(99, 102, 241, 46 if dark else 30))
        orb.setColorAt(1.0, QColor(7, 9, 15, 0) if dark else QColor(255, 255, 255, 0))
        p.fillRect(QRectF(0, lid_h, w, h - lid_h), orb)

        # Layered translucent Windows 11 Bloom petals
        sh1 = math.sin(self._t * 0.75) * 11.0
        sh2 = math.cos(self._t * 0.60) * 9.0
        layers = (
            (0.47, "#0660C2", "#38BDF8", 160 if dark else 215, sh1),
            (0.56, "#1E40AF", "#6366F1", 145 if dark else 195, sh2),
            (0.66, "#0284C7", "#7DD3FC", 120 if dark else 170, -sh1 * 0.65),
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
            path.moveTo(w * 0.22, h)
            path.cubicTo(w * 0.44, by - 58, w * 0.72, by - 94 + sh, w + 24, by - 16)
            path.lineTo(w + 24, h)
            path.closeSubpath()
            p.fillPath(path, wg)

        fade = QLinearGradient(0, h * 0.56, 0, h * 0.97)
        if dark:
            fade.setColorAt(0.0, QColor(7, 9, 15, 0))
            fade.setColorAt(0.58, QColor(7, 9, 15, 220))
            fade.setColorAt(1.0, QColor(7, 9, 15, 255))
        else:
            fade.setColorAt(0.0, QColor(242, 246, 252, 0))
            fade.setColorAt(0.58, QColor(242, 246, 252, 212))
            fade.setColorAt(1.0, QColor(242, 246, 252, 255))
        p.fillRect(QRectF(0, h * 0.54, w, h * 0.46), fade)

        # Brushed-aluminum / titanium laptop lid rim
        lid = QLinearGradient(0, 0, 0, lid_h)
        if dark:
            lid.setColorAt(0.0, QColor("#1E293B"))
            lid.setColorAt(0.55, QColor("#0F172A"))
            lid.setColorAt(1.0, QColor("#090D16"))
        else:
            lid.setColorAt(0.0, QColor("#F8FAFC"))
            lid.setColorAt(0.55, QColor("#E4E8EE"))
            lid.setColorAt(1.0, QColor("#C1C7D0"))
        p.fillRect(QRectF(0, 0, w, lid_h), lid)

    def _draw_bezel_notch(
        self, p: QPainter, w: float, target_nw: float, target_nh: float, radius: float = 20.0
    ) -> tuple[float, float, float]:
        self._nw += (target_nw - self._nw) * 0.22
        self._nh += (target_nh - self._nh) * 0.22
        nw, nh = self._nw, self._nh
        cx = w / 2.0
        lid_h = 22.0
        bezel_bottom = lid_h + 19.0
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

        for dy, alp in ((7.0, 14), (3.5, 22)):
            p.setBrush(QColor(15, 23, 42, alp))
            p.drawPath(_notch_path(dy=dy, pad=2.0))

        p.setBrush(QColor("#06070B"))
        p.drawPath(_notch_path())

        p.setBrush(QColor("#1A1E26"))
        p.drawEllipse(QRectF(cx - 2.4, lid_h + 7.2, 4.8, 4.8))
        p.setBrush(QColor("#333B4A"))
        p.drawEllipse(QRectF(cx - 0.9, lid_h + 8.6, 1.8, 1.8))
        return cx, bezel_bottom, nh

    def _draw_eyes(
        self, p: QPainter, cx: float, cy: float, blink: bool = False, look_x: float = 0.0, look_y: float = 0.0
    ) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        eh = 2.6 if blink else 14.0
        ew = 10.0 if blink else 9.0
        ey = cy - eh / 2.0 + look_y
        for ex in (cx - 14.0 + look_x, cx + 14.0 + look_x):
            g = QRadialGradient(ex, cy + look_y, 13)
            g.setColorAt(0.0, QColor(255, 255, 255, 40))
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
            cx, bz, nh = self._draw_bezel_notch(p, w, 240, 66, 20)
            if nh > 32:
                self._draw_eyes(p, cx, bz + nh * 0.45, blink=blink, look_x=math.sin(self._t * 1.4) * 2.8)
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
            cx, bz, nh = self._draw_bezel_notch(p, w, 96.0 + eased * 138.0, 5.0 + eased * 62.0, 18)
            cur_x = cx + 65 - eased * 24
            cur_y = 98 - eased * 52
            if nh > 26:
                lx = max(-4.0, min(4.0, (cur_x - cx) * 0.08))
                ly = max(-2.0, min(3.0, (cur_y - (bz + nh * 0.5)) * 0.04))
                self._draw_eyes(p, cx, bz + nh * 0.50, blink=blink, look_x=lx, look_y=ly)
            self._draw_cursor(p, cur_x, cur_y)

        elif self.slide_id == "drag":
            cx = w / 2.0
            self._draw_bezel_notch(p, w, 84, 5, 4)
            bob_x = math.sin(self._t * 1.1) * 44.0
            bob_y = math.cos(self._t * 1.5) * 8.0
            px, py = cx + bob_x, 114.0 + bob_y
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
                cx, bz, nh = self._draw_bezel_notch(p, w, 420, 62, 20)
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
                rect = QRectF(x_pos, 114 + bob, 116, 118)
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
                bf.setPointSizeF(8.5)
                bf.setBold(True)
                p.setFont(bf)
                p.drawText(QRectF(rect.left() + 12, rect.top() + 12, 54, 22), Qt.AlignmentFlag.AlignCenter, tag)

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
                    "Now Playing",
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
                f2.setPointSizeF(10.5)
                f2.setBold(True)
                p.setFont(f2)
                p.drawText(QRectF(cx - 144, bz + 44, 150, 20), Qt.AlignmentFlag.AlignVCenter, "Golden Hour")
                p.setPen(QColor("#CBD5E1"))
                f3 = p.font()
                f3.setPointSizeF(8.5)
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

            note_rect = QRectF(cx - 198, 110, 396, 128)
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
                QRectF(note_rect.left() + 16, note_rect.top() + 38, note_rect.width() - 32, 80),
                Qt.TextFlag.TextWordWrap,
                typed + ("|" if int(self._t * 3) % 2 == 0 else ""),
            )


class _SlideTransitionOverlay(QWidget):
    """Smooth 60 FPS cross-fade + subtle horizontal slide overlay inside QStackedWidget."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._old_pix: QPixmap | None = None
        self._progress = 1.0
        self._direction = 1
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self.hide()

    def start_transition(self, old_pix: QPixmap, direction: int = 1) -> None:
        self._old_pix = old_pix
        self._direction = direction
        self._progress = 0.0
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self._timer.start(16)

    def stop_anim(self) -> None:
        self._timer.stop()
        self._old_pix = None
        self.hide()

    def _step(self) -> None:
        self._progress = min(1.0, self._progress + 0.085)
        if self._progress >= 1.0:
            self.stop_anim()
            return
        self.update()

    def paintEvent(self, event) -> None:
        if self._old_pix is None:
            return
        eased = _ease_out_cubic(self._progress)
        p = QPainter(self)
        p.setOpacity(max(0.0, 1.0 - eased))
        dx = -self._direction * 22.0 * eased
        p.drawPixmap(QPointF(dx, 0.0), self._old_pix)


class _StepPillBar(QWidget):
    """Interactive 5-stage progress stepper with clickable visited steps."""

    step_clicked = Signal(int)

    def __init__(self, labels: tuple[str, ...]) -> None:
        super().__init__()
        self._labels = labels
        self._current = 0
        self._max_reached = 0
        self.setFixedHeight(32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rects: list[QRectF] = []

    def set_state(self, current: int, max_reached: int) -> None:
        self._current = current
        self._max_reached = max(self._max_reached, max_reached)
        self.update()

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        for idx, r in enumerate(self._rects):
            if r.contains(pos) and idx <= self._max_reached:
                self.step_clicked.emit(idx)
                return

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = p.font()
        f.setPointSize(9)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()

        widths = []
        for idx, lbl in enumerate(self._labels):
            prefix = "✓ " if idx < self._current else f"{idx + 1}. "
            widths.append(fm.horizontalAdvance(prefix + lbl) + 22.0)

        gap = 8.0
        total_w = sum(widths) + gap * (len(self._labels) - 1)
        x = (self.width() - total_w) / 2.0
        y = 3.0
        h = 26.0
        self._rects = []

        for idx, (lbl, pw) in enumerate(zip(self._labels, widths)):
            rect = QRectF(x, y, pw, h)
            self._rects.append(rect)
            is_cur = idx == self._current
            is_done = idx < self._current
            is_reachable = idx <= self._max_reached

            tk = get_theme_tokens()
            if is_cur:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(tk["primary_bg"]))
                p.drawRoundedRect(rect, 13, 13)
                p.setPen(QColor(tk["primary_fg"]))
                txt = f"{idx + 1}. {lbl}"
            elif is_done:
                p.setPen(QPen(QColor(tk["success_border"]), 1.0))
                p.setBrush(QColor(tk["success_bg"]))
                p.drawRoundedRect(rect, 13, 13)
                p.setPen(QColor(tk["success_fg"]))
                txt = f"✓ {lbl}"
            else:
                p.setPen(QPen(QColor(tk["border"]), 1.0))
                p.setBrush(QColor(tk["card_soft"]) if is_reachable else QColor(tk["card"]))
                p.drawRoundedRect(rect, 13, 13)
                p.setPen(QColor(tk["text_muted"]) if is_reachable else QColor(tk["text_dim"]))
                txt = f"{idx + 1}. {lbl}"

            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, txt)
            x += pw + gap


class _TourChipButton(QAbstractButton):
    """Interactive showcase capability pill with subtle live auto-advance progress underline."""

    def __init__(self, label: str) -> None:
        super().__init__()
        self.label = label
        self._active = False
        self._progress = 0.0
        self._hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(30)
        self.setMinimumWidth(max(78, len(label) * 7 + 22))

    def set_active(self, active: bool, progress: float = 0.0) -> None:
        self._active = active
        self._progress = max(0.0, min(1.0, progress))
        self.update()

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
        tk = get_theme_tokens()
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(tk["primary_bg"]))
            p.drawRoundedRect(rect, 15, 15)
            if self._progress > 0.0:
                bar_w = max(8.0, (rect.width() - 20.0) * self._progress)
                p.setBrush(QColor("#0284C7" if is_dark_theme() else "#38BDF8"))
                p.drawRoundedRect(QRectF(rect.left() + 10.0, rect.bottom() - 3.2, bar_w, 2.0), 1.0, 1.0)
            p.setPen(QColor(tk["primary_fg"]))
        else:
            p.setPen(QPen(QColor(tk["border_strong"] if self._hovered else tk["border"]), 1.0))
            p.setBrush(QColor(tk["hover"] if self._hovered else tk["card_soft"]))
            p.drawRoundedRect(rect, 15, 15)
            p.setPen(QColor(tk["text"] if self._hovered else tk["text_muted"]))

        f = p.font()
        f.setPointSize(9)
        f.setBold(self._active)
        p.setFont(f)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.label)


class _ColorDotButton(QAbstractButton):
    """Crisp circular color swatch with active blue ring."""

    def __init__(self, hex_color: str) -> None:
        super().__init__()
        self.hex_color = hex_color
        self._selected = False
        self.setFixedSize(24, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_selected(self, sel: bool) -> None:
        self._selected = sel
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._selected:
            p.setPen(QPen(QColor("#0EA5E9"), 2.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(1.5, 1.5, 21.0, 21.0))
        p.setPen(QPen(QColor("#CBD5E1"), 1.0))
        p.setBrush(QColor(self.hex_color))
        p.drawEllipse(QRectF(4.5, 4.5, 15.0, 15.0))


class _SegmentedPill(QWidget):
    """Apple-clean segmented pill selector."""

    changed = Signal(str)

    def __init__(self, options: tuple[tuple[str, str], ...], initial: str = "") -> None:
        super().__init__()
        self._options = options
        self._value = initial
        self.setFixedHeight(34)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        self._buttons: dict[str, QPushButton] = {}
        for label, val in options:
            btn = QPushButton(label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda _=False, v=val: self.set_value(v, emit=True))
            self._buttons[val] = btn
            layout.addWidget(btn, stretch=1)
        self.refresh_theme()

    @property
    def value(self) -> str:
        return self._value

    def refresh_theme(self) -> None:
        tk = get_theme_tokens()
        self.setStyleSheet(
            f"QWidget {{ background-color: {tk['card_soft']}; border: 1px solid {tk['border']}; border-radius: 17px; }}"
        )
        self.set_value(self._value, emit=False)

    def set_value(self, val: str, emit: bool = False) -> None:
        self._value = val
        tk = get_theme_tokens()
        for k, btn in self._buttons.items():
            if k == val:
                btn.setStyleSheet(
                    f"QPushButton {{ background: {tk['primary_grad']}; color: {tk['primary_fg']}; border: none; "
                    "border-radius: 14px; font-size: 12px; font-weight: 700; padding: 0 10px; }"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background: transparent; color: {tk['text_muted']}; border: none; "
                    "border-radius: 14px; font-size: 12px; font-weight: 500; padding: 0 10px; }"
                    f"QPushButton:hover {{ color: {tk['text']}; }}"
                )
        if emit:
            self.changed.emit(val)


class _AIModeCard(QFrame):
    """Clickable visual selection card for choosing HeyNova's AI mode."""

    clicked = Signal(str)

    def __init__(self, mode_id: str, title: str, subtitle: str, badge: str = "") -> None:
        super().__init__()
        self.mode_id = mode_id
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._dot = QLabel("○")
        self._dot.setStyleSheet("font-size: 13px; font-weight: 800; color: #94A3B8;")
        self._title = QLabel(title)
        self._title.setStyleSheet("font-size: 12.5px; font-weight: 700;")
        top.addWidget(self._dot)
        top.addWidget(self._title, stretch=1)
        if badge:
            tk = get_theme_tokens()
            b = QLabel(badge)
            b.setStyleSheet(
                f"background-color: {tk['accent_soft']}; color: {tk['accent']}; border: 1px solid {tk['soft_border']}; "
                "border-radius: 7px; padding: 1px 7px; font-size: 9.5px; font-weight: 700;"
            )
            top.addWidget(b)
        lay.addLayout(top)

        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setObjectName("Sub")
        sub.setStyleSheet("font-size: 11px; padding-left: 19px;")
        lay.addWidget(sub)
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        tk = get_theme_tokens()
        if selected:
            self.setStyleSheet(
                f"_AIModeCard {{ background-color: {tk['card_soft']}; border: 1.8px solid {tk['accent']}; border-radius: 13px; }}"
            )
            self._dot.setText("●")
            self._dot.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {tk['accent']};")
        else:
            self.setStyleSheet(
                f"_AIModeCard {{ background-color: {tk['card']}; border: 1px solid {tk['border']}; border-radius: 13px; }}"
                f"_AIModeCard:hover {{ border-color: {tk['border_strong']}; background-color: {tk['hover']}; }}"
            )
            self._dot.setText("○")
            self._dot.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {tk['text_dim']};")

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.mode_id)
        super().mousePressEvent(event)


class LiveMicMeter(QWidget):
    """Real-time 22-bar microphone visualizer powered by sounddevice while active."""

    level_detected = Signal(bool)

    def __init__(self, dark_hud: bool = False) -> None:
        super().__init__()
        self._dark_hud = bool(dark_hud)
        self.setFixedHeight(42)
        self._bars = [0.06] * 22
        self._target_level = 0.0
        self._peak_seen = False
        self._stream = None
        self._device = None
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def start(self, device: int | None = None) -> tuple[bool, str]:
        self.stop()
        self._device = device
        self._peak_seen = False
        self._target_level = 0.0
        try:
            import numpy as np
            import sounddevice as sd

            def _cb(indata, _frames, _time_info, _status) -> None:
                try:
                    rms = float(np.sqrt(np.mean(np.square(indata[:, 0]))))
                    lvl = min(1.0, rms * 16.0)
                    self._target_level = max(self._target_level * 0.72, lvl)
                except Exception:
                    pass

            self._stream = sd.InputStream(
                samplerate=16000,
                channels=1,
                blocksize=512,
                dtype="float32",
                device=device,
                callback=_cb,
            )
            self._stream.start()
            self._timer.start(25)
            return True, "Listening — speak normally to test your mic"
        except Exception as exc:
            self._stream = None
            self._timer.stop()
            self.update()
            return False, f"Mic preview unavailable ({type(exc).__name__})"

    def stop(self) -> None:
        self._timer.stop()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._target_level = 0.0
        self._bars = [0.06] * len(self._bars)
        self.update()

    def _tick(self) -> None:
        self._phase += 0.28
        lvl = self._target_level
        self._target_level *= 0.84
        if lvl > 0.14 and not self._peak_seen:
            self._peak_seen = True
            self.level_detected.emit(True)
        n = len(self._bars)
        mid = (n - 1) / 2.0
        for i in range(n):
            falloff = 1.0 - (abs(i - mid) / (mid + 1.0)) * 0.55
            jitter = 0.78 + 0.22 * math.sin(self._phase + i * 0.65)
            desired = max(0.08, min(1.0, lvl * falloff * jitter))
            self._bars[i] += (desired - self._bars[i]) * 0.42
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tk = get_theme_tokens()
        w, h = float(self.width()), float(self.height())
        if self._dark_hud:
            p.setPen(QPen(QColor("#18384a"), 1.0))
            p.setBrush(QColor(8, 17, 25, 220))
        else:
            p.setPen(QPen(QColor(tk["border"]), 1.0))
            p.setBrush(QColor(tk["card_soft"]))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 11, 11)

        n = len(self._bars)
        pad_x = 14.0
        usable_w = max(40.0, w - pad_x * 2.0)
        slot = usable_w / n
        bar_w = max(3.0, min(6.0, slot * 0.55))
        cy = h / 2.0
        p.setPen(Qt.PenStyle.NoPen)

        for i, val in enumerate(self._bars):
            bh = max(4.0, (h - 14.0) * val)
            bx = pad_x + i * slot + (slot - bar_w) / 2.0
            if val > 0.55:
                col = QColor("#10B981")
            elif val > 0.22:
                col = QColor("#00E5FF" if self._dark_hud else "#0EA5E9")
            else:
                col = QColor("#1c4054" if self._dark_hud else tk["border_strong"])
            p.setBrush(col)
            p.drawRoundedRect(QRectF(bx, cy - bh / 2.0, bar_w, bh), bar_w / 2.0, bar_w / 2.0)


class SetupWizardDialog(QDialog):
    """God-level 5-stage 60 FPS Apple-clean onboarding & Local AI install wizard."""

    @staticmethod
    def _build_wizard_css(mode: str | None = None) -> str:
        t = get_theme_tokens(mode)
        return f"""
    QDialog {{ background-color: {t['bg']}; font-family: 'Segoe UI Variable', 'Segoe UI'; }}
    QLabel {{ color: {t['text']}; background: transparent; }}
    QLabel#Sub {{ color: {t['text_muted']}; font-size: 13px; }}
    QLabel#StepBadge {{
        background-color: {t['card_soft']};
        color: {t['text_muted']};
        border: 1px solid {t['border']};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 700;
    }}
    QLabel#SpecChip {{
        background-color: {t['card_soft']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 4px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QFrame#WhitePanel {{
        background-color: {t['card']};
        border: 1px solid {t['border']};
        border-radius: 16px;
    }}
    QFrame#PreviewPanel {{
        background: {t['preview_grad']};
        border: 1px solid {t['preview_border']};
        border-radius: 16px;
    }}
    QFrame#AgreeBox {{
        background-color: {t['card_soft']};
        border: 1px solid {t['border']};
        border-radius: 12px;
    }}
    QLineEdit, QComboBox {{
        background-color: {t['card_soft']};
        color: {t['text']};
        border: 1px solid {t['border_strong']};
        border-radius: 10px;
        padding: 7px 12px;
        font-size: 12.5px;
    }}
    QComboBox {{
        padding-right: 28px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        border: none;
        width: 24px;
        background: transparent;
    }}
    QComboBox::down-arrow {{
        width: 0px;
        height: 0px;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {t['text_muted']};
        margin-right: 6px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {t['card']};
        color: {t['text']};
        border: 1px solid {t['border_strong']};
        selection-background-color: {t['sel_bg']};
        selection-color: {t['sel_fg']};
        border-radius: 10px;
        padding: 4px;
        outline: none;
    }}
    QLineEdit:focus, QComboBox:focus {{ border: 1.5px solid {t['accent']}; background-color: {t['card']}; }}
    QTextEdit#AgreementPreview {{
        background-color: {t['card_soft']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 10px;
        padding: 8px 10px;
        font-size: 11.5px;
    }}
    QProgressBar {{
        background-color: {t['border']};
        border: none;
        border-radius: 3px;
    }}
    QProgressBar::chunk {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0EA5E9, stop:1 #6366F1);
        border-radius: 3px;
    }}
    QPushButton#ContinueBtn {{
        background: {t['primary_grad']};
        color: {t['primary_fg']};
        border: none;
        border-radius: 20px;
        min-height: 40px;
        max-height: 40px;
        padding: 0px 34px;
        font-size: 13.5px;
        font-weight: 700;
    }}
    QPushButton#ContinueBtn:hover {{ background: {t['primary_hover_grad']}; }}
    QPushButton#ContinueBtn:disabled {{ background-color: {t['border']}; color: {t['text_dim']}; }}
    QPushButton#GhostBtn {{
        background: transparent;
        color: {t['text_muted']};
        border: none;
        font-size: 12.5px;
        padding: 6px 10px;
        font-weight: 500;
    }}
    QPushButton#GhostBtn:hover {{ color: {t['text']}; }}
    QPushButton#CloseTopBtn {{
        background-color: {t['hover']};
        color: {t['text_muted']};
        border: none;
        border-radius: 13px;
        font-size: 12px;
        font-weight: 700;
    }}
    QPushButton#CloseTopBtn:hover {{ background-color: {t['border_strong']}; color: {t['text']}; }}
    QPushButton#SoftBtn {{
        background-color: {t['soft_bg']};
        color: {t['soft_fg']};
        border: 1px solid {t['soft_border']};
        border-radius: 10px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#SoftBtn:hover {{ background-color: {t['soft_hover']}; }}
    QPushButton#SoftBtn:disabled {{ color: {t['text_dim']}; background-color: {t['card_soft']}; }}
    QPushButton#PromptChip {{
        background-color: {t['card_soft']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 12px;
        padding: 9px 13px;
        font-size: 12px;
        font-weight: 500;
        text-align: left;
    }}
    QPushButton#PromptChip:hover {{
        background-color: {t['hover']};
        border-color: {t['accent']};
    }}
    """

    _TOUR_SLIDES = [
        ("meet", "Meet Nova", "Meet HeyNova", "Your ambient AI desktop companion — lives cleanly at the top of your screen."),
        ("peek", "Smart Peek", "Always close, never in the way", "When idle, it tucks into a razor-thin line — glide your cursor up and it peeks out."),
        ("drag", "Float Pill", "Take HeyNova anywhere", "Detach the notch onto your desktop with Ask, Dictate, and Write one tap away."),
        ("voice", "Voice", 'Just say "Hey Nova"', "Speak naturally — HeyNova hears you with live waves and replies aloud."),
        ("office", "Office & Code", "PowerPoint, Excel, Word & Code", "Generate 16:9 slide decks, live-formula workbooks, reports, and tested code."),
        ("features", "Live Music", "Music, with synced lyrics", "See album art, follow live lyrics, and control playback right inside the notch."),
        ("dictate", "Dictate", "Dictate cleanly anywhere", "Hold Ctrl+Alt+D or click Dictate — HeyNova types polished text in any app."),
    ]

    _STAGE_LABELS = ("Welcome", "Personalize", "Privacy & Mic", "AI Brain", "Ready")

    def __init__(self, cfg: HeyNovaConfig, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._drag_offset = None
        self._mascots: list[NovaMascotPill] = []
        self._detected_local_url: str = cfg.llm_base_url or "http://127.0.0.1:11434/v1"
        self._selected_notch_color: str = cfg.notch_color or "#000000"
        self._selected_eye_color: str = cfg.eye_color or "#FFFFFF"
        self._selected_notch_shape: str = cfg.notch_shape or "notch"
        self._selected_theme: str = cfg.ui_theme or "system"
        self._tour_idx = 0
        self._tour_auto_paused = False
        self._tour_elapsed = 0.0

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        target_w, target_h = 920, 672
        scr = QApplication.primaryScreen()
        if scr is not None:
            avail = scr.availableGeometry()
            target_w = min(920, max(740, avail.width() - 32))
            target_h = min(672, max(560, avail.height() - 32))
        self.setFixedSize(target_w, target_h)
        apply_app_theme(QApplication.instance() if isinstance(QApplication.instance(), QApplication) else None, self._selected_theme)
        self.setStyleSheet(self._build_wizard_css(self._selected_theme))
        self._center_on_screen()

        shell_l = QVBoxLayout(self)
        shell_l.setContentsMargins(0, 0, 0, 16)
        shell_l.setSpacing(0)

        # Clean top header strip with brand badge, clickable 5-step pills & close button
        self.top_bar = QWidget()
        self.top_bar.setFixedHeight(48)
        tb_l = QHBoxLayout(self.top_bar)
        tb_l.setContentsMargins(20, 10, 18, 4)
        tb_l.setSpacing(10)

        brand_pill = QLabel(f"HeyNova  v{APP_VERSION}")
        brand_pill.setObjectName("StepBadge")
        tb_l.addWidget(brand_pill)

        self.stepper_bar = _StepPillBar(self._STAGE_LABELS)
        self.stepper_bar.step_clicked.connect(self._jump_to_stage)
        tb_l.addWidget(self.stepper_bar, stretch=1)

        self.close_top_btn = QPushButton("✕")
        self.close_top_btn.setObjectName("CloseTopBtn")
        self.close_top_btn.setFixedSize(26, 26)
        self.close_top_btn.setToolTip("Close setup")
        self.close_top_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_top_btn.clicked.connect(self.reject)
        tb_l.addWidget(self.close_top_btn)
        shell_l.addWidget(self.top_bar)

        self.stack_host = QWidget()
        sh_l = QVBoxLayout(self.stack_host)
        sh_l.setContentsMargins(0, 0, 0, 0)
        sh_l.setSpacing(0)
        self.stack = QStackedWidget()
        sh_l.addWidget(self.stack)
        self._transition_overlay = _SlideTransitionOverlay(self.stack_host)
        shell_l.addWidget(self.stack_host, stretch=1)

        self._build_stage_welcome()
        self._build_stage_personalize()
        self._build_stage_privacy()
        self._build_stage_ai_brain()
        self._build_stage_ready()

        # Bottom navigation
        nav_col = QVBoxLayout()
        nav_col.setContentsMargins(28, 6, 28, 0)
        nav_col.setSpacing(6)

        btn_row = QHBoxLayout()
        self.back_btn = QPushButton("‹  Back")
        self.back_btn.setObjectName("GhostBtn")
        self.back_btn.setFixedWidth(74)
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.clicked.connect(self._prev)
        sp_b = self.back_btn.sizePolicy()
        sp_b.setRetainSizeWhenHidden(True)
        self.back_btn.setSizePolicy(sp_b)

        self.continue_btn = QPushButton("Get Started  →")
        self.continue_btn.setObjectName("ContinueBtn")
        self.continue_btn.setMinimumWidth(240)
        self.continue_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.continue_btn.clicked.connect(self._next)

        self.skip_btn = QPushButton("Skip")
        self.skip_btn.setObjectName("GhostBtn")
        self.skip_btn.setFixedWidth(74)
        self.skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_btn.clicked.connect(self._skip_stage)
        sp_s = self.skip_btn.sizePolicy()
        sp_s.setRetainSizeWhenHidden(True)
        self.skip_btn.setSizePolicy(sp_s)

        btn_row.addWidget(self.back_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.continue_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.skip_btn)
        nav_col.addLayout(btn_row)

        self.dots_bar = AnimatedDotsBar(count=len(self._STAGE_LABELS))
        nav_col.addWidget(self.dots_bar, alignment=Qt.AlignmentFlag.AlignHCenter)
        shell_l.addLayout(nav_col)

        self._tour_timer = QTimer(self)
        self._tour_timer.timeout.connect(self._tick_tour_auto)
        self._tour_timer.start(40)

        self._step_idx = 0
        self._max_stage = 0
        self._total_steps = len(self._STAGE_LABELS)
        self._select_tour_slide(0, user_initiated=False)
        self._refresh_step(animate=False)

    def _center_on_screen(self) -> None:
        try:
            screen = QApplication.primaryScreen()
            if screen is not None:
                geo = screen.availableGeometry()
                self.move(
                    geo.center().x() - self.width() // 2,
                    geo.center().y() - self.height() // 2,
                )
        except Exception:
            pass

    # ── Stage 0: Welcome & Interactive Showcase ────────────────────────────────

    def _build_stage_welcome(self) -> None:
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(10)

        self.hero = AnimatedHeroCanvas()
        l.addWidget(self.hero)

        chips_row = QHBoxLayout()
        chips_row.setContentsMargins(24, 0, 24, 0)
        chips_row.setSpacing(6)
        chips_row.addStretch()
        self._tour_chips: list[_TourChipButton] = []
        for idx, (_sid, chip_lbl, _title, _sub) in enumerate(self._TOUR_SLIDES):
            chip = _TourChipButton(chip_lbl)
            chip.clicked.connect(lambda _=False, i=idx: self._select_tour_slide(i, user_initiated=True))
            self._tour_chips.append(chip)
            chips_row.addWidget(chip)
        chips_row.addStretch()
        l.addLayout(chips_row)

        self.tour_title = QLabel("")
        self.tour_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tour_title.setStyleSheet("font-size: 26px; font-weight: 800;")
        self.tour_sub = QLabel("")
        self.tour_sub.setObjectName("Sub")
        self.tour_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tour_sub.setWordWrap(True)
        self.tour_sub.setContentsMargins(72, 0, 72, 0)
        l.addWidget(self.tour_title)
        l.addWidget(self.tour_sub)

        v2_row = QHBoxLayout()
        v2_row.setSpacing(6)
        v2_row.addStretch()
        for feat_txt in (
            f"✨ v{APP_VERSION}",
            "🖱️ Computer Use",
            "🌐 Browser CDP",
            "🎙️ Meeting Copilot",
            "🛡️ Atomic Undo Vault",
            "💫 58 OLED Emotions",
        ):
            fc = QLabel(feat_txt)
            fc.setObjectName("SpecChip")
            v2_row.addWidget(fc)
        v2_row.addStretch()
        l.addSpacing(2)
        l.addLayout(v2_row)
        l.addStretch()
        self.stack.addWidget(page)

    def _select_tour_slide(self, idx: int, user_initiated: bool = False) -> None:
        self._tour_idx = max(0, min(len(self._TOUR_SLIDES) - 1, idx))
        self._tour_elapsed = 0.0
        if user_initiated:
            self._tour_auto_paused = True
        slide_id, _chip_lbl, title, sub = self._TOUR_SLIDES[self._tour_idx]
        self.hero.set_slide(slide_id)
        self.tour_title.setText(title)
        self.tour_sub.setText(sub)
        for i, chip in enumerate(self._tour_chips):
            chip.set_active(i == self._tour_idx, 0.0)

    def _tick_tour_auto(self) -> None:
        if self._step_idx != 0 or self._tour_auto_paused:
            return
        self._tour_elapsed += 0.04
        cycle_s = 4.4
        prog = min(1.0, self._tour_elapsed / cycle_s)
        self._tour_chips[self._tour_idx].set_active(True, prog)
        if self._tour_elapsed >= cycle_s:
            nxt = (self._tour_idx + 1) % len(self._TOUR_SLIDES)
            self._select_tour_slide(nxt, user_initiated=False)

    # ── Stage 1: Personalize & Live Notch Look ─────────────────────────────────

    def _build_stage_personalize(self) -> None:
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(42, 8, 42, 4)
        l.setSpacing(10)

        h = QLabel("Personalize your Nova")
        h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.setStyleSheet("font-size: 24px; font-weight: 800;")
        s = QLabel("Customize how HeyNova looks, addresses you, and speaks on your desktop.")
        s.setObjectName("Sub")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(h)
        l.addWidget(s)

        # Live interactive Notch Look preview strip
        preview_card = QFrame()
        preview_card.setObjectName("PreviewPanel")
        pv_l = QHBoxLayout(preview_card)
        pv_l.setContentsMargins(18, 8, 18, 8)
        pv_l.setSpacing(16)

        self._preview_mascot = NovaMascotPill(
            notch_color=self._selected_notch_color,
            eye_color=self._selected_eye_color,
            shape=self._selected_notch_shape,
        )
        self._preview_voice = None
        self._mascots.append(self._preview_mascot)
        pv_l.addWidget(self._preview_mascot)

        pv_right = QVBoxLayout()
        pv_right.setSpacing(6)
        pv_title = QLabel("<b>Live Notch Appearance</b>")
        pv_title.setStyleSheet("font-size: 12.5px;")
        pv_right.addWidget(pv_title)

        shape_row = QHBoxLayout()
        shape_row.setSpacing(8)
        shape_lbl = QLabel("Shape")
        shape_lbl.setObjectName("Sub")
        shape_lbl.setStyleSheet("font-size: 11.5px; font-weight: 600;")
        self.shape_seg = _SegmentedPill((("Notch", "notch"), ("Dynamic Island", "island")), self._selected_notch_shape)
        self.shape_seg.changed.connect(self._on_look_updated)
        shape_row.addWidget(shape_lbl)
        shape_row.addWidget(self.shape_seg)
        shape_row.addStretch()

        hear_btn = QPushButton("🔊  Test Voice")
        hear_btn.setObjectName("SoftBtn")
        hear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        hear_btn.clicked.connect(self._test_voice_preview)
        shape_row.addWidget(hear_btn)
        pv_right.addLayout(shape_row)

        swatches_row = QHBoxLayout()
        swatches_row.setSpacing(4)
        c_lbl = QLabel("Body")
        c_lbl.setObjectName("Sub")
        c_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
        swatches_row.addWidget(c_lbl)
        self._notch_swatches: list[_ColorDotButton] = []
        for hx in _NOTCH_COLORS:
            sw = _ColorDotButton(hx)
            sw.set_selected(hx.lower() == self._selected_notch_color.lower())
            sw.clicked.connect(lambda _=False, c=hx: self._set_notch_color(c))
            self._notch_swatches.append(sw)
            swatches_row.addWidget(sw)

        swatches_row.addSpacing(10)
        e_lbl = QLabel("Eyes")
        e_lbl.setObjectName("Sub")
        e_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")
        swatches_row.addWidget(e_lbl)
        self._eye_swatches: list[_ColorDotButton] = []
        for hx in _EYE_COLORS:
            sw = _ColorDotButton(hx)
            sw.set_selected(hx.lower() == self._selected_eye_color.lower())
            sw.clicked.connect(lambda _=False, c=hx: self._set_eye_color(c))
            self._eye_swatches.append(sw)
            swatches_row.addWidget(sw)
        swatches_row.addStretch()
        pv_right.addLayout(swatches_row)

        pv_l.addLayout(pv_right, stretch=1)
        l.addWidget(preview_card)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        card_t = QFrame()
        card_t.setObjectName("WhitePanel")
        ct_l = QVBoxLayout(card_t)
        ct_l.setContentsMargins(18, 12, 18, 12)
        ct_l.setSpacing(9)
        ct_l.addWidget(QLabel("<b>Identity, Language & Theme</b>"))

        addr_lbl = QLabel("How should Nova address you?")
        addr_lbl.setObjectName("Sub")
        addr_lbl.setStyleSheet("font-size: 12px;")
        ct_l.addWidget(addr_lbl)
        self.title_seg = _SegmentedPill(
            (("No Title", ""), ("Sir", "sir"), ("Ma'am", "maam")),
            self.cfg.user_title or "",
        )
        ct_l.addWidget(self.title_seg)

        theme_row = QHBoxLayout()
        theme_lbl = QLabel("Theme")
        theme_lbl.setStyleSheet("font-size: 12px; font-weight: 500;")
        self.theme_seg = _SegmentedPill(
            (("Auto", "system"), ("Light", "light"), ("Dark", "dark")),
            self._selected_theme,
        )
        self.theme_seg.changed.connect(self._on_theme_changed)
        theme_row.addWidget(theme_lbl)
        theme_row.addSpacing(8)
        theme_row.addWidget(self.theme_seg, stretch=1)
        ct_l.addLayout(theme_row)

        lang_row = QHBoxLayout()
        lang_lbl = QLabel("Language")
        lang_lbl.setStyleSheet("font-size: 12.5px; font-weight: 500;")
        self.lang_combo = QComboBox()
        for code, label in SUPPORTED_LANGUAGES:
            self.lang_combo.addItem(label, code)
        pos_l = self.lang_combo.findData(self.cfg.language)
        if pos_l >= 0:
            self.lang_combo.setCurrentIndex(pos_l)
        lang_row.addWidget(lang_lbl)
        lang_row.addStretch()
        lang_row.addWidget(self.lang_combo)
        ct_l.addLayout(lang_row)

        self.voice_preview_lbl = QLabel("Tap 'Test Voice' above to preview Nova's voice.")
        self.voice_preview_lbl.setWordWrap(True)
        self.voice_preview_lbl.setStyleSheet("color: #64748B; font-size: 11px;")
        ct_l.addWidget(self.voice_preview_lbl)
        ct_l.addStretch()

        card_pref = QFrame()
        card_pref.setObjectName("WhitePanel")
        cp_l = QVBoxLayout(card_pref)
        cp_l.setContentsMargins(18, 12, 18, 12)
        cp_l.setSpacing(11)
        cp_l.addWidget(QLabel("<b>Desktop & Voice Behavior</b>"))

        self.voice_toggle = IOSToggle(self.cfg.voice_enabled)
        self.tuck_toggle = IOSToggle(self.cfg.idle_tuck_line)
        self.fullscreen_toggle = IOSToggle(self.cfg.hide_in_fullscreen)
        for lbl_txt, sub_txt, tog in (
            ("Spoken Voice Replies", "Read answers aloud with expressive tones", self.voice_toggle),
            ("Auto-Tuck When Idle", "Collapse into a subtle top line until needed", self.tuck_toggle),
            ("Hide in Fullscreen Apps", "Stay out of the way during games & videos", self.fullscreen_toggle),
        ):
            row = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(1)
            t = QLabel(f"<b>{lbl_txt}</b>")
            t.setStyleSheet("font-size: 12.5px;")
            sb = QLabel(sub_txt)
            sb.setStyleSheet("color: #64748B; font-size: 11px;")
            col.addWidget(t)
            col.addWidget(sb)
            row.addLayout(col, stretch=1)
            row.addWidget(tog)
            cp_l.addLayout(row)
        cp_l.addStretch()

        cols.addWidget(card_t, stretch=1)
        cols.addWidget(card_pref, stretch=1)
        l.addLayout(cols)
        l.addStretch()
        self.stack.addWidget(page)

    def _on_theme_changed(self, mode: str) -> None:
        self._selected_theme = mode
        app = QApplication.instance()
        apply_app_theme(app if isinstance(app, QApplication) else None, mode)
        self.setStyleSheet(self._build_wizard_css(mode))
        for seg in (self.shape_seg, self.title_seg, self.theme_seg):
            seg.refresh_theme()
        for card in self._mode_cards.values():
            card.set_selected(card.mode_id == self._selected_ai_mode)
        self.stepper_bar.update()
        self.mic_meter.update()
        if hasattr(self, "hero"):
            self.hero.update()
        if hasattr(self, "_stage4_hk_labels"):
            self._refresh_stage4_theme_styles()

    def _on_look_updated(self, shape: str) -> None:
        self._selected_notch_shape = shape
        self._sync_mascot_looks()

    def _set_notch_color(self, hex_col: str) -> None:
        self._selected_notch_color = hex_col
        for sw in self._notch_swatches:
            sw.set_selected(sw.hex_color.lower() == hex_col.lower())
        self._sync_mascot_looks()

    def _set_eye_color(self, hex_col: str) -> None:
        self._selected_eye_color = hex_col
        for sw in self._eye_swatches:
            sw.set_selected(sw.hex_color.lower() == hex_col.lower())
        self._sync_mascot_looks()

    def _sync_mascot_looks(self) -> None:
        for m in self._mascots:
            m.set_look(
                notch_color=self._selected_notch_color,
                eye_color=self._selected_eye_color,
                shape=self._selected_notch_shape,
            )

    # ── Stage 2: Privacy & Live Mic Studio ─────────────────────────────────────

    def _build_stage_privacy(self) -> None:
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(42, 8, 42, 4)
        l.setSpacing(10)

        m2 = NovaMascotPill(
            sleepy=True,
            notch_color=self._selected_notch_color,
            eye_color=self._selected_eye_color,
            shape=self._selected_notch_shape,
        )
        self._mascots.append(m2)
        l.addWidget(m2, alignment=Qt.AlignmentFlag.AlignHCenter)

        h = QLabel("Private by design & mic check")
        h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.setStyleSheet("font-size: 24px; font-weight: 800;")
        s = QLabel("Your memories, chat history, and files stay locally on your PC.")
        s.setObjectName("Sub")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(h)
        l.addWidget(s)

        trust_row = QHBoxLayout()
        trust_row.setSpacing(8)
        trust_row.addStretch()
        for pill_txt in ("🔒 Local Storage Only", "🚫 Zero Telemetry", "🛡️ Risky Action Confirmations"):
            chip = QLabel(pill_txt)
            chip.setObjectName("SpecChip")
            trust_row.addWidget(chip)
        trust_row.addStretch()
        l.addLayout(trust_row)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        # Left: Live Mic Studio + Wake Word + Startup
        mic_card = QFrame()
        mic_card.setObjectName("WhitePanel")
        mc_l = QVBoxLayout(mic_card)
        mc_l.setContentsMargins(18, 12, 18, 12)
        mc_l.setSpacing(10)
        mc_l.addWidget(QLabel("<b>Microphone & Activation</b>"))

        mic_r = QHBoxLayout()
        mic_r.addWidget(QLabel("Input Device"))
        self.mic_combo = QComboBox()
        self.mic_combo.addItem("Default microphone", None)
        for idx, name in list_input_devices():
            self.mic_combo.addItem(name[:34], idx)
        if self.cfg.mic_device is not None:
            m_pos = self.mic_combo.findData(self.cfg.mic_device)
            if m_pos >= 0:
                self.mic_combo.setCurrentIndex(m_pos)
        self.mic_combo.currentIndexChanged.connect(self._restart_mic_preview_if_active)
        mic_r.addWidget(self.mic_combo, stretch=1)
        mc_l.addLayout(mic_r)

        self.mic_meter = LiveMicMeter()
        self.mic_meter.level_detected.connect(self._on_mic_signal_detected)
        mc_l.addWidget(self.mic_meter)

        self.mic_status_lbl = QLabel("Listening — speak normally to test your mic")
        self.mic_status_lbl.setStyleSheet("font-size: 11px; color: #64748B; font-weight: 600;")
        mc_l.addWidget(self.mic_status_lbl)

        self.wake_toggle = IOSToggle(self.cfg.wake_word_enabled)
        self.startup_toggle = IOSToggle(True if not self.cfg.setup_completed else is_startup_enabled())
        for txt, sub_txt, tog in (
            ('Listen for "Hey Nova"', "Hands-free activation even in standby", self.wake_toggle),
            ("Start with Windows", "Keep HeyNova ready silently in tray", self.startup_toggle),
        ):
            r = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(1)
            t_lbl = QLabel(f"<b>{txt}</b>")
            t_lbl.setStyleSheet("font-size: 12px;")
            s_lbl = QLabel(sub_txt)
            s_lbl.setStyleSheet("color: #64748B; font-size: 11px;")
            col.addWidget(t_lbl)
            col.addWidget(s_lbl)
            r.addLayout(col, stretch=1)
            r.addWidget(tog)
            mc_l.addLayout(r)
        mc_l.addStretch()

        # Right: Comprehensive License & Privacy Agreement (embedded live reader + full view modal)
        priv_card = QFrame()
        priv_card.setObjectName("WhitePanel")
        pc_l = QVBoxLayout(priv_card)
        pc_l.setContentsMargins(16, 12, 16, 12)
        pc_l.setSpacing(8)

        ag_hdr = QHBoxLayout()
        ag_hdr.addWidget(QLabel(f"<b>HeyNova v{APP_VERSION} License & Privacy Agreement</b>"))
        ag_hdr.addStretch()
        ag_btn = QPushButton("Expand Full View ↗")
        ag_btn.setObjectName("SoftBtn")
        ag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ag_btn.clicked.connect(self._show_terms_modal)
        ag_hdr.addWidget(ag_btn)
        pc_l.addLayout(ag_hdr)

        self.agree_preview_box = QTextEdit()
        self.agree_preview_box.setObjectName("AgreementPreview")
        self.agree_preview_box.setReadOnly(True)
        self.agree_preview_box.setMinimumHeight(175)
        self.agree_preview_box.setMarkdown(_load_agreement_text())
        pc_l.addWidget(self.agree_preview_box, stretch=1)

        ag_box = QFrame()
        ag_box.setObjectName("AgreeBox")
        ab_l = QHBoxLayout(ag_box)
        ab_l.setContentsMargins(12, 8, 12, 8)
        ab_col = QVBoxLayout()
        ab_col.setSpacing(1)
        ab_t = QLabel("<b>I accept the EULA & Privacy Agreement</b>")
        ab_t.setStyleSheet("font-size: 12px;")
        self.agree_status_lbl = QLabel("Agreed ✓" if self.cfg.accepted_eula else "Required to continue")
        ab_col.addWidget(ab_t)
        ab_col.addWidget(self.agree_status_lbl)
        self.agree_toggle = IOSToggle(self.cfg.accepted_eula)
        self.agree_toggle.toggled.connect(lambda _c: self._refresh_step(animate=False))
        ab_l.addLayout(ab_col, stretch=1)
        ab_l.addWidget(self.agree_toggle)
        pc_l.addWidget(ag_box)

        cols.addWidget(mic_card, stretch=10)
        cols.addWidget(priv_card, stretch=12)
        l.addLayout(cols, stretch=1)
        self.stack.addWidget(page)

    def _on_mic_signal_detected(self, _ok: bool) -> None:
        self.mic_status_lbl.setStyleSheet("font-size: 11px; color: #16A34A; font-weight: 700;")
        self.mic_status_lbl.setText("● Microphone signal detected — loud & clear ✓")

    def _restart_mic_preview_if_active(self) -> None:
        if self._step_idx == 2:
            ok, msg = self.mic_meter.start(self.mic_combo.currentData())
            self.mic_status_lbl.setStyleSheet(
                "font-size: 11px; color: #0284C7; font-weight: 600;"
                if ok
                else "font-size: 11px; color: #D97706; font-weight: 600;"
            )
            self.mic_status_lbl.setText(msg)

    # ── Stage 3: Smart AI Brain Setup ──────────────────────────────────────────

    def _build_stage_ai_brain(self) -> None:
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(38, 6, 38, 4)
        l.setSpacing(8)

        h = QLabel("Choose your AI Brain")
        h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h.setStyleSheet("font-size: 24px; font-weight: 800;")
        s = QLabel("HeyNova inspects your PC specs automatically for Local AI or pairs seamlessly with Gemini.")
        s.setObjectName("Sub")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(h)
        l.addWidget(s)

        spec_row = QHBoxLayout()
        spec_row.setSpacing(6)
        spec_row.addStretch()
        self.spec_ram_chip = QLabel("RAM: Checking...")
        self.spec_disk_chip = QLabel("Disk: ...")
        self.spec_gpu_chip = QLabel("GPU: ...")
        for chip_w in (self.spec_ram_chip, self.spec_disk_chip, self.spec_gpu_chip):
            chip_w.setObjectName("SpecChip")
            spec_row.addWidget(chip_w)
        self.hw_banner_lbl = QLabel("Scanning hardware...")
        self.hw_banner_lbl.setObjectName("SpecChip")
        spec_row.addWidget(self.hw_banner_lbl)
        spec_row.addStretch()
        l.addLayout(spec_row)

        # 3 visual selectable mode cards
        modes_row = QHBoxLayout()
        modes_row.setSpacing(10)
        self._mode_cards: dict[str, _AIModeCard] = {}
        mode_defs = (
            ("auto", "Hybrid Zero-Limit", "Fast Gemini Cloud + automatic Local AI fallback.", "Recommended"),
            ("local", "100% Local Offline", "Private Ollama on your PC — no API key needed.", ""),
            ("gemini", "Gemini Cloud Only", "Ultra-lightweight — ideal for thin laptops.", ""),
        )
        for mid, mtitle, msub, mbadge in mode_defs:
            card = _AIModeCard(mid, mtitle, msub, mbadge)
            card.clicked.connect(self._select_ai_mode)
            self._mode_cards[mid] = card
            modes_row.addWidget(card, stretch=1)
        l.addLayout(modes_row)

        self._selected_ai_mode: str = self.cfg.ai_provider if self.cfg.ai_provider in self._mode_cards else "auto"
        self._select_ai_mode(self._selected_ai_mode)

        # Configuration Panel
        cfg_card = QFrame()
        cfg_card.setObjectName("WhitePanel")
        cc_l = QVBoxLayout(cfg_card)
        cc_l.setContentsMargins(18, 12, 18, 12)
        cc_l.setSpacing(9)

        # Row 1: Gemini API Key + Get Free Key + Model
        gem_hdr = QHBoxLayout()
        gem_hdr.addWidget(QLabel("<b>Google Gemini API Key(s) & Model</b>"))
        self.key_count_lbl = QLabel("")
        self.key_count_lbl.setStyleSheet("font-size: 11px; color: #0284C7; font-weight: 700;")
        gem_hdr.addWidget(self.key_count_lbl)
        gem_hdr.addStretch()
        get_key_btn = QPushButton("Get Free Key ↗")
        get_key_btn.setObjectName("SoftBtn")
        get_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        get_key_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://aistudio.google.com/apikey")))
        gem_hdr.addWidget(get_key_btn)
        cc_l.addLayout(gem_hdr)

        gem_r = QHBoxLayout()
        gem_r.setSpacing(6)
        existing_keys = ", ".join(parse_api_keys([self.cfg.gemini_api_key, *self.cfg.gemini_fallback_keys]))
        self.key_edit = QLineEdit(existing_keys)
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Paste Gemini key(s), comma-separated (optional if Local)")
        self.key_edit.textChanged.connect(self._update_key_counter)
        self.key_vis_btn = QPushButton("Show")
        self.key_vis_btn.setObjectName("SoftBtn")
        self.key_vis_btn.setCheckable(True)
        self.key_vis_btn.toggled.connect(
            lambda on: (
                self.key_edit.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password),
                self.key_vis_btn.setText("Hide" if on else "Show"),
            )
        )
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setMinimumWidth(195)
        for m in ("gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash"):
            self.model_combo.addItem(m)
        self.model_combo.setCurrentText(self.cfg.gemini_model or "gemini-3.5-flash-lite")
        gem_r.addWidget(self.key_edit, stretch=1)
        gem_r.addWidget(self.key_vis_btn)
        gem_r.addWidget(self.model_combo)
        cc_l.addLayout(gem_r)
        self._update_key_counter()

        # Row 2: Local AI (Ollama)
        cc_l.addWidget(QLabel("<b>Local AI Engine (Ollama)</b>"))
        loc_r = QHBoxLayout()
        loc_r.setSpacing(6)
        self.wiz_local_model = QComboBox()
        self.wiz_local_model.setEditable(True)
        self.wiz_local_model.setMinimumWidth(175)
        for lm in ("qwen2.5:7b", "llama3.2:3b", "qwen2.5:1.5b", "llama3.1:8b", "mistral"):
            self.wiz_local_model.addItem(lm)
        if self.cfg.llm_model:
            self.wiz_local_model.setCurrentText(self.cfg.llm_model)

        self.wiz_install_btn = QPushButton("Install Local AI")
        self.wiz_install_btn.setObjectName("SoftBtn")
        self.wiz_install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.wiz_install_btn.clicked.connect(self._install_local_ai)
        detect_local_btn = QPushButton("Detect")
        detect_local_btn.setObjectName("SoftBtn")
        detect_local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        detect_local_btn.clicked.connect(self._detect_local_ai)
        self.test_ai_btn = QPushButton("Test Connection")
        self.test_ai_btn.setObjectName("SoftBtn")
        self.test_ai_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_ai_btn.clicked.connect(self._test_key)

        loc_r.addWidget(self.wiz_local_model, stretch=1)
        loc_r.addWidget(self.wiz_install_btn)
        loc_r.addWidget(detect_local_btn)
        loc_r.addWidget(self.test_ai_btn)
        cc_l.addLayout(loc_r)

        self.wiz_progress = QProgressBar()
        self.wiz_progress.setFixedHeight(7)
        self.wiz_progress.setTextVisible(False)
        self.wiz_progress.setRange(0, 100)
        self.wiz_progress.setVisible(False)
        cc_l.addWidget(self.wiz_progress)

        self.test_lbl = QLabel("")
        self.test_lbl.setWordWrap(True)
        self.test_lbl.setStyleSheet("font-size: 11.5px; color: #475569;")
        cc_l.addWidget(self.test_lbl)

        l.addWidget(cfg_card)
        l.addStretch()
        self.stack.addWidget(page)

        self._ai_helper = LocalAIBrainHelper(self)
        self._ai_helper.specs_ready.connect(self._on_specs_ready)
        self._ai_helper.install_progress.connect(self._on_install_progress)
        self._ai_helper.install_done.connect(self._on_install_done)
        self._ai_helper.test_done.connect(self._on_test_done)
        self._ai_helper.check_specs_async(self.cfg.llm_base_url)

    def _select_ai_mode(self, mode_id: str) -> None:
        self._selected_ai_mode = mode_id
        for mid, card in self._mode_cards.items():
            card.set_selected(mid == mode_id)

    def _update_key_counter(self) -> None:
        keys = parse_api_keys(self.key_edit.text())
        if not keys:
            self.key_count_lbl.setText("")
        elif len(keys) == 1:
            self.key_count_lbl.setText("• 1 key added")
        else:
            self.key_count_lbl.setText(f"• {len(keys)} keys (auto-rotates)")

    # ── Stage 4: Grand Finale — Ready to Fly ───────────────────────────────────

    def _build_stage_ready(self) -> None:
        page = QWidget()
        l = QVBoxLayout(page)
        l.setContentsMargins(42, 8, 42, 4)
        l.setSpacing(8)

        m4 = NovaMascotPill(
            happy=True,
            notch_color=self._selected_notch_color,
            eye_color=self._selected_eye_color,
            shape=self._selected_notch_shape,
        )
        self._mascots.append(m4)
        l.addWidget(m4, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.done_title_lbl = QLabel("You're all set")
        self.done_title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.done_title_lbl.setStyleSheet("font-size: 26px; font-weight: 800;")
        self.done_sub_lbl = QLabel("HeyNova docks cleanly at the top of your screen. Click any prompt below to try it:")
        self.done_sub_lbl.setObjectName("Sub")
        self.done_sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.addWidget(self.done_title_lbl)
        l.addWidget(self.done_sub_lbl)

        # Personalized setup summary strip
        summary_row = QHBoxLayout()
        summary_row.setSpacing(8)
        summary_row.addStretch()
        self.sum_lang_chip = QLabel("")
        self.sum_ai_chip = QLabel("")
        self.sum_wake_chip = QLabel("")
        self.sum_start_chip = QLabel("")
        for sc in (self.sum_lang_chip, self.sum_ai_chip, self.sum_wake_chip, self.sum_start_chip):
            sc.setObjectName("SpecChip")
            summary_row.addWidget(sc)
        summary_row.addStretch()
        l.addLayout(summary_row)

        chips = QGridLayout()
        chips.setSpacing(8)
        for text, r, c in (
            ('☀️  "Daily briefing"', 0, 0),
            ('🖱️  "Move cursor to top-right and click"', 0, 1),
            ('📊  "Make a PowerPoint on AI trends"', 1, 0),
            ('🌐  "Summarize my active Chrome tab"', 1, 1),
            ('📈  "Create an Excel monthly budget"', 2, 0),
            ('🎵  "Play rain sounds"', 2, 1),
        ):
            btn_chip = QPushButton(text)
            btn_chip.setObjectName("PromptChip")
            btn_chip.setCursor(Qt.CursorShape.PointingHandCursor)
            prompt_only = text.split('"', 1)[1].split('"', 1)[0]
            btn_chip.clicked.connect(lambda _=False, p_txt=prompt_only: self._copy_starter_prompt(p_txt))
            chips.addWidget(btn_chip, r, c)
        l.addSpacing(2)
        l.addLayout(chips)

        self.copied_toast_lbl = QLabel("")
        self.copied_toast_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.copied_toast_lbl.setVisible(False)
        l.addWidget(self.copied_toast_lbl, alignment=Qt.AlignmentFlag.AlignHCenter)

        hk_row = QHBoxLayout()
        hk_row.setSpacing(10)
        hk_row.addStretch()
        self._stage4_hk_labels: list[tuple[QLabel, str, str]] = []
        for keys_txt, action_txt in (
            ("Ctrl+Alt+Space", "Ask"),
            ("Ctrl+Alt+D", "Dictate"),
            ("Ctrl+Alt+W", "Write"),
            ("Ctrl+Alt+K", "Type"),
        ):
            kb = QLabel("")
            kb.setStyleSheet("font-size: 11px;")
            self._stage4_hk_labels.append((kb, keys_txt, action_txt))
            hk_row.addWidget(kb)
        hk_row.addStretch()
        l.addLayout(hk_row)
        l.addStretch()
        self.stack.addWidget(page)
        self._refresh_stage4_theme_styles()

    def _refresh_stage4_theme_styles(self) -> None:
        tk = get_theme_tokens(self._selected_theme)
        self.copied_toast_lbl.setStyleSheet(
            f"color: {tk['success_fg']}; background-color: {tk['success_bg']}; "
            f"border: 1px solid {tk['success_border']}; "
            "border-radius: 9px; padding: 4px 12px; font-size: 11.5px; font-weight: 600;"
        )
        for kb, keys_txt, action_txt in self._stage4_hk_labels:
            kb.setText(
                f"<span style='background:{tk['keycap_bg']};border:1px solid {tk['keycap_border']};border-radius:5px;"
                f"padding:2px 6px;font-weight:700;color:{tk['text']};'>{keys_txt}</span>"
                f" <span style='color:{tk['text_muted']};'>{action_txt}</span>"
            )

    def _refresh_summary_strip(self) -> None:
        title = self.title_seg.value
        if title == "sir":
            self.done_title_lbl.setText("You're all set, Sir")
        elif title == "maam":
            self.done_title_lbl.setText("You're all set, Ma'am")
        else:
            self.done_title_lbl.setText("You're all set")

        lang_txt = self.lang_combo.currentText().split(" (", 1)[0]
        mode_map = {"auto": "Hybrid AI", "local": "Local Offline AI", "gemini": "Gemini Cloud"}
        self.sum_lang_chip.setText(f"🗣️ {lang_txt}")
        self.sum_ai_chip.setText(f"🧠 {mode_map.get(self._selected_ai_mode, 'Hybrid AI')}")
        self.sum_wake_chip.setText("🎙️ 'Hey Nova' On" if self.wake_toggle.isChecked() else "🎙️ Hotkey Mode")
        self.sum_start_chip.setText("🚀 Auto-Start On" if self.startup_toggle.isChecked() else "🚀 Manual Launch")

    # ── Actions & Backend Hooks ────────────────────────────────────────────────

    def _test_voice_preview(self) -> None:
        from heynova.voice import VoicePlayer

        self._preview_mascot.speaking_demo = True
        lang_code = str(self.lang_combo.currentData() or "auto")
        if self._preview_voice is None:
            self._preview_voice = VoicePlayer(enabled=True, language=lang_code)
        else:
            self._preview_voice.language = lang_code
        title_val = self.title_seg.value
        title_txt = "Sir" if title_val == "sir" else ("Ma'am" if title_val == "maam" else "")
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
        self.voice_preview_lbl.setText("Playing voice sample...")
        self._preview_voice.speak_text(greeting)
        if not hasattr(self, "_preview_reset_timer"):
            self._preview_reset_timer = QTimer(self)
            self._preview_reset_timer.setSingleShot(True)
            self._preview_reset_timer.timeout.connect(
                lambda: (
                    setattr(self._preview_mascot, "speaking_demo", False),
                    self.voice_preview_lbl.setText("Tap 'Test Voice' above to preview Nova's voice."),
                )
            )
        self._preview_reset_timer.start(3400)

    def _copy_starter_prompt(self, prompt_text: str) -> None:
        QApplication.clipboard().setText(prompt_text)
        self.copied_toast_lbl.setText(f'✓ Copied "{prompt_text}" — press Ctrl+Alt+K anytime to try it!')
        self.copied_toast_lbl.setVisible(True)
        QTimer.singleShot(3000, self.copied_toast_lbl, lambda: self.copied_toast_lbl.setVisible(False))

    def _show_terms_modal(self) -> None:
        tk = get_theme_tokens(self._selected_theme)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"HeyNova v{APP_VERSION} — End-User License Agreement & Privacy Notice")
        dlg.resize(760, 580)
        dlg.setStyleSheet(
            f"QDialog {{ background: {tk['bg']}; }} "
            f"QTextEdit {{ color: {tk['text']}; background: {tk['card']}; border: 1px solid {tk['border']}; border-radius: 12px; padding: 14px; font-size: 12.5px; }}"
        )
        l = QVBoxLayout(dlg)
        l.setContentsMargins(18, 16, 18, 16)
        l.setSpacing(10)
        te = QTextEdit()
        te.setReadOnly(True)
        te.setMarkdown(_load_agreement_text())
        l.addWidget(te)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        if not self.agree_toggle.isChecked():
            acc = QPushButton("Accept Agreement ✓")
            acc.setObjectName("ContinueBtn")
            acc.clicked.connect(lambda: (self.agree_toggle.setChecked(True), dlg.accept()))
            btn_row.addWidget(acc)
        ok = QPushButton("Close")
        ok.setObjectName("SoftBtn")
        ok.clicked.connect(dlg.accept)
        btn_row.addWidget(ok)
        l.addLayout(btn_row)
        dlg.exec()

    def _on_specs_ready(self, rec: dict) -> None:
        specs = rec.get("specs") if isinstance(rec.get("specs"), dict) else {}
        ram_gb = specs.get("ram_gb")
        disk_gb = specs.get("free_disk_gb")
        gpu_name = str(specs.get("gpu_name") or "Integrated GPU")
        self.spec_ram_chip.setText(f"RAM: {ram_gb} GB" if ram_gb is not None else "RAM: N/A")
        self.spec_disk_chip.setText(f"Disk: {disk_gb} GB free" if disk_gb is not None else "Disk: N/A")
        self.spec_gpu_chip.setText(f"GPU: {gpu_name[:22]}")

        if not rec.get("can_run_local"):
            self.hw_banner_lbl.setText("Gemini Recommended")
            self.hw_banner_lbl.setStyleSheet(
                "font-size: 11px; font-weight: 700; color: #92400E; "
                "background-color: #FEF3C7; border: 1px solid #FDE68A; "
                "border-radius: 8px; padding: 4px 10px;"
            )
            self.wiz_install_btn.setEnabled(False)
            self.wiz_install_btn.setText("Needs 6GB+ RAM")
            if not self.cfg.setup_completed:
                self._select_ai_mode("gemini")
            if not self.test_lbl.text():
                self.test_lbl.setStyleSheet("color: #B45309; font-size: 11.5px;")
                self.test_lbl.setText(str(rec.get("detail") or ""))
            return

        self.hw_banner_lbl.setText("Local AI Ready ✓" if rec.get("installed_models") else "Local AI Capable ✓")
        self.hw_banner_lbl.setStyleSheet(
            "font-size: 11px; font-weight: 700; color: #065F46; "
            "background-color: #ECFDF5; border: 1px solid #A7F3D0; "
            "border-radius: 8px; padding: 4px 10px;"
        )
        self._detected_local_url = self.cfg.llm_base_url or "http://127.0.0.1:11434/v1"
        srv_url = str(rec.get("server_url") or "")
        if srv_url:
            self._detected_local_url = srv_url
        models = list(rec.get("installed_models") or [])
        rec_model = str(rec.get("recommended_model") or "qwen2.5:7b")
        if models:
            LocalAIBrainHelper.apply_models_to_combo(self.wiz_local_model, models, rec_model)
            self.wiz_install_btn.setEnabled(True)
            self.wiz_install_btn.setText("Ready ✓")
            if not self.cfg.setup_completed and not self.key_edit.text().strip():
                self._select_ai_mode("local")
            self.test_lbl.setStyleSheet("color: #16A34A; font-size: 11.5px; font-weight: 600;")
            self.test_lbl.setText(str(rec.get("detail") or ""))
        else:
            self.wiz_local_model.setCurrentText(rec_model)
            self.wiz_install_btn.setEnabled(True)
            size_gb = float(rec.get("approx_size_gb") or 2.0)
            self.wiz_install_btn.setText(f"Install {rec_model} (~{size_gb:.1f} GB)")
            if not self.test_lbl.text():
                self.test_lbl.setStyleSheet("color: #475569; font-size: 11.5px;")
                self.test_lbl.setText(str(rec.get("detail") or ""))

    def _detect_local_ai(self) -> None:
        desired = self.wiz_local_model.currentText().strip() or "qwen2.5:7b"
        base_url = getattr(self, "_detected_local_url", self.cfg.llm_base_url)
        ok, msg, url, models = detect_local_ai_summary(base_url, desired)
        if url:
            self._detected_local_url = url
        if models:
            LocalAIBrainHelper.apply_models_to_combo(self.wiz_local_model, models)
            self._select_ai_mode("local" if not self.key_edit.text().strip() else "auto")
        self.test_lbl.setStyleSheet(
            "color: #16A34A; font-size: 11.5px; font-weight: 600;"
            if ok
            else "color: #D97706; font-size: 11.5px;"
        )
        self.test_lbl.setText(msg)

    def _install_local_ai(self) -> None:
        model = self.wiz_local_model.currentText().strip() or "qwen2.5:7b"
        if not self._ai_helper.install_async(model):
            return
        self.wiz_install_btn.setEnabled(False)
        self.wiz_install_btn.setText("Installing...")
        self.wiz_progress.setRange(0, 100)
        self.wiz_progress.setValue(2)
        self.wiz_progress.setVisible(True)
        self.test_lbl.setStyleSheet("color: #2563EB; font-size: 11.5px; font-weight: 600;")
        self.test_lbl.setText(f"Starting setup for {model}...")

    def _on_install_progress(self, pct: int, msg: str) -> None:
        self.wiz_progress.setVisible(True)
        if pct < 0:
            self.wiz_progress.setRange(0, 0)
        else:
            self.wiz_progress.setRange(0, 100)
            self.wiz_progress.setValue(pct)
        self.test_lbl.setStyleSheet("color: #2563EB; font-size: 11.5px; font-weight: 600;")
        self.test_lbl.setText(msg)

    def _on_install_done(self, ok: bool, msg: str, models: list) -> None:
        self.wiz_progress.setRange(0, 100)
        self.wiz_progress.setValue(100 if ok else 0)
        self.wiz_progress.setVisible(ok)
        self.wiz_install_btn.setEnabled(True)
        self.wiz_install_btn.setText("Ready ✓" if ok else "Retry Install")
        if ok and models:
            self._detected_local_url = "http://127.0.0.1:11434/v1"
            LocalAIBrainHelper.apply_models_to_combo(self.wiz_local_model, models)
            if not self.key_edit.text().strip():
                self._select_ai_mode("local")
        self.test_lbl.setStyleSheet(
            "color: #16A34A; font-size: 11.5px; font-weight: 600;"
            if ok
            else "color: #DC2626; font-size: 11.5px; font-weight: 600;"
        )
        self.test_lbl.setText(msg)

    def _test_key(self) -> None:
        provider = self._selected_ai_mode
        keys = parse_api_keys(self.key_edit.text())
        primary = keys[0] if keys else ""
        backups = keys[1:] if len(keys) > 1 else []
        model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        local_model = self.wiz_local_model.currentText().strip() or "qwen2.5:7b"
        base_url = getattr(self, "_detected_local_url", self.cfg.llm_base_url) or "http://127.0.0.1:11434/v1"
        self.test_ai_btn.setEnabled(False)
        self.test_ai_btn.setText("Testing...")
        self.test_lbl.setStyleSheet("color: #2563EB; font-size: 11.5px; font-weight: 600;")
        self.test_lbl.setText(f"Testing connection ({provider})...")
        self._ai_helper.test_connection_async(
            base_url=base_url,
            model=local_model,
            provider=provider,
            gemini_api_key=primary,
            gemini_model=model,
            gemini_fallback_keys=backups,
        )

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self.test_ai_btn.setEnabled(True)
        self.test_ai_btn.setText("Test Connection")
        self.test_lbl.setStyleSheet(
            "color: #16A34A; font-size: 11.5px; font-weight: 600;"
            if ok
            else "color: #DC2626; font-size: 11.5px; font-weight: 600;"
        )
        self.test_lbl.setText(msg)

    # ── Navigation & Transitions ───────────────────────────────────────────────

    def _switch_stack_with_fade(self, target_idx: int, direction: int) -> None:
        cur_w = self.stack.currentWidget()
        if cur_w is not None and self.isVisible() and cur_w != self.stack.widget(target_idx):
            snap = cur_w.grab()
            self.stack.setCurrentIndex(target_idx)
            self._transition_overlay.start_transition(snap, direction=direction)
        else:
            self.stack.setCurrentIndex(target_idx)

    def _refresh_step(self, animate: bool = True, direction: int = 1) -> None:
        self._max_stage = max(self._max_stage, self._step_idx)
        self.stepper_bar.set_state(self._step_idx, self._max_stage)

        if animate:
            self._switch_stack_with_fade(self._step_idx, direction)
        else:
            self.stack.setCurrentIndex(self._step_idx)

        # Manage live mic stream only when on Privacy & Mic stage
        if self._step_idx == 2:
            self._restart_mic_preview_if_active()
        else:
            self.mic_meter.stop()

        if self._step_idx == 4:
            self._refresh_summary_strip()

        self.skip_btn.setVisible(self._step_idx in (1, 3))
        self.back_btn.setVisible(self._step_idx > 0)

        if self._step_idx == 0:
            self.continue_btn.setEnabled(True)
            self.continue_btn.setText("Get Started  →")
        elif self._step_idx == 2:
            agreed = self.agree_toggle.isChecked()
            self.agree_status_lbl.setText("Agreed ✓" if agreed else "Required to continue")
            self.agree_status_lbl.setStyleSheet(
                "color: #16A34A; font-size: 11px; font-weight: 700;"
                if agreed
                else "color: #D97706; font-size: 11px; font-weight: 700;"
            )
            self.continue_btn.setEnabled(agreed)
            self.continue_btn.setText("Agree && Continue")
        elif self._step_idx == 4:
            self.continue_btn.setEnabled(True)
            self.continue_btn.setText("Launch HeyNova  →")
        else:
            self.continue_btn.setEnabled(True)
            self.continue_btn.setText("Continue")

        self.dots_bar.set_active(self._step_idx)

    def _jump_to_stage(self, idx: int) -> None:
        if idx == self._step_idx or idx < 0 or idx >= self._total_steps:
            return
        # Don't allow jumping past Privacy stage unless EULA is accepted
        if idx > 2 and not self.agree_toggle.isChecked():
            idx = 2
        direction = 1 if idx > self._step_idx else -1
        self._step_idx = idx
        self._refresh_step(animate=True, direction=direction)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if not isinstance(self.focusWidget(), (QLineEdit, QComboBox)):
            if key == Qt.Key.Key_Right:
                if self._step_idx == 0 and self._tour_idx < len(self._TOUR_SLIDES) - 1:
                    self._select_tour_slide(self._tour_idx + 1, user_initiated=True)
                    return
                if self.continue_btn.isEnabled():
                    self._next()
                    return
            if key == Qt.Key.Key_Left:
                if self._step_idx == 0 and self._tour_idx > 0:
                    self._select_tour_slide(self._tour_idx - 1, user_initiated=True)
                    return
                if self._step_idx > 0:
                    self._prev()
                    return
        super().keyPressEvent(event)

    def _prev(self) -> None:
        if self._step_idx > 0:
            self._step_idx -= 1
            self._refresh_step(animate=True, direction=-1)

    def _skip_stage(self) -> None:
        if self._step_idx in (1, 3):
            self._step_idx += 1
            self._refresh_step(animate=True, direction=1)

    def _next(self) -> None:
        if self._step_idx < self._total_steps - 1:
            self._step_idx += 1
            self._refresh_step(animate=True, direction=1)
            return
        self._finish()

    def _stop_all_anims(self) -> None:
        self._tour_timer.stop()
        self.hero.stop_anim()
        self.mic_meter.stop()
        self._transition_overlay.stop_anim()
        for m in self._mascots:
            m.stop_anim()
        if hasattr(self, "_preview_reset_timer"):
            self._preview_reset_timer.stop()
        if self._preview_voice is not None:
            self._preview_voice.stop_speaking()
        if hasattr(self, "_ai_helper"):
            self._ai_helper.cancel(0.8)

    def _finish(self) -> None:
        self._stop_all_anims()
        self.cfg.ui_theme = self._selected_theme
        self.cfg.user_title = self.title_seg.value
        self.cfg.notch_shape = self._selected_notch_shape
        self.cfg.notch_color = self._selected_notch_color
        self.cfg.eye_color = self._selected_eye_color

        self.cfg.voice_enabled = self.voice_toggle.isChecked()
        self.cfg.language = str(self.lang_combo.currentData() or "auto")
        self.cfg.idle_tuck_line = self.tuck_toggle.isChecked()
        self.cfg.hide_in_fullscreen = self.fullscreen_toggle.isChecked()
        self.cfg.accepted_eula = self.agree_toggle.isChecked()
        was_completed = self.cfg.setup_completed
        self.cfg.setup_completed = True
        provider = self._selected_ai_mode
        self.cfg.ai_provider = provider
        if not was_completed:
            self.cfg.stt_mode = "local" if provider == "local" else "gemini"
            self.cfg.local_auto_fallback = True
            self.cfg.stt_auto_fallback = True
        det_url = getattr(self, "_detected_local_url", "").strip()
        if det_url:
            self.cfg.llm_base_url = det_url
        keys = parse_api_keys(self.key_edit.text())
        self.cfg.gemini_api_key = keys[0] if keys else ""
        self.cfg.gemini_fallback_keys = keys[1:]
        self.cfg.gemini_model = self.model_combo.currentText().strip() or "gemini-3.5-flash-lite"
        self.cfg.llm_model = self.wiz_local_model.currentText().strip() or "qwen2.5:7b"
        self.cfg.mic_device = self.mic_combo.currentData()
        self.cfg.wake_word_enabled = self.wake_toggle.isChecked()
        self.cfg.save()
        set_startup_enabled(self.startup_toggle.isChecked())
        register_start_menu_shortcut()
        self.accept()

    def reject(self) -> None:
        self._stop_all_anims()
        super().reject()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_rounded_window(self, 22)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        apply_rounded_window(self, 22)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 56:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None


class SetupWizardDialog:  # type: ignore[no-redef]
    """Entry-point proxy returning the Stonic-matched FirstContactDialog."""

    DialogCode = QDialog.DialogCode

    def __new__(cls, cfg: HeyNovaConfig, parent=None):
        from heynova.first_contact_ui import FirstContactDialog

        return FirstContactDialog(cfg, parent=parent)
