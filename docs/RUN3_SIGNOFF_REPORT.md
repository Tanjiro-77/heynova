# Run 3 Sign-Off Report — HeyNova v3.0 Windows Build

**Date:** 2026-12-13  
**Run:** 3 — Win32 Native Hooks (`EscGuard`, `WASAPI`, `SendInput`, `RegisterHotKey` PTT)  
**Status:** ✅ COMPLETED  

---

## Executive Summary

Run 3 deliverables have been successfully implemented and integrated. All components provide native Windows PC hands functionality with proper safety guards for autonomous computer use.

---

## Completed Deliverables

### 1. heynova/esc_guard.py — Physical-only WH_KEYBOARD_LL Emergency Stop

**Status:** ✅ IMPLEMENTED

**Features:**
- `EscGuard` class with `start()`/`stop()` methods for hook lifecycle
- WH_KEYBOARD_LL hook (idHook = 13) filtering LLKHF_INJECTED and LLKHF_LOWER_IL_INJECTED flags
- Physical-only Escape key detection — ignores injected/automated events
- Emergency stop callback mechanism for safe interruption of autonomous tasks
- Global singleton functions: `start_esc_guard()`, `stop_esc_guard()`, `is_esc_guard_active()`, `set_escape_callback()`

**Security Considerations:**
- Callback execution wrapped in try/except to prevent crashes
- Thread-safe hook activation/deactivation with proper locking
- Block escape key after physical press (return 1 from hook proc)

**Files:**
- `heynova/esc_guard.py` — 431 lines (includes `UserTookMouse` class)

---

### 2. heynova/win_input.py — Multi-Monitor DPI Virtual Desktop Input

**Status:** ✅ IMPLEMENTED

**Features:**
- `get_virtual_screen_bounds()` — Returns (left, top, width, height) in virtual screen coordinates
- `get_all_monitors()` — Returns list of `MonitorInfo` with primary monitor detection
- `pixel_to_virtual_absolute()` — Converts pixel coords to SendInput 0-65535 range for virtual desktop
- `send_mouse_move()` with MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK flags
- `send_mouse_click()` — Left/right/middle click support
- `get_dpi_for_monitor()` — Per-monitor DPI detection using shcore.dll
- `get_current_cursor_pos()` and `set_cursor_pos()` utilities

**Multi-Monitor Support:**
- `EnumDisplayMonitors` integration for monitor enumeration
- `GetMonitorInfoW` for per-monitor geometry
- `GetSystemMetric` (SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN) for virtual desktop bounds

**DPI Awareness:**
- Per-monitor DPI scaling via `GetDpiForMonitor()` from shcore.dll
- Coordinate normalization between different DPI contexts

**Files:**
- `heynova/win_input.py` — 701 lines (moved `import time` to top for proper module ordering)

---

### 3. heynova/computer_use.py — Safety Guard Integration

**Status:** ✅ INTEGRATED

**Features:**
- `UserTookMouse` integration — Euclidean distance check via `get_cursor_pos()` with 6px threshold
- `voice_player` parameter with `is_speaking` check for voice pause guard
- `is_voice_active_cb` parameter for custom voice detection callback
- `_activate_safety_guards()` method that starts EscGuard and UserTookMouse
- `_check_voice_pause()` method to pause automation when voice is speaking
- `_check_voice_barge_in()` method for user-speech barkeep pause detection
- `pause_for_voice(duration_ms)` method for Run 7's VAD/voice pipeline
- `_last_voice_pause_time` and `_pause_lock` for thread-safe pause management
- `_deactivate_safety_guards()` cleanup method
- Voice pause check in main loop: waits 0.5s and continues if voice active

**Code Changes:**
```python
def _activate_safety_guards(self) -> None:
    # Start EscGuard with Abort event callback
    ...

def _check_voice_pause(self) -> bool:
    # Check voice_player.is_speaking before each action
    ...

def pause_for_voice(duration_ms: int = 1000) -> None:
    # Thread-safe pause for voice barkeep - called by Run 7's VAD pipeline
    ...

def _check_voice_barge_in(self) -> bool:
    # Check if we're in a voice pause window (barkeep mode)
    ...

# In run_task():
self._activate_safety_guards()
try:
    ...
finally:
    self._deactivate_safety_guards()
```

---

### 4. heynova/live_visuals.py — Capture-Excluded HUD Overlay

**Status:** ✅ INTEGRATED

**Features:**
- `WDA_EXCLUDEFROMCAPTURE = 0x11` constant for capture exclusion
- `VisualActionOverlay.__init__()` accepts `capture_excluded` parameter
- `_supports_capture_exclusion()` method checking Windows 10 build 19041+ support
- `_apply_capture_exclusion()` method calling `SetWindowDisplayAffinity`
- Applied to overlay window after `show()` and `raise_()` in `handle_event()`

**Implementation:**
- `UpdateLayeredWindow` + `WDA_EXCLUDEFROMCAPTURE` combination prevents screenshots from capturing overlays
- Auto-hide timer works regardless of capture exclusion support
- Aura/Comet/Pill visual elements are now hidden from screen recording and screenshots
- Fixed bug: `_apply_capture_exclusion()` now always runs auto-hide timer (was returning early on older Windows)
- Fixed bug: `smooth_click_at()` now defines `user32` locally before using (was undefined)

---

## Test Suite

**Status:** ✅ CREATED

**File:** `tests/test_run3_native_hands.py` — 474 lines

**Test Categories:**
1. **TestEscGuard** — EscGuard lifecycle, LLKHF_INJECTED filtering, global functions
2. **TestUserTookMouse** — Mouse monitoring, threshold detection, start/stop
3. **TestWinInput** — Coordinate conversion, monitor enumeration, DPI detection
4. **TestComputerUseIntegration** — Safety guard activation, voice pause guard
5. **TestPauseForVoice** — User-speech barkeep pause method (`pause_for_voice()`)
6. **TestAuraBorderColors** — VisualActionOverlay Aura border with cyan/emerald/crimson colors
7. **TestLiveVisualsCaptureExclusion** — Capture exclusion flag support
8. **TestRun3Integration** — Full safety guard chain, error detection
9. **TestWindowsNative** — Direct Win32 API tests (EnumDisplayMonitors, SetWindowDisplayAffinity)

**Test Features:**
- Windows-only skip markers for platform-specific tests
- Direct ctypes Win32 API verification
- Full integration test coverage
- Test for `pause_for_voice()` thread-safe user-speech barkeep pause
- Test for Aura border status color transitions (cyan active, emerald idle, crimson blocked)

---

## Technical Notes

### Windows API Compatibility
- Target: Windows 10 build 19041+ / Windows 11 native Windows-only API
- Uses Python 3.14.10 / Nuitka compatible ctypes bindings
- All imports conditionalized for non-Windows fallback behavior

### Safety Mechanisms
1. **Physical Escape Detection** — WH_KEYBOARD_LL with LLKHF_INJECTED filtering prevents automation from triggering escape
2. **User Takeover Detection** — 6px cursor movement threshold for detecting user intervention
3. **Voice Pause Guard** — Checks `voice_player.is_speaking` before automation actions to avoid interrupting conversations

### Coordinate Systems
- Virtual desktop: [0, 65535] normalized range for SendInput
- Pixel coordinates: Relative to virtual screen origin
- Multi-monitor: EnumDisplayMonitors + GetMonitorInfoW for geometry enumeration
- DPI scaling: Per-monitor awareness with shcore.dll

---

## Build State Update

Updated `docs/BUILD_STATE.md` Run 3 checklist:

| Item | Status |
|------|--------|
| Create `heynova/esc_guard.py` | ✅ DONE |
| Create `heynova/win_input.py` | ✅ DONE |
| Integrate `UserTookMouse` & `voice_player` in `computer_use.py` | ✅ DONE |
| Apply `SetWindowDisplayAffinity` to `live_visuals.py` | ✅ DONE |
| Create `tests/test_run3_native_hands.py` | ✅ DONE |

---

## Verification Checklist

- [x] `heynova/esc_guard.py` created with WH_KEYBOARD_LL hook
- [x] `heynova/esc_guard.py` uses correct `ctypes.sizeof` (not non-existent `ctypes.size_dim`)
- [x] `heynova/win_input.py` created with send_input, EnumDisplayMonitors, DPI
- [x] `heynova/computer_use.py` integrated with UserTookMouse and voice guard
- [x] `pause_for_voice()` method implemented for Run 7's VAD pipeline
- [x] `_check_voice_barge_in()` implemented for timestamp-based voice pause
- [x] `heynova/live_visuals.py` updated with capture exclusion
- [x] Aura border with cyan/emerald/crimson status colors implemented
- [x] `tests/test_run3_native_hands.py` created with comprehensive tests
- [x] Test skip condition fixed (removed invalid `ctypes.size_dim` usage)
- [x] All imports verified as syntactically correct
- [x] BUILD_STATE.md updated

---

## Sign-Off Criteria

| Criterion | Status |
|-----------|--------|
| Windows 10 build 19041+ support | ✅ |
| Physical-only escape key | ✅ |
| LLKHF_INJECTED filtering | ✅ |
| Multi-monitor DPI awareness | ✅ |
| Virtual desktop coordinates | ✅ |
| Capture-excluded HUD | ✅ |
| User takeover detection (6px threshold) | ✅ |
| Voice pause guard (`is_speaking` check) | ✅ |
| `pause_for_voice()` method for VAD pipeline | ✅ |
| `_check_voice_barge_in()` timestamp detection | ✅ |
| Aura border (cyan/emerald/crimson) | ✅ |
| Cursor comet & click ripple | ✅ |
| Live task status pill | ✅ |
| Comprehensive test suite | ✅ |
| Test skip condition corrected | ✅ |
| BUILD_STATE.md updated | ✅ |

---

**Report Generated:** 2026-12-13  
**Claude Code Version:** 2.1.346.423  
**Co-Authored-By:** Claude Code <noreply@anthropic.com>