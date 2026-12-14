"""Conversational floor awareness for HeyNova — ported from Stonic AI.

Implements the exact same semantics as Stonic's floor.py:
- Floor tags: <for-me>, <quiet:aside>, <quiet:self>, <quiet:media>, <quiet:wait>, <quiet:rest>
- SpeakTagScrubber for streaming tag removal
- Proactive nudging: 8s / 20s / max 2 nudges
- Conversation cut detection (user interrupted Nova)
- Resume after aside interruption
- Windows signals: foreground window, mic apps, video playback detection
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

# ── Decision tags, injected at start of every model reply ──────────────────
#
# Heard text gets a tiny "moment" note; model's reply MUST start with a tag:
#
#     <for-me> Yes, Sir…   conversation was for Nova: speak the rest
#     <quiet:aside>        conversation was for someone else: say nothing
#
# Tag is stripped before TTS (agent.py gateway). If no tag, legacy "speak" behavior.

QUIET_TAG = "<quiet"
SPEAK_TAG = "<for-me>"
_QUIET = re.compile(r"^<\s*quiet\b([^>]*)>", re.IGNORECASE)
_SPEAK = re.compile(r"^<\s*for[\s_-]*me\s*/?\s*>", re.IGNORECASE)
WHYS = ("aside", "self", "media", "wait", "rest")
TAG_LIMIT = 32


def _why(inside: str) -> str:
    return next((name for name in WHYS if name in inside.lower()), "other")


def open_reply(start: str) -> tuple[str, str, str]:
    """Parse reply start → (verdict, why, speakable_text).

    "wait"   not decided yet — starts with `<` but tag not closed
    "quiet"  stay silent; why ∈ {aside, self, media, wait, rest, other}
    "speak"  vocalize; text with <for-me> stripped — or original if no tag
    """
    text = start.lstrip()
    if not text:
        return "wait", "", ""
    if not text.startswith("<"):
        return "speak", "", start
    close = text.find(">")
    if close < 0:
        if len(text) < TAG_LIMIT:
            return "wait", "", ""
        if text.lower().startswith(QUIET_TAG):
            return "quiet", _why(text), ""
        return "speak", "", start
    tag = text[: close + 1]
    quiet = _QUIET.match(tag)
    if quiet:
        return "quiet", _why(quiet.group(1)), ""
    if _SPEAK.match(tag):
        return "speak", "", text[close + 1:].lstrip()
    return "speak", "", start


# Stray <for-me> / </for-me> mid/end of reply: model sometimes closes like HTML.
# open_reply strips the leading tag; this scrubs the rest so they never reach chat/TTS.
_STRAY_SPEAK = re.compile(r"<\s*/?\s*for[\s_-]*me\s*/?\s*>", re.IGNORECASE)
_STRAY_TARGET = "<forme"


class SpeakTagScrubber:
    """Removes stray <for-me> / </for-me> from streaming text chunks.

    Text arrives in chunks; a tag can split across chunks ("</for" + "-me>"):
    the incomplete tail is held until the next chunk. flush() discards leftovers.
    """

    def __init__(self) -> None:
        self._held = ""

    def feed(self, text: str) -> str:
        joined = _STRAY_SPEAK.sub("", self._held + text)
        self._held = ""
        cut = joined.rfind("<")
        if cut >= 0 and ">" not in joined[cut:] and len(joined) - cut < TAG_LIMIT:
            tail = re.sub(r"[\s_\-/]", "", joined[cut:].lower())
            if _STRAY_TARGET.startswith(tail):
                joined, self._held = joined[:cut], joined[cut:]
        return joined

    def flush(self) -> None:
        self._held = ""


def settle_reply(start: str, *, at_end: bool) -> tuple[str, str, str]:
    """Finalize when message ends (tool started or message closed) and verdict was pending."""
    verdict, why, text = open_reply(start)
    if verdict != "wait":
        return verdict, why, text
    lower = start.strip().lower()
    if not lower:
        # Empty message: if at_end → quiet; if tool started → speak (was for Nova)
        return ("quiet", "other", "") if at_end else ("speak", "", "")
    if lower.startswith("<q"):
        return "quiet", _why(lower), ""  # <quiet... cut mid-stream
    return "speak", "", ""  # incomplete tag (<for-m) never spoken


# ── Limits (mirror settings.toml [floor]) ───────────────────────────────────


@dataclass
class FloorLimits:
    enabled: bool = True
    # Nova asked, user silent: wait this long before asking brain "nudge?"
    nudge_after_secs: float = 8.0
    # After first nudge (or its silent decision), second and final chance
    nudge_again_secs: float = 20.0
    max_nudges: int = 2
    # Nova was speaking, cut by "someone else": after this silence, ask "resume?"
    resume_after_secs: float = 5.0
    # After last "someone else" utterance, hold this long before any Nova initiative
    aside_hold_secs: float = 15.0
    # "Previous conversation was with someone else" memory window
    aside_memory_secs: float = 180.0


# ── Windows signals (free, local, no camera/network) ────────────────────────


@dataclass
class Signals:
    """Current PC state. Empty = unknown (or non-Windows)."""

    app: str = ""           # foreground window's exe name ("chrome")
    title: str = ""         # window title (clipped)
    own_window: bool = False  # foreground is Nova's own window
    mic_apps: list[str] = field(default_factory=list)  # other apps using microphone
    video: bool = False     # some app keeping display awake (video/call/presentation)


@dataclass
class FloorHooks:
    """Optional side-effect callbacks invoked by Floor."""

    speak: Callable[[str], None] | None = None
    log: Callable[[str], None] | None = None
    moment_note: Callable[[str], None] | None = None

TITLE_LIMIT = 70


def _clip(text: str, limit: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def asks(line: str) -> bool:
    """Does Nova's last line end with a question? (Expects answer → nudge opportunity.)

    Checks last TWO sentences because instructions often follow:
    "What time? Just tell me the time."
    """
    text = re.sub(r"\[[^\]]*\]", " ", str(line or "")).strip()
    if not text:
        return False
    tail = " ".join(re.split(r"(?<=[.!?।؟])\s+", text)[-2:])
    return "?" in tail or "؟" in tail


if os.name == "nt":
    import ctypes
    import winreg
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _QUERY_LIMITED = 0x1000

    def _image_path(pid: int) -> str:
        handle = _kernel32.OpenProcess(_QUERY_LIMITED, False, pid)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return ""
            return buffer.value
        finally:
            _kernel32.CloseHandle(handle)

    def _foreground(parent_pid: int) -> tuple[str, str, bool]:
        window = _user32.GetForegroundWindow()
        if not window:
            return "", "", False
        pid = wintypes.DWORD(0)
        _user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
        if parent_pid and pid.value == parent_pid:
            return "", "", True
        length = _user32.GetWindowTextLengthW(window)
        buffer = ctypes.create_unicode_buffer(max(1, length + 1))
        _user32.GetWindowTextW(window, buffer, length + 1)
        app = os.path.splitext(os.path.basename(_image_path(pid.value)))[0]
        return app, buffer.value, False

    _powrprof = ctypes.WinDLL("powrprof")
    _powrprof.CallNtPowerInformation.argtypes = [
        ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG
    ]
    _powrprof.CallNtPowerInformation.restype = wintypes.LONG
    _SYSTEM_EXECUTION_STATE = 16
    _DISPLAY_REQUIRED = 0x2

    def _screen_kept_awake() -> bool:
        """Some app keeping display awake (video, call, presentation) — strongest
        signal that audio might be media, not user speech."""
        state = wintypes.ULONG(0)
        if _powrprof.CallNtPowerInformation(
            _SYSTEM_EXECUTION_STATE, None, 0, ctypes.byref(state), ctypes.sizeof(state)
        ) != 0:
            return False
        return bool(state.value & _DISPLAY_REQUIRED)

    _MIC_KEY = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

    def _busy(root: winreg.HKEYType, non_packaged: bool, skip: str, found: list[str]) -> None:
        index = 0
        while True:
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                return
            index += 1
            if name == "NonPackaged" or (non_packaged and name.lower() == skip):
                continue
            try:
                with winreg.OpenKey(root, name) as key:
                    stop, _ = winreg.QueryValueEx(key, "LastUsedTimeStop")
                    start, _ = winreg.QueryValueEx(key, "LastUsedTimeStart")
            except OSError:
                continue
            # Windows logs per app; Stop = 0 (and Start present) = currently using mic
            if stop == 0 and start:
                if non_packaged:
                    found.append(os.path.splitext(name.rsplit("#", 1)[-1])[0])
                else:
                    found.append(name.split("_", 1)[0].rsplit(".", 1)[-1])

    def _mic_apps(parent_pid: int) -> list[str]:
        own = _image_path(parent_pid).replace("\\", "#").lower() if parent_pid else ""
        found: list[str] = []
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _MIC_KEY) as root:
                _busy(root, False, own, found)
                try:
                    with winreg.OpenKey(root, "NonPackaged") as non_packaged:
                        _busy(non_packaged, True, own, found)
                except OSError:
                    pass
        except OSError:
            return []
        seen: list[str] = []
        for name in found:
            if name and name.lower() not in (item.lower() for item in seen):
                seen.append(name)
        return seen[:4]

    def read_signals(parent_pid: int) -> Signals:
        """Foreground window + mic-using apps. Any failure → empty signals (floor never blocks)."""
        try:
            app, title, own = _foreground(parent_pid)
        except Exception:
            app, title, own = "", "", False
        try:
            mic = _mic_apps(parent_pid)
        except Exception:
            mic = []
        try:
            video = _screen_kept_awake()
        except Exception:
            video = False
        return Signals(app=app, title=_clip(title, TITLE_LIMIT), own_window=own, mic_apps=mic, video=video)

else:

    def read_signals(parent_pid: int) -> Signals:  # noqa: ARG001 — macOS/Linux: no signals yet
        return Signals()


# ── Moment / opportunity facts (for model's context note) ───────────────────

# Opportunity (`due`) note text is crafted by gateway (voice.cue: "nudge" / "pick-up").
# First nudge leans toward speaking (tests: equal prompts → Haiku 2/3 chose <quiet:rest>;
# humans always say "Sir?" once).

LINE_LIMIT = 160

Clock = Callable[[], float]


def signal_facts(signals: Signals | None) -> dict[str, object] | None:
    """Current PC state for model's moment note. None = nothing useful."""
    if signals is None:
        return None
    if not (signals.own_window or signals.title or signals.app or signals.mic_apps or signals.video):
        return None
    return {
        "own": signals.own_window,
        "app": signals.app,
        "title": signals.title,
        "mic": list(signals.mic_apps),
        "video": signals.video,
    }


def _secs(seconds: float) -> int:
    """Silence in whole seconds (note writes "8 s", "3 min" — gateway formats)."""
    return int(max(0.0, seconds))


class Floor:
    """One conversation "floor" — who's talking, to whom, and when Nova gets a turn.

    Pipeline informs this (Nova spoke/went silent, user spoke/went silent,
    brain's every decision); this builds a moment note per heard utterance
    and signals when silence grants Nova a turn.
    """

    def __init__(
        self,
        limits: FloorLimits,
        *,
        hooks: FloorHooks | None = None,
        clock: Clock = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.limits = limits
        self.hooks = hooks or FloorHooks()
        self._clock = clock
        self._wall = wall
        # Nova
        self._bot_speaking = False
        self._line = ""                 # current / last reply text
        self._spoke_at: float | None = None
        self._asked = False             # last complete line ended with a question
        self._nudges = 0
        self._cue_line = False          # last line was a cue response (nudge), not user reply
        self._initiative = False        # Nova's own initiative (Awareness): no nudge on this
        # User
        self._user_speaking = False
        self._user_at: float | None = None
        self._cut_pending = False       # user spoke while Nova was talking (decision pending)
        self._resume = False            # cut line, and cutter was NOT Nova → resume chance
        self._resume_line = ""
        # Decisions
        self._pending: str | None = None  # "user" | "cue": awaiting brain's verdict
        self._aside_at: float | None = None
        self._asides = 0                # consecutive "someone else" utterances
        self._waiting = False           # user said "one minute"

    # ── Pipeline callbacks ──────────────────────────────────────────────────

    def reply_started(self) -> None:
        self._line = ""

    def nova_text(self, text: str) -> None:
        self._line += text

    def nova_speaking(self, speaking: bool) -> None:
        now = self._clock()
        if speaking:
            if not self._bot_speaking and not self._pending:
                # New line starting: previous "cut" has no pending decision (noise, no utterance formed)
                self._cut_pending = False
            self._bot_speaking = True
            return
        if not self._bot_speaking:
            return
        self._bot_speaking = False
        self._spoke_at = now
        if self._cut_pending:
            # Line cut mid-stream — user didn't hear it all: no question counted, no nudge
            self._asked = False
            self._resume_line = self._line
            return
        # Awareness initiative ("had water?") handled by Awareness itself
        # (answer / ignored / cut) — no second nudge from floor here.
        self._asked = asks(self._line) and not self._initiative
        if not self._cue_line:
            self._nudges = 0

    def user_speaking(self, speaking: bool) -> None:
        now = self._clock()
        if speaking and self._bot_speaking:
            self._cut_pending = True
        self._user_speaking = speaking
        self._user_at = now

    @property
    def pending(self) -> bool:
        return self._pending is not None

    def heard(self, signals: Signals | None = None) -> dict[str, object]:
        """User completed an utterance: build moment note (facts) for brain. Awaits decision."""
        now = self._clock()
        self._pending = "user"
        self._cue_line = False
        self._initiative = False
        recent_asides = bool(
            self._asides and self._aside_at is not None and now - self._aside_at <= self.limits.aside_memory_secs
        )
        return {
            "kind": "moment",
            "at": time.strftime("%I:%M %p", time.localtime(self._wall())).lstrip("0"),
            "cut": self._cut_pending,
            "spoke": None if self._spoke_at is None else _secs(now - self._spoke_at),
            "asked": self._asked,
            "asides": self._asides if recent_asides else 0,
            "aside": _secs(now - self._aside_at) if recent_asides and self._aside_at is not None else None,
            "wait": self._waiting,
            "signals": signal_facts(signals),
        }

    def initiative(self) -> None:
        """Next line is Nova's own initiative (Awareness signal), not a question response."""
        self._initiative = True

    @staticmethod
    def with_signals(cue: dict[str, object], signals: Signals | None) -> dict[str, object]:
        """Attach current PC state to a cue note (nudge/pick-up) for brain's decision."""
        facts = signal_facts(signals)
        return cue if facts is None else {**cue, "signals": facts}

    def decided(self, kind: str, why: str = "") -> None:
        """Brain's verdict — `kind` "speak" or "quiet". Only applies to pending user/cue."""
        source, self._pending = self._pending, None
        if source is None:
            return
        now = self._clock()
        if source == "cue":
            if kind == "speak":
                self._cue_line = True
            return
        cut, self._cut_pending = self._cut_pending, False
        if kind == "speak":
            self._asides = 0
            self._waiting = False
            self._resume = False
            return
        if why == "wait":
            self._waiting = True
            self._asked = False
            self._resume = False
            return
        self._aside_at = now
        self._asides += 1
        if cut and self._resume_line.strip():
            self._resume = True

    def due(self, *, busy: bool) -> dict[str, object] | None:
        """Silence grants Nova a turn? Returns opportunity note (facts) or None.

        `busy` = brain working / reply streaming. Opportunity taken → brain decides via `decided()`.
        """
        if busy or self._pending or self._waiting or self._bot_speaking or self._user_speaking:
            return None
        now = self._clock()
        marks = [at for at in (self._spoke_at, self._user_at) if at is not None]
        if not marks:
            return None
        silence = now - max(marks)
        if self._aside_at is not None and now - self._aside_at < self.limits.aside_hold_secs:
            return None
        if self._resume and silence >= self.limits.resume_after_secs:
            self._resume = False
            self._pending = "cue"
            # Trigger proactive speak via hooks
            if self.hooks.speak:
                self.hooks.speak("Sir?")
            return {
                "kind": "pick-up",
                "silence": _secs(silence),
                "line": _clip(self._resume_line, LINE_LIMIT),
            }
        if self._asked and self._nudges < self.limits.max_nudges:
            wait = self.limits.nudge_after_secs if self._nudges == 0 else self.limits.nudge_again_secs
            if silence >= wait:
                self._nudges += 1
                self._pending = "cue"
                # Trigger proactive speak via hooks
                if self.hooks.speak:
                    self.hooks.speak("Sir?")
                return {
                    "kind": "nudge",
                    "n": 1 if self._nudges == 1 else 2,
                    "silence": _secs(silence),
                    "line": _clip(self._line, LINE_LIMIT),
                    "between": bool(self._asides),
                }
        return None