"""Windows Now Playing media detector and LRCLIB synced lyrics fetcher."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from heynova.config import get_data_dir

_LRC_LINE_RE = re.compile(r"\[(\d{2}):(\d{2})(?:\.(\d{2,3}))?\]\s*(.*)")

_PS_MEDIA_LOOP = r"""
try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
    function Await($WinRtTask, $ResultType) {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        if (-not $netTask.Wait(2000)) { throw "WinRT timeout" }
        $netTask.Result
    }
    $mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
} catch {
    exit 1
}
while ($line = [Console]::In.ReadLine()) {
    try {
        $sess = $mgr.GetCurrentSession()
        if ($null -eq $sess) {
            Write-Output '{"active":false}'
        } else {
            $props = Await ($sess.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
            $pb = $sess.GetPlaybackInfo()
            $tl = $sess.GetTimelineProperties()
            $obj = @{
                active = $true
                title = [string]$props.Title
                artist = [string]$props.Artist
                album = [string]$props.AlbumTitle
                status = [string]$pb.PlaybackStatus
                pos = [double]$tl.Position.TotalSeconds
                dur = [double]$tl.EndTime.TotalSeconds
            }
            Write-Output ($obj | ConvertTo-Json -Compress)
        }
    } catch {
        Write-Output '{"active":false}'
    }
}
"""


@dataclass
class MediaState:
    active: bool = False
    title: str = ""
    artist: str = ""
    album: str = ""
    status: str = ""
    position_s: float = 0.0
    duration_s: float = 0.0
    lyric_line: str = ""
    lyric_window: tuple[str, str, str] = ("", "", "")


class LyricsCache:
    """Fetches and caches synced LRC lyrics per song from lrclib.net."""

    def __init__(self) -> None:
        self.cache_dir = get_data_dir() / "lyrics_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._mem: dict[str, list[tuple[float, str]]] = {}
        self._inflight: set[str] = set()
        self._lock = threading.Lock()

    def _key(self, title: str, artist: str) -> str:
        raw = f"v2_{artist.strip().lower()} - {title.strip().lower()}"
        slug = re.sub(r"[^a-z0-9_-]+", "_", raw)[:60]
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
        return f"{slug}_{digest}"

    def _parse_lrc(self, lrc_text: str) -> list[tuple[float, str]]:
        lines: list[tuple[float, str]] = []
        for raw in lrc_text.splitlines():
            m = _LRC_LINE_RE.match(raw.strip())
            if not m:
                continue
            mins = int(m.group(1))
            secs = int(m.group(2))
            ms_str = m.group(3) or "0"
            frac = int(ms_str) / (1000.0 if len(ms_str) == 3 else 100.0)
            lyric = m.group(4).strip()
            if lyric:
                lines.append((mins * 60.0 + secs + frac, lyric))
        lines.sort(key=lambda x: x[0])
        return lines

    def get_line(self, title: str, artist: str, album: str, duration_s: float, pos_s: float) -> str:
        _p, curr, _n = self.get_window(title, artist, album, duration_s, pos_s)
        return curr

    def get_window(
        self, title: str, artist: str, album: str, duration_s: float, pos_s: float
    ) -> tuple[str, str, str]:
        if not title:
            return "", "", ""
        key = self._key(title, artist)
        with self._lock:
            if key not in self._mem:
                cache_file = self.cache_dir / f"{key}.json"
                if cache_file.exists():
                    try:
                        data = json.loads(cache_file.read_text(encoding="utf-8"))
                        self._mem[key] = self._parse_lrc(str(data.get("syncedLyrics", "")))
                    except Exception:
                        self._mem[key] = []
                elif key not in self._inflight:
                    self._inflight.add(key)
                    threading.Thread(
                        target=self._fetch_async,
                        args=(key, title, artist, album, duration_s),
                        daemon=True,
                    ).start()
                    return "", "", ""
            lines = list(self._mem.get(key) or ())
        if not lines:
            return "", "", ""
        idx = -1
        for i, (ts, _text) in enumerate(lines):
            if ts <= pos_s + 0.35:
                idx = i
            else:
                break
        if idx < 0:
            return "", lines[0][1], lines[1][1] if len(lines) > 1 else ""
        prev_l = lines[idx - 1][1] if idx > 0 else ""
        curr_l = lines[idx][1]
        next_l = lines[idx + 1][1] if idx + 1 < len(lines) else ""
        return prev_l, curr_l, next_l

    def _fetch_async(self, key: str, title: str, artist: str, album: str, duration_s: float) -> None:
        synced = ""
        try:
            clean_title = re.sub(
                r"\s*[\(\[](?:official|audio|video|lyrics|hd|4k|visualizer|music video).*?[\)\]]",
                "",
                title,
                flags=re.I,
            ).strip()
            clean_title = re.sub(r"\s*[-|]\s*(?:official.*|lyrics.*)$", "", clean_title, flags=re.I).strip()
            with httpx.Client(timeout=6.0) as client:
                if artist and artist != "HeyNova Stream":
                    params: dict[str, object] = {"track_name": clean_title, "artist_name": artist}
                    if album:
                        params["album_name"] = album
                    if duration_s > 5:
                        params["duration"] = int(round(duration_s))
                    r = client.get("https://lrclib.net/api/get", params=params)
                    if r.status_code == 200:
                        synced = str(r.json().get("syncedLyrics") or "")
                if not synced and clean_title:
                    q = f"{clean_title} {artist if artist != 'HeyNova Stream' else ''}".strip()
                    sr = client.get("https://lrclib.net/api/search", params={"q": q})
                    title_words = {w for w in re.findall(r"[^\W_]+", clean_title.lower()) if len(w) >= 2}
                    if sr.status_code == 200 and isinstance(sr.json(), list):
                        for item in sr.json():
                            if not isinstance(item, dict) or not item.get("syncedLyrics"):
                                continue
                            cand_name = str(item.get("trackName") or "").lower()
                            cand_words = set(re.findall(r"[^\W_]+", cand_name))
                            if title_words and not (title_words & cand_words):
                                continue
                            cand_dur = float(item.get("duration") or 0.0)
                            if duration_s > 10 and cand_dur > 10 and abs(cand_dur - duration_s) > 25.0:
                                continue
                            synced = str(item["syncedLyrics"])
                            break
            (self.cache_dir / f"{key}.json").write_text(
                json.dumps({"syncedLyrics": synced}),
                encoding="utf-8",
            )
            parsed_lrc = self._parse_lrc(synced)
            with self._lock:
                self._mem[key] = parsed_lrc
        except Exception:
            pass
        finally:
            with self._lock:
                self._inflight.discard(key)


class MediaMonitor:
    """Polls Windows GlobalSystemMediaTransportControls via a persistent PowerShell bridge."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._lyrics = LyricsCache()
        self._stopped = False
        self._next_spawn_ts = 0.0

    def _cleanup_proc_locked(self) -> None:
        if self._proc is None:
            return
        proc = self._proc
        self._proc = None
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        for pipe in (proc.stdin, proc.stdout):
            if pipe is not None:
                try:
                    pipe.close()
                except Exception:
                    pass

    def _ensure_proc(self) -> subprocess.Popen | None:
        if self._stopped or sys.platform != "win32":
            return None
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        self._cleanup_proc_locked()
        if time.monotonic() < self._next_spawn_ts:
            return None
        try:
            self._proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", _PS_MEDIA_LOOP],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            return self._proc
        except Exception:
            self._next_spawn_ts = time.monotonic() + 10.0
            return None

    def poll(self) -> MediaState:
        if sys.platform != "win32":
            return self._poll_unix()
        with self._lock:
            proc = self._ensure_proc()
            if proc is None or proc.stdin is None or proc.stdout is None:
                return MediaState(active=False)
            try:
                proc.stdin.write("poll\n")
                proc.stdin.flush()
                raw = proc.stdout.readline().strip()
                if not raw:
                    self._cleanup_proc_locked()
                    self._next_spawn_ts = time.monotonic() + 5.0
                    return MediaState(active=False)
                data = json.loads(raw)
                if not data.get("active") or not data.get("title"):
                    return MediaState(active=False)
                state = MediaState(
                    active=True,
                    title=str(data.get("title", "")),
                    artist=str(data.get("artist", "")),
                    album=str(data.get("album", "")),
                    status=str(data.get("status", "")),
                    position_s=float(data.get("pos", 0.0)),
                    duration_s=float(data.get("dur", 0.0)),
                )
                win = self._lyrics.get_window(
                    state.title, state.artist, state.album, state.duration_s, state.position_s
                )
                state.lyric_window = win
                state.lyric_line = win[1]
                return state
            except Exception:
                self._cleanup_proc_locked()
                self._next_spawn_ts = time.monotonic() + 5.0
                return MediaState(active=False)

    def get_lyrics_window(
        self, title: str, artist: str, duration_s: float, pos_s: float
    ) -> tuple[str, str, str]:
        return self._lyrics.get_window(title, artist, "", duration_s, pos_s)

    def _poll_unix(self) -> MediaState:
        try:
            if sys.platform != "darwin" and shutil.which("playerctl"):
                st = subprocess.run(["playerctl", "status"], capture_output=True, text=True, timeout=1.5).stdout.strip()
                if st.lower() in {"playing", "paused"}:
                    meta = subprocess.run(
                        ["playerctl", "metadata", "--format", "{{title}}\n{{artist}}\n{{album}}"],
                        capture_output=True,
                        text=True,
                        timeout=1.5,
                    ).stdout.splitlines()
                    title = meta[0].strip() if len(meta) > 0 else ""
                    artist = meta[1].strip() if len(meta) > 1 else ""
                    album = meta[2].strip() if len(meta) > 2 else ""
                    if title:
                        prev_l, curr_l, next_l = self.lyrics.get_window(title, artist, 0.0)
                        return MediaState(
                            active=True,
                            title=title,
                            artist=artist,
                            album=album,
                            status=st,
                            lyric_line=curr_l,
                            lyric_window=(prev_l, curr_l, next_l),
                        )
        except Exception:
            pass
        return MediaState(active=False)

    def shutdown(self) -> None:
        self._stopped = True
        with self._lock:
            self._cleanup_proc_locked()
