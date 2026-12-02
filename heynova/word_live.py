"""Real-time Word / text typer synchronized word-by-word with Nova's spoken voice."""

from __future__ import annotations

import base64
import ctypes
import subprocess
import threading
import time
from ctypes import wintypes

_PS_WORD_BRIDGE = r"""
$ErrorActionPreference = 'Stop'
$word = $null
try {
    $word = [Runtime.InteropServices.Marshal]::GetActiveObject("Word.Application")
} catch {
    try {
        $word = New-Object -ComObject Word.Application
    } catch {
        Write-Output "ERR_NO_WORD"
        exit 1
    }
}
$word.Visible = $true
if ($word.Documents.Count -eq 0) {
    $word.Documents.Add() | Out-Null
}
try { $word.Activate() } catch {}
Write-Output "READY"
while ($null -ne ($line = [Console]::In.ReadLine())) {
    if ($line -eq "__EXIT__") { break }
    if (-not $line) { continue }
    try {
        $bytes = [Convert]::FromBase64String($line)
        $chunk = [Text.Encoding]::UTF8.GetString($bytes)
        $word.Selection.TypeText($chunk)
    } catch {
        break
    }
}
"""

_KEYEVENTF_UNICODE = 0x0004
_KEYEVENTF_KEYUP = 0x0002
_INPUT_KEYBOARD = 1


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


def _send_unicode_text(text: str) -> None:
    """Type Unicode characters into the foreground fallback editor using Win32 SendInput."""
    user32 = ctypes.windll.user32
    for ch in text:
        if ch == "\n":
            vk_ret = 0x0D
            inputs = (_INPUT * 2)(
                _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk_ret, wScan=0, dwFlags=0, time=0, dwExtraInfo=0))),
                _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk_ret, wScan=0, dwFlags=_KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))),
            )
            user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))
            continue
        code = ord(ch)
        if code > 0xFFFF:
            continue
        inputs = (_INPUT * 2)(
            _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=_KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))),
            _INPUT(type=_INPUT_KEYBOARD, union=_INPUT_UNION(ki=_KEYBDINPUT(wVk=0, wScan=code, dwFlags=_KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, time=0, dwExtraInfo=0))),
        )
        user32.SendInput(2, ctypes.byref(inputs), ctypes.sizeof(_INPUT))


class WordLiveSession:
    """Keeps either a Microsoft Word COM bridge or a fallback editor ready for live synced typing."""

    def __init__(self, proc: subprocess.Popen | None = None, fallback_mode: bool = False) -> None:
        self.proc = proc
        self.fallback_mode = fallback_mode
        self._lock = threading.Lock()
        self._closed = False

    def write_chunk(self, chunk: str) -> None:
        with self._lock:
            if self._closed or not chunk:
                return
            if not self.fallback_mode and self.proc is not None and self.proc.stdin is not None:
                try:
                    # Word Selection.TypeText uses \r for paragraph breaks
                    word_chunk = chunk.replace("\r\n", "\n").replace("\n", "\r")
                    b64 = base64.b64encode(word_chunk.encode("utf-8")).decode("ascii")
                    self.proc.stdin.write(b64 + "\n")
                    self.proc.stdin.flush()
                    return
                except Exception:
                    self.fallback_mode = True
            _send_unicode_text(chunk)

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self.proc is not None:
                try:
                    if self.proc.stdin is not None:
                        self.proc.stdin.write("__EXIT__\n")
                        self.proc.stdin.flush()
                except Exception:
                    pass
                try:
                    self.proc.wait(timeout=2.0)
                except Exception:
                    try:
                        self.proc.terminate()
                        self.proc.wait(timeout=1.0)
                    except Exception:
                        pass
                finally:
                    for pipe in (self.proc.stdin, self.proc.stdout):
                        if pipe is not None:
                            try:
                                pipe.close()
                            except Exception:
                                pass


def prepare_word_session() -> WordLiveSession:
    """Open/focus Microsoft Word via COM (or launch WordPad/Notepad fallback) ready to type."""
    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-STA", "-Command", _PS_WORD_BRIDGE],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        line_box = {"line": ""}
        if proc.stdout is not None:
            def _read_ready() -> None:
                try:
                    line_box["line"] = proc.stdout.readline().strip() if proc.stdout else ""
                except Exception:
                    pass

            rt = threading.Thread(target=_read_ready, daemon=True)
            rt.start()
            rt.join(timeout=6.0)
        if line_box["line"] == "READY":
            return WordLiveSession(proc=proc, fallback_mode=False)
        try:
            proc.kill()
            proc.wait(timeout=1.0)
        except Exception:
            pass
        for pipe in (proc.stdin, proc.stdout):
            if pipe is not None:
                try:
                    pipe.close()
                except Exception:
                    pass
    except Exception:
        pass

    # Clean fallback if Microsoft Office Word is not installed on this PC
    for exe in ("wordpad.exe", "notepad.exe"):
        try:
            subprocess.Popen([exe])
            time.sleep(0.9)
            return WordLiveSession(proc=None, fallback_mode=True)
        except Exception:
            continue
    return WordLiveSession(proc=None, fallback_mode=True)


def _tokenize_for_typing(text: str) -> list[str]:
    """Split English/Hindi into words and split unspaced CJK/Japanese text into smooth short chunks."""
    out: list[str] = []
    for raw_tok in text.replace("\n", " \n ").split(" "):
        if raw_tok == "":
            continue
        if raw_tok == "\n":
            out.append("\n")
            continue
        has_cjk = any(0x3040 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF for c in raw_tok)
        if has_cjk and len(raw_tok) > 3:
            for i in range(0, len(raw_tok), 2):
                out.append(raw_tok[i : i + 2])
        else:
            out.append(raw_tok)
    return out


def stream_text_synced(
    session: WordLiveSession,
    text: str,
    duration_s: float,
    stop_ev: threading.Event | None = None,
) -> None:
    """Type text word-by-word (or CJK chunk-by-chunk) in sync with spoken duration_s."""

    def _worker() -> None:
        from heynova.live_visuals import clear_visual_state, emit_visual_event

        target_label = "Notepad / Editor" if session.fallback_mode else "Microsoft Word"
        emit_visual_event(
            "word_start",
            title=f"Live Typing ({target_label})",
            filename=target_label,
            status="typing",
            doing=f"Typing live into {target_label}...",
            not_doing="Not clicking or touching other windows",
        )
        try:
            tokens = _tokenize_for_typing(text)
            if not tokens:
                return
            # Leave slight margin so the final word lands cleanly right with the final syllable
            usable_s = max(0.4, float(duration_s) * 0.93)
            weights = [
                len(tok) + (2.5 if tok.endswith((".", "!", "?", "।", "。", "！", "？")) else (1.2 if tok.endswith((",", ";", ":", "、")) else 0.0))
                for tok in tokens
            ]
            total_w = max(1.0, sum(weights))
            for idx, tok in enumerate(tokens):
                if stop_ev is not None and stop_ev.is_set():
                    clear_visual_state("Stopped typing in Word", "Aborted remaining words", status="blocked")
                    break
                cur_cjk = any(0x3040 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF for c in tok)
                nxt = tokens[idx + 1] if idx + 1 < len(tokens) else ""
                nxt_cjk = any(0x3040 <= ord(c) <= 0x9FFF or 0xAC00 <= ord(c) <= 0xD7AF for c in nxt)
                no_space = tok == "\n" or idx == len(tokens) - 1 or nxt == "\n" or (cur_cjk and nxt_cjk)
                out = "\n" if tok == "\n" else (tok if no_space else f"{tok} ")
                session.write_chunk(out)
                emit_visual_event(
                    "word_chunk",
                    block_kind="body",
                    text=out,
                    new_block=(idx == 0),
                    status="typing",
                    doing=f"Typing in {target_label}: {tok[:24]}",
                    not_doing="Not submitting or leaving document",
                )
                delay = (weights[idx] / total_w) * usable_s
                time.sleep(max(0.03, min(0.65, delay)))
            if stop_ev is None or not stop_ev.is_set():
                session.write_chunk("\n")
                emit_visual_event(
                    "word_done",
                    filename=target_label,
                    status="idle",
                    doing=f"Finished typing in {target_label}",
                    not_doing="Not typing anymore — control is yours",
                )
                clear_visual_state(f"Finished typing in {target_label}", "Not typing anymore")
        finally:
            session.close()

    threading.Thread(target=_worker, daemon=True).start()
