"""Tests for HeyNova Run 4: DesktopShell native Win32 overlay and startup bug fixes."""

from __future__ import annotations

import ast
import ctypes
import platform
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageGrab
import pytest

from heynova.floor import Floor, FloorHooks, FloorLimits, Signals
from heynova.storage import LocalStore


class TestFloorHooksFix:
    """Verify Floor uses FloorHooks instead of Signals for side-effect callbacks."""

    def test_floor_due_no_attribute_error(self) -> None:
        floor = Floor(FloorLimits())
        assert floor.due(busy=False) is None
        assert isinstance(floor.hooks, FloorHooks)

    def test_floor_nudge_and_pickup_call_hooks_speak(self) -> None:
        now = 100.0
        spoken: list[str] = []
        hooks = FloorHooks(speak=lambda text: spoken.append(text))
        floor = Floor(
            FloorLimits(nudge_after_secs=5.0, resume_after_secs=3.0),
            hooks=hooks,
            clock=lambda: now,
        )

        # Nudge branch: Nova asked a question, then silence passes
        floor.reply_started()
        floor.nova_speaking(True)
        floor.nova_text("Ready to continue?")
        floor.nova_speaking(False)
        now += 6.0
        cue = floor.due(busy=False)
        assert cue is not None
        assert cue["kind"] == "nudge"
        assert spoken == ["Sir?"]
        floor.decided("quiet")

        # Pick-up branch: user cut Nova mid-sentence, aside decided, then silence passes
        floor.reply_started()
        floor.nova_speaking(True)
        floor.nova_text("Let me explain the first step")
        floor.user_speaking(True)
        floor.nova_speaking(False)
        floor.user_speaking(False)
        floor.heard(Signals())
        floor.decided("quiet", "aside")
        now += 20.0
        cue2 = floor.due(busy=False)
        assert cue2 is not None
        assert cue2["kind"] == "pick-up"
        assert spoken == ["Sir?", "Sir?"]


class TestMomentNotesStorageFix:
    """Verify LocalStore moment_notes schema and CRUD methods."""

    @pytest.fixture
    def store(self) -> LocalStore:
        with tempfile.TemporaryDirectory() as tmpdir:
            yield LocalStore(Path(tmpdir) / "test_mm.db")

    def test_save_list_dedupe_trim_and_clear(self, store: LocalStore) -> None:
        assert store.save_moment_note("") == 0
        assert store.save_moment_note("   ") == 0

        id1 = store.save_moment_note("user asked about weather")
        assert id1 > 0
        # Identical within 60s deduplicates to same ID
        id2 = store.save_moment_note("user asked about weather")
        assert id2 == id1

        long_text = "A" * 250
        id3 = store.save_moment_note(long_text)
        assert id3 > id1

        notes = store.list_moment_notes(10)
        assert len(notes) == 2
        assert len(str(notes[0]["text"])) == 200
        assert notes[1]["text"] == "user asked about weather"

        cleared = store.clear_moment_notes()
        assert cleared == 2
        assert store.list_moment_notes(10) == []


class TestOverlayHelpers:
    """Pure math and PIL helper tests for heynova.overlay."""

    def test_premul_and_palette_helpers(self) -> None:
        from heynova.overlay import ACCENT, PALETTES, ease_out, hexrgb, make_lut, mmss, premul

        img = Image.new("RGBA", (2, 2), (200, 100, 50, 128))
        arr = premul(img)
        assert arr.shape == (2, 2, 4)
        assert arr.dtype == np.uint8
        # Premultiplied BGRA
        assert arr[0, 0, 0] == (50 * 128) // 255
        assert arr[0, 0, 1] == (100 * 128) // 255
        assert arr[0, 0, 2] == (200 * 128) // 255
        assert arr[0, 0, 3] == 128

        lut = make_lut(PALETTES["live"])
        assert lut.shape == (256, 3)
        assert lut.dtype == np.float32
        assert hexrgb(ACCENT["live"]) == (79, 179, 255)
        assert ease_out(0.0) == 0.0
        assert ease_out(1.0) == 1.0
        assert mmss(65000) == "1:05"

    def test_text_and_mask_helpers(self) -> None:
        from heynova.overlay import circle_mask, ellipsize, font, rr_mask, wrap2, wrap_lines

        f = font("reg", 13.0)
        short = ellipsize("hello world", f, 500.0)
        assert short == "hello world"
        clipped = ellipsize("a very long sentence that definitely overflows", f, 60.0)
        assert clipped.endswith("…")
        assert len(wrap2("one two three four five six seven eight nine ten", f, 90.0)) == 2
        assert len(wrap_lines("one two three four five six seven eight nine ten", f, 80.0, 3)) <= 3
        assert rr_mask(40, 20, 6).size == (40, 20)
        assert circle_mask(24).size == (24, 24)


@pytest.mark.skipif(platform.system() != "Windows", reason="Win32 layered windows require Windows")
class TestWindowsDesktopShell:
    """Live Win32 DesktopShell lifecycle and capture-exclusion tests."""

    def test_desktop_shell_lifecycle_and_on_stop(self) -> None:
        from heynova.overlay import DesktopShell

        stopped = threading.Event()
        shell = DesktopShell(on_stop=stopped.set)
        shell.start()
        assert shell.is_running is True

        try:
            shell.set_state(
                phase="running",
                task="Verify DesktopShell",
                step=1,
                max_steps=3,
                thought="Testing Aura, Comet, and HUD",
                cursor=(300, 300),
                click=True,
            )
            shell.set_expanded(True)
            time.sleep(0.18)

            # Simulate physical Esc callback queuing esc_key
            shell.q.put({"cmd": "esc_key"})
            assert stopped.wait(timeout=1.5)

            shell.set_state(phase="done", task="Verify DesktopShell", step=3, max_steps=3, status="done", summary="All good")
            time.sleep(0.12)
            shell.hide()
            time.sleep(0.08)
        finally:
            shell.shutdown()

        assert shell.is_running is False

    def test_capture_exclusion_excludes_hud_from_imagegrab(self) -> None:
        from heynova.overlay import DesktopShell, WDA_EXCLUDEFROMCAPTURE

        shell = DesktopShell()
        shell.start()
        try:
            sw, sh = shell.sw, shell.sh
            # Grab baseline top-center strip where HUD sits
            box = (max(0, (sw - 520) // 2), 10, min(sw, (sw + 520) // 2), 120)
            before = np.asarray(ImageGrab.grab(bbox=box), dtype=np.int16)

            shell.set_state(
                phase="running",
                task="Capture exclusion smoke test",
                step=1,
                max_steps=5,
                thought="This HUD must not appear in screenshots",
            )
            time.sleep(0.25)

            # Verify Win32 display affinity is WDA_EXCLUDEFROMCAPTURE
            assert shell.hud is not None
            affinity = ctypes.c_uint32(0)
            ok = ctypes.windll.user32.GetWindowDisplayAffinity(shell.hud.win.hwnd, ctypes.byref(affinity))
            assert ok != 0
            assert affinity.value == WDA_EXCLUDEFROMCAPTURE

            after = np.asarray(ImageGrab.grab(bbox=box), dtype=np.int16)
            # No dark glass card pixels should leak into screen capture; allow tiny ambient desktop variance
            mean_diff = float(np.mean(np.abs(after - before)))
            assert mean_diff < 12.0, f"Unexpected screen diff during capture exclusion: {mean_diff}"
        finally:
            shell.shutdown()

    def test_app_py_ast_and_bridge_semantics(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        import logging
        import sys
        import types
        from unittest.mock import MagicMock

        app_path = Path(__file__).resolve().parent.parent / "heynova" / "app.py"
        source = app_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(app_path))
        assert tree is not None
        assert "DesktopShell" in source
        assert "FloorHooks" in source
        assert "Signals(" not in source

        # Verify AppController bridge methods directly (stubbing pre-existing missing deps)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        if "loguru" not in sys.modules:
            loguru_stub = types.ModuleType("loguru")
            loguru_stub.logger = logging.getLogger("loguru_stub")  # type: ignore[attr-defined]
            monkeypatch.setitem(sys.modules, "loguru", loguru_stub)
        if "heynova.computer_use" not in sys.modules:
            cu_stub = types.ModuleType("heynova.computer_use")
            cu_stub.AutonomousComputerUse = object  # type: ignore[attr-defined]
            monkeypatch.setitem(sys.modules, "heynova.computer_use", cu_stub)

        from heynova.app import AppController

        dummy = AppController.__new__(AppController)
        dummy._shell = MagicMock()
        dummy._shell.is_running = True
        dummy._shell_hide_timer = None
        dummy._shell_hide_lock = threading.Lock()
        dummy._shell_step = 2
        dummy._shell_max_steps = 10
        dummy._shell_task = "Test task"
        dummy._visual_overlay = MagicMock()
        dummy._word_preview = MagicMock()

        # cursor_move -> shell.set_state("running", ...)
        dummy._bridge_visual_to_shell({"kind": "cursor_move", "x": 100, "y": 200, "doing": "Moving cursor"})
        dummy._shell.set_state.assert_called_with(
            phase="running",
            task="Test task",
            step=2,
            max_steps=10,
            thought="Moving cursor",
            cursor=(100, 200),
            click=False,
        )

        # click -> click=True
        dummy._bridge_visual_to_shell({"kind": "click", "x": 150, "y": 250, "doing": "Clicking Submit"})
        dummy._shell.set_state.assert_called_with(
            phase="running",
            task="Test task",
            step=2,
            max_steps=10,
            thought="Clicking Submit",
            cursor=(150, 250),
            click=True,
        )

        # word_start -> ignored by shell, forwarded to _word_preview; _visual_overlay disabled when shell active
        dummy._shell.set_state.reset_mock()
        word_evt = {"kind": "word_start", "filename": "Doc.docx"}
        dummy._bridge_visual_to_shell(word_evt)
        dummy._shell.set_state.assert_not_called()
        dummy._on_visual_event(word_evt)
        dummy._visual_overlay.handle_event.assert_not_called()
        dummy._word_preview.handle_event.assert_called_once_with(word_evt)

        # idle -> done state + scheduled hide
        dummy._bridge_visual_to_shell({"kind": "idle", "status": "idle", "doing": "Done — Control returned to you"})
        dummy._shell.set_state.assert_called_with(
            phase="done",
            task="Test task",
            step=2,
            max_steps=10,
            status="done",
            summary="Done — Control returned to you",
        )
        dummy._cancel_shell_hide()

    def test_aura_take_over_and_hud_hover_expand(self) -> None:
        from heynova.overlay import Aura, Hud

        now = time.perf_counter()
        a1 = Aura(400, 300, 1.0, 0, 0)
        a2 = Aura(400, 300, 1.0, 400, 0)
        try:
            a1.set_tone("ok", now)
            a1.fade_to(1.0, now)
            a1.frame(now + 0.1)
            a2.take_over(a1)
            assert a2.tone == "ok"
            assert a2.alpha_target == 1.0
        finally:
            a1.win.destroy()
            a2.win.destroy()

        hud = Hud(1920, 1.0)
        try:
            hud.set_state({"phase": "running", "task": "Test hover", "step": 1, "maxSteps": 3, "thought": "Working"}, now)
            hud.frame(now + 0.05)
            pill = hud.layout["pill_local"]
            # Hover inside pill expands HUD
            hud.set_pointer(hud.win.x + pill[0] + 10, hud.win.y + pill[1] + 10, now + 0.1)
            assert hud.expanded is True
            # Moving outside collapses after HOVER_GRACE_S (0.6s)
            hud.set_pointer(0, 0, now + 0.2)
            assert hud.expanded is True
            hud.set_pointer(0, 0, now + 0.9)
            assert hud.expanded is False
        finally:
            hud.win.destroy()
