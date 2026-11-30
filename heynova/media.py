"""Windows Now Playing media detector and LRCLIB synced lyrics fetcher."""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from heynova.config import get_data_dir

_LRC_LINE_RE = re.compile(r"\[(\d{2}):(\d{2})(?:\.(\d{2,3}))?\]\s*(.*)")

_PS_MEDIA_LOOP = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$mgr = Await ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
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
        self._client = httpx.Client(timeout=6.0)
        self._inflight: set[str] = set()

    def _key(self, title: str, artist: str) -> str:
        raw = f"v2_{artist.strip().lower()} - {title.strip().lower()}"
        return re.sub(r"[^a-z0-9_-]+", "_", raw)[:100]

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

        lines = self._mem.get(key) or []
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
            if artist and artist != "HeyNova Stream":
                params: dict[str, object] = {"track_name": clean_title, "artist_name": artist}
                if album:
                    params["album_name"] = album
                if duration_s > 5:
                    params["duration"] = int(round(duration_s))
                r = self._client.get("https://lrclib.net/api/get", params=params)
                if r.status_code == 200:
                    synced = str(r.json().get("syncedLyrics") or "")
            if not synced and clean_title:
                q = f"{clean_title} {artist if artist != 'HeyNova Stream' else ''}".strip()
                sr = self._client.get("https://lrclib.net/api/search", params={"q": q})
                title_words = {w for w in re.findall(r"[a-z0-9]+", clean_title.lower()) if len(w) >= 3}
                if sr.status_code == 200 and isinstance(sr.json(), list):
                    for item in sr.json():
                        if not isinstance(item, dict) or not item.get("syncedLyrics"):
                            continue
                        cand_name = str(item.get("trackName") or "").lower()
                        cand_words = set(re.findall(r"[a-z0-9]+", cand_name))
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
            self._mem[key] = self._parse_lrc(synced)
        except Exception:
            self._mem[key] = []
        finally:
            self._inflight.discard(key)


class MediaMonitor:
    """Polls Windows GlobalSystemMediaTransportControls via a persistent PowerShell bridge."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._lyrics = LyricsCache()

    def _ensure_proc(self) -> subprocess.Popen | None:
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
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
            return None

    def poll(self) -> MediaState:
        with self._lock:
            proc = self._ensure_proc()
            if proc is None or proc.stdin is None or proc.stdout is None:
                return MediaState(active=False)
            try:
                proc.stdin.write("poll\n")
                proc.stdin.flush()
                raw = proc.stdout.readline().strip()
                if not raw:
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
                return MediaState(active=False)

    def get_lyrics_window(
        self, title: str, artist: str, duration_s: float, pos_s: float
    ) -> tuple[str, str, str]:
        return self._lyrics.get_window(title, artist, "", duration_s, pos_s)

    def shutdown(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
