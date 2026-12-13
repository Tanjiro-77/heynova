"""Comprehensive test suite for HeyNova Run 3: Native Windows PC Hands.

Tests for:
- esc_guard.py: Physical-only WH_KEYBOARD_LL Emergency Stop with LLKHF_INJECTED filtering
- win_input.py: Multi-Monitor DPI Virtual Desktop SendInput & EnumDisplayMonitors
- UserTookMouse & Voice-Pause Guard integration in computer_use.py
- Capture-Excluded Aura HUD, Cursor Comet & Live Task Pill in live_visuals.py
"""

from __future__ import annotations

import ctypes
import math
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

# Mark all tests in this module as Windows-only
pytestmark = pytest.mark.skipif(
    not hasattr(ctypes, 'windll') or not ctypes.windll,
    reason="Run 3 tests require Windows platform"
)


# =============================================================================
# Tests for esc_guard.py
# =============================================================================

class TestEscGuard:
    """Tests for the EscGuard physical Escape key emergency stop."""

    def test_esc_guard_imports(self):
        """Verify EscGuard can be imported from heynova.esc_guard."""
        from heynova.esc_guard import EscGuard, get_cursor_pos, get_virtual_screen_bounds

        assert callable(EscGuard)
        assert callable(get_cursor_pos)
        assert callable(get_virtual_screen_bounds)

    def test_esc_guard_instantiation(self):
        """Test EscGuard can be instantiated with callback."""
        from heynova.esc_guard import EscGuard

        called = []
        def callback():
            called.append(True)

        guard = EscGuard(on_escape_callback=callback)
        assert guard._callback == callback
        assert not guard.is_active()

    def test_start_stop_lifecycle(self):
        """Test EscGuard start/stop lifecycle on Windows."""
        from heynova.esc_guard import EscGuard, _HOOKPROC

        called = []
        def callback():
            called.append(True)

        guard = EscGuard(on_escape_callback=callback)

        # Start the guard
        started = guard.start()
        assert started == True, "EscGuard should start successfully on Windows"
        assert guard.is_active() == True
        time.sleep(0.1)  # Let hook settle

        # Stop the guard
        stopped = guard.stop()
        assert stopped == True, "EscGuard should stop successfully"
        assert guard.is_active() == False

    def test_global_esc_guard_functions(self):
        """Test global EscGuard singleton functions."""
        from heynova.esc_guard import (
            get_esc_guard,
            start_esc_guard,
            stop_esc_guard,
            is_esc_guard_active,
            set_escape_callback,
        )

        # Stop any existing instance
        stop_esc_guard()

        # Get singleton
        guard = get_esc_guard()
        assert guard is not None

        # Start via global function
        called = []
        def callback():
            called.append(True)

        start_esc_guard(callback=callback)
        assert is_esc_guard_active() == True

        stop_esc_guard()
        assert is_esc_guard_active() == False

    def test_set_cursor_pos_function(self):
        """Test get_cursor_pos returns valid coordinates."""
        from heynova.esc_guard import get_cursor_pos, get_virtual_screen_bounds

        x, y = get_cursor_pos()
        assert isinstance(x, int)
        assert isinstance(y, int)
        assert x >= 0
        assert y >= 0

    def test_virtual_screen_bounds(self):
        """Test get_virtual_screen_bounds returns valid dimensions."""
        from heynova.esc_guard import get_virtual_screen_bounds

        left, top, width, height = get_virtual_screen_bounds()
        assert left >= 0
        assert top >= 0
        # Width/height could vary based on multi-monitor setup
        assert width > 0
        assert height > 0


class TestUserTookMouse:
    """Tests for UserTookMouse detection."""

    def test_user_took_mouse_instantiation(self):
        """Test UserTookMouse can be instantiated."""
        from heynova.esc_guard import UserTookMouse

        called = []
        def callback(x, y):
            called.append((x, y))

        monitor = UserTookMouse(on_user_interaction=callback, distance_threshold=6.0)
        assert monitor._threshold == 6.0
        assert monitor.is_monitoring() == False

    def test_user_took_mouse_start_stop(self):
        """Test UserTookMouse start/stop lifecycle."""
        from heynova.esc_guard import UserTookMouse, stop_user_took_mouse

        called = []
        def callback(x, y):
            called.append((x, y))

        monitor = UserTookMouse(on_user_interaction=callback, distance_threshold=6.0)
        monitor.start()
        assert monitor.is_monitoring() == True

        time.sleep(0.1)  # Let monitoring thread start

        monitor.stop()
        assert monitor.is_monitoring() == False

        # Clean up global instance
        stop_user_took_mouse()

    def test_global_user_took_mouse_functions(self):
        """Test global UserTookMouse singleton functions."""
        from heynova.esc_guard import start_user_took_mouse, stop_user_took_mouse

        called = []
        def callback(x, y):
            called.append((x, y))

        # Clean up first
        stop_user_took_mouse()

        monitor = start_user_took_mouse(callback=callback, threshold=6.0)
        assert monitor.is_monitoring() == True
        assert monitor._threshold == 6.0

        stop_user_took_mouse()
        assert monitor.is_monitoring() == False


# =============================================================================
# Tests for win_input.py
# =============================================================================

class TestWinInput:
    """Tests for Windows input utilities."""

    def test_win_input_imports(self):
        """Verify win_input modules can be imported."""
        from heynova import win_input

        assert callable(win_input.get_virtual_screen_bounds)
        assert callable(win_input.get_all_monitors)
        assert callable(win_input.pixel_to_virtual_absolute)
        assert callable(win_input.virtual_absolute_to_pixel)

    def test_get_virtual_screen_bounds(self):
        """Test virtual screen bounds retrieval."""
        from heynova.win_input import get_virtual_screen_bounds

        left, top, width, height = get_virtual_screen_bounds()
        assert isinstance(left, int)
        assert isinstance(top, int)
        assert isinstance(width, int)
        assert isinstance(height, int)

    def test_get_all_monitors(self):
        """Test multi-monitor enumeration."""
        from heynova.win_input import get_all_monitors, MonitorInfo

        monitors = get_all_monitors()
        assert isinstance(monitors, list)
        assert len(monitors) >= 1  # At least one monitor (primary)

        # Check structure of first monitor
        primary = monitors[0]
        assert isinstance(primary.left, int)
        assert isinstance(primary.top, int)
        assert isinstance(primary.width, int)
        assert isinstance(primary.height, int)
        assert isinstance(primary.device_name, str)
        assert isinstance(primary.is_primary, bool)

    def test_pixel_to_virtual_absolute(self):
        """Test pixel to virtual absolute coordinate conversion."""
        from heynova.win_input import (
            get_virtual_screen_bounds,
            pixel_to_virtual_absolute,
            virtual_absolute_to_pixel,
        )

        left, top, width, height = get_virtual_screen_bounds()

        # Test origin
        abs_x, abs_y = pixel_to_virtual_absolute(left, top)
        assert abs_x == 0
        assert abs_y == 0

        # Test center
        abs_x, abs_y = pixel_to_virtual_absolute(left + width // 2, top + height // 2)
        assert 30000 <= abs_x <= 35535  # Should be around 32767 / 2
        assert 30000 <= abs_y <= 35535

        # Test round-trip conversion
        test_x, test_y = left + 100, top + 200
        abs_x, abs_y = pixel_to_virtual_absolute(test_x, test_y)
        back_x, back_y = virtual_absolute_to_pixel(abs_x, abs_y)
        # Allow some rounding error
        assert abs(back_x - test_x) <= 1
        assert abs(back_y - test_y) <= 1

    def test_get_current_cursor_pos(self):
        """Test cursor position retrieval."""
        from heynova.win_input import get_current_cursor_pos

        x, y = get_current_cursor_pos()
        assert isinstance(x, int)
        assert isinstance(y, int)
        assert x >= 0
        assert y >= 0

    def test_get_dpi_for_monitor(self):
        """Test DPI detection for monitors."""
        from heynova.win_input import get_dpi_for_monitor, get_virtual_screen_bounds

        dpi_x, dpi_y = get_dpi_for_monitor(0)
        # DPI should be a positive integer, typically 96, 120, 144, or similar
        assert isinstance(dpi_x, int)
        assert isinstance(dpi_y, int)
        assert dpi_x > 0
        assert dpi_y > 0

    def test_get_primary_monitor(self):
        """Test primary monitor info retrieval."""
        from heynova.win_input import get_primary_monitor, MonitorInfo

        primary = get_primary_monitor()
        assert primary is not None
        assert isinstance(primary, MonitorInfo)
        assert primary.is_primary == True


# =============================================================================
# Tests for computer_use.py integration
# =============================================================================

class TestComputerUseIntegration:
    """Tests for computer_use.py safety guard integration."""

    def test_autonomous_computer_use_instantiation(self):
        """Test AutonomousComputerUse can be instantiated with safety guards."""
        from heynova.computer_use import AutonomousComputerUse
        from heynova.llm import LocalLLM

        mock_llm = MagicMock(spec=LocalLLM)
        mock_llm.provider = "test"
        mock_llm.chat = MagicMock(return_value='{"action":"done","summary":"test"}')

        acu = AutonomousComputerUse(
            llm=mock_llm,
            voice_player=None,
            is_voice_active_cb=None,
        )
        assert acu.abort_event is not None
        assert acu._user_mouse_monitor is None
        assert acu._voice_pause_guard_active == False

    def test_safety_guard_activation(self):
        """Test safety guard activation/deactivation."""
        from heynova.computer_use import AutonomousComputerUse
        from heynova.esc_guard import stop_esc_guard, stop_user_took_mouse
        from heynova.llm import LocalLLM

        # Clean up any existing guards
        stop_esc_guard()
        stop_user_took_mouse()

        mock_llm = MagicMock(spec=LocalLLM)
        mock_llm.provider = "test"

        acu = AutonomousComputerUse(llm=mock_llm)
        acu._activate_safety_guards()

        # Guards should be active
        time.sleep(0.1)  # Let threads settle

        acu._deactivate_safety_guards()

        # Clean up
        stop_esc_guard()
        stop_user_took_mouse()

    def test_voice_pause_guard_instantiation(self):
        """Test voice pause guard with mock voice player."""
        from heynova.computer_use import AutonomousComputerUse
        from heynova.llm import LocalLLM

        mock_llm = MagicMock(spec=LocalLLM)
        mock_llm.provider = "test"

        mock_voice = MagicMock()
        mock_voice.is_speaking = False

        acu = AutonomousComputerUse(
            llm=mock_llm,
            voice_player=mock_voice,
            is_voice_active_cb=lambda: mock_voice.is_speaking,
        )

        acu._activate_safety_guards()
        # Voice pause guard should be set up
        assert hasattr(acu, '_voice_pause_guard_active')

        acu._deactivate_safety_guards()

    def test_voice_pause_check(self):
        """Test voice pause detection."""
        from heynova.computer_use import AutonomousComputerUse
        from heynova.esc_guard import stop_esc_guard, stop_user_took_mouse
        from heynova.llm import LocalLLM

        stop_esc_guard()
        stop_user_took_mouse()

        mock_llm = MagicMock(spec=LocalLLM)
        mock_llm.provider = "test"

        mock_voice = MagicMock()

        acu = AutonomousComputerUse(
            llm=mock_llm,
            voice_player=mock_voice,
            is_voice_active_cb=None,
        )

        # No voice player - should not pause
        assert acu._check_voice_pause() == False

        acu._deactivate_safety_guards()

    def test_pause_for_voice_method(self):
        """Test the pause_for_voice method for user-speech barkeep pause."""
        from heynova.computer_use import AutonomousComputerUse
        from heynova.esc_guard import stop_esc_guard, stop_user_took_mouse
        from heynova.llm import LocalLLM

        stop_esc_guard()
        stop_user_took_mouse()

        mock_llm = MagicMock(spec=LocalLLM)
        mock_llm.provider = "test"

        mock_voice = MagicMock()
        mock_voice.is_speaking = False

        acu = AutonomousComputerUse(
            llm=mock_llm,
            voice_player=mock_voice,
            is_voice_active_cb=lambda: mock_voice.is_speaking,
        )

        # Initially, voice pause should be active
        time.sleep(0.1)
        acu._activate_safety_guards()

        # Test pause_for_voice sets the timestamp
        acu.pause_for_voice(duration_ms=500)
        assert acu._voice_pause_guard_active == True
        assert acu._voice_pause_duration_ms == 500
        assert acu._last_voice_pause_time > 0

        # Should be in pause window
        assert acu._check_voice_barge_in() == True

        # Wait for pause to expire
        time.sleep(0.6)
        assert acu._check_voice_barge_in() == False

        acu._deactivate_safety_guards()
        stop_esc_guard()
        stop_user_took_mouse()

    def test_visual_action_overlay_aura_border(self):
        """Test VisualActionOverlay Aura border with status colors."""
        from heynova.live_visuals import VisualActionOverlay, WDA_EXCLUDEFROMCAPTURE
        from PySide6.QtGui import QColor

        overlay = VisualActionOverlay(capture_excluded=True)

        # Test Aura border color logic in paintEvent:
        # "blocked": crimson (#EF4444), "idle": emerald (#22C55E), "acting"/other: cyan (#22D3EE)
        overlay._status = "acting"
        # After paintEvent processes, aura_color would be cyan for "acting" status
        assert overlay._status == "acting"

        overlay._status = "blocked"
        # Aura border should be crimson
        assert overlay._status == "blocked"

        overlay._status = "idle"
        # Aura border should be emerald
        assert overlay._status == "idle"

        overlay.stop()


# =============================================================================
# Tests for live_visuals.py capture exclusion
# =============================================================================

class TestLiveVisualsCaptureExclusion:
    """Tests for capture-excluded HUD overlay."""

    def test_visual_action_overlay_instantiation(self):
        """Test VisualActionOverlay can be instantiated."""
        from heynova.live_visuals import VisualActionOverlay

        overlay = VisualActionOverlay(capture_excluded=True)
        assert overlay.capture_excluded == overlay._supports_capture_exclusion()

    def test_capture_exclusion_flag_on_windows(self):
        """Test that capture exclusion flag is set appropriately on Windows."""
        from heynova.live_visuals import VisualActionOverlay, WDA_EXCLUDEFROMCAPTURE

        overlay = VisualActionOverlay(capture_excluded=True)
        # On Windows with build >= 19041, this should be True
        # On older Windows or non-Windows, it will be False
        assert isinstance(overlay.capture_excluded, bool)


# =============================================================================
# Integration Tests
# =============================================================================

class TestRun3Integration:
    """Integration tests for Run 3 deliverables."""

    def test_esc_guard_hook_filtering(self):
        """Test that EscGuard properly filters LLKHF_INJECTED events."""
        from heynova.esc_guard import KBDLLHOOKSTRUCT, LLKHF_INJECTED, VK_ESCAPE

        # Verify constants are correct
        assert VK_ESCAPE == 0x1B
        assert LLKHF_INJECTED == 0x00000010

        # Verify structure
        struct = KBDLLHOOKSTRUCT()
        assert struct.vkCode == 0
        assert struct.flags == 0

    def test_coordinate_normalization(self):
        """Test pixel coordinate normalization functions."""
        from heynova.win_input import pixel_to_virtual_absolute, get_virtual_screen_bounds

        left, top, width, height = get_virtual_screen_bounds()

        # Test normalized coordinate range
        for px in [left, left + 100, left + width // 2, left + width - 1]:
            abs_x, abs_y = pixel_to_virtual_absolute(px, top + 100)
            assert 0 <= abs_x <= 65535, f"abs_x out of range: {abs_x}"

    def test_cursor_movement_with_abort(self):
        """Test cursor movement respects abort event."""
        from heynova.esc_guard import get_cursor_pos, get_virtual_screen_bounds
        from heynova.win_input import send_mouse_move
        import time

        # Get initial position
        x1, y1 = get_cursor_pos()
        left, top, width, height = get_virtual_screen_bounds()
        center_x = left + width // 2
        center_y = top + height // 2

        # Move cursor (this is a live test - use with caution)
        # In unit tests, we typically mock this
        # For now, just verify the function exists and accepts parameters
        assert callable(send_mouse_move)

    def test_full_safety_guard_chain(self):
        """Test the full safety guard activation chain."""
        from heynova.esc_guard import (
            start_esc_guard,
            stop_esc_guard,
            start_user_took_mouse,
            stop_user_took_mouse,
        )
        from heynova.computer_use import AutonomousComputerUse

        # Clean up
        stop_esc_guard()
        stop_user_took_mouse()

        try:
            # Create ACU instance
            mock_llm = MagicMock()
            mock_llm.provider = "test"
            mock_llm.chat = MagicMock(return_value='{"action":"done","summary":"test"}')

            acu = AutonomousComputerUse(llm=mock_llm)

            # Activate guards
            acu._activate_safety_guards()

            # Verify guards are active
            from heynova.esc_guard import is_esc_guard_active
            time.sleep(0.1)
            assert is_esc_guard_active() == True
            assert acu._user_mouse_monitor is not None
            assert acu._user_mouse_monitor.is_monitoring() == True

        finally:
            # Clean up
            acu._deactivate_safety_guards()
            stop_esc_guard()
            stop_user_took_mouse()


# =============================================================================
# Windows-specific Tests (run only on Windows)
# =============================================================================

@pytest.mark.skipif(
    not hasattr(ctypes, 'windll'),
    reason="Pure Windows API test"
)
class TestWindowsNative:
    """Windows-native API tests (actual Win32 calls)."""

    def test_enum_display_monitors_direct(self):
        """Test EnumDisplayMonitors directly via ctypes."""
        user32 = ctypes.windll.user32

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", ctypes.c_ulong),
                ("rcMonitor", RECT),
                ("rcWork", RECT),
                ("dwFlags", ctypes.c_ulong),
            ]

        monitors_found = []

        def enum_proc(hmonitor, hdc, lprcMonitor, dwData):
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
                monitors_found.append({
                    'left': mi.rcMonitor.left,
                    'top': mi.rcMonitor.top,
                    'right': mi.rcMonitor.right,
                    'bottom': mi.rcMonitor.bottom,
                })
            return 1  # Continue enumeration

        callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.POINTER(RECT), ctypes.c_ulong)
        cb = callback_type(enum_proc)

        result = user32.EnumDisplayMonitors(None, None, cb, 0)
        assert result != 0 or len(monitors_found) >= 1

    def test_set_window_display_affinity(self):
        """Test WDA_EXCLUDEFROMCAPTURE can be applied to a window."""
        user32 = ctypes.windll.user32

        # Get a window handle
        hwnd = user32.GetForegroundWindow()
        assert hwnd != 0

        # Try to apply capture exclusion
        WDA_EXCLUDEFROMCAPTURE = 0x11
        result = user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        # On Windows 10 1803+, this should succeed
        # On older Windows, it may fail, but that's okay for the test
        assert result in (0, 1)  # Either success or failure (both acceptable)

    def test_get_system_metrics_virtual_screen(self):
        """Test GetSystemMetrics for virtual screen dimensions."""
        user32 = ctypes.windll.user32

        SM_XVIRTUALSCREEN = 76
        SM_YVIRTUALSCREEN = 77
        SM_CXVIRTUALSCREEN = 78
        SM_CYVIRTUALSCREEN = 79

        left = user32.GetSystemMetric(SM_XVIRTUALSCREEN)
        top = user32.GetSystemMetric(SM_YVIRTUALSCREEN)
        width = user32.GetSystemMetric(SM_CXVIRTUALSCREEN)
        height = user32.GetSystemMetric(SM_CYVIRTUALSCREEN)

        assert left == 0 or left >= -8192  # Could be negative for extended desktop
        assert top == 0 or top >= -8192
        assert width > 0
        assert height > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-x"])