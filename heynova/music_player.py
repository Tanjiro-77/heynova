"""Headless in-app music player (local Music folder + yt-dlp -> QtMultimedia) with queue & next/prev."""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from heynova.observability import audio_log


class InAppMusicPlayer(QObject):
    """Streams audio directly inside HeyNova via QMediaPlayer with instant start, queue, prev/next."""

    _play_url_signal = Signal(str, str)
    _pause_signal = Signal()
    _stop_signal = Signal()
    _volume_signal = Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self._audio = QAudioOutput()
        self._audio.setVolume(0.75)
        self._player = QMediaPlayer()
        self._player.setAudioOutput(self._audio)
        self.current_title: str = ""
        self._last_query: str = ""
        self._queue: list[tuple[str, str]] = []  # (url_or_path, title)
        self._q_idx: int = -1
        self._play_gen: int = 0
        self._fetching: bool = False
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._cached_active = False
        self._cached_title = ""
        self._cached_pos_ms = 0
        self._cached_dur_ms = 0

        self._play_url_signal.connect(self._on_play_url)
        self._pause_signal.connect(self._on_toggle_pause)
        self._stop_signal.connect(self._on_stop)
        self._volume_signal.connect(self._on_set_volume)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.playbackStateChanged.connect(self._on_state_changed)
        self._player.positionChanged.connect(self._on_pos_changed)
        self._player.durationChanged.connect(self._on_dur_changed)
        self._player.errorOccurred.connect(self._on_error)

    def _on_state_changed(self, state) -> None:
        with self._state_lock:
            self._cached_active = state in (
                QMediaPlayer.PlaybackState.PlayingState,
                QMediaPlayer.PlaybackState.PausedState,
            )

    def _on_pos_changed(self, pos: int) -> None:
        with self._state_lock:
            self._cached_pos_ms = max(0, int(pos))

    def _on_dur_changed(self, dur: int) -> None:
        with self._state_lock:
            self._cached_dur_ms = max(0, int(dur))

    def _on_error(self, _err, err_str: str) -> None:
        audio_log().warning("[HeyNova Music] Playback error: %s", err_str)
        self.current_title = ""
        with self._state_lock:
            self._cached_active = False
            self._cached_title = ""

    def _on_media_status(self, status) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.play_next()

    def _on_play_url(self, url_or_path: str, title: str) -> None:
        self._player.stop()
        self.current_title = title
        with self._state_lock:
            self._cached_title = title
            self._cached_active = True
            self._cached_pos_ms = 0
        if url_or_path.startswith(("http://", "https://")):
            self._player.setSource(QUrl(url_or_path))
        else:
            self._player.setSource(QUrl.fromLocalFile(url_or_path))
        self._player.play()

    def _on_toggle_pause(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        elif self._player.playbackState() == QMediaPlayer.PlaybackState.PausedState:
            self._player.play()

    def _on_stop(self) -> None:
        self._player.stop()
        self._player.setSource(QUrl())
        self.current_title = ""
        with self._state_lock:
            self._cached_active = False
            self._cached_title = ""
            self._cached_pos_ms = 0
            self._cached_dur_ms = 0

    def _on_set_volume(self, frac: float) -> None:
        self._audio.setVolume(max(0.0, min(1.0, float(frac))))

    def get_snapshot(self) -> tuple[bool, str, float, float]:
        """Thread-safe snapshot: (is_active, title, position_s, duration_s)."""
        with self._state_lock:
            return (
                self._cached_active,
                self._cached_title,
                max(0.0, self._cached_pos_ms / 1000.0),
                max(0.0, self._cached_dur_ms / 1000.0),
            )

    def is_active(self) -> bool:
        with self._state_lock:
            return self._cached_active

    def toggle_pause(self) -> None:
        self._pause_signal.emit()

    def stop(self) -> None:
        with self._lock:
            self._play_gen += 1
        self._stop_signal.emit()

    def shutdown(self) -> None:
        self.stop()
        try:
            self._player.setAudioOutput(None)
        except Exception:
            pass

    def position_s(self) -> float:
        with self._state_lock:
            return max(0.0, self._cached_pos_ms / 1000.0)

    def duration_s(self) -> float:
        with self._state_lock:
            return max(0.0, self._cached_dur_ms / 1000.0)

    def set_volume_fraction(self, frac: float) -> None:
        self._volume_signal.emit(max(0.0, min(1.0, float(frac))))

    def play_next(self) -> bool:
        with self._lock:
            if self._q_idx + 1 < len(self._queue):
                self._q_idx += 1
                url, title = self._queue[self._q_idx]
                self._play_url_signal.emit(url, title)
                return True
            if self._last_query and not self._fetching:
                self._fetching = True
                q = self._last_query
                gen = self._play_gen
            else:
                return False
        threading.Thread(
            target=self._fetch_related_and_play,
            args=(q, gen),
            daemon=True,
        ).start()
        return True

    def play_prev(self) -> bool:
        with self._lock:
            if self._q_idx > 0:
                self._q_idx -= 1
                url, title = self._queue[self._q_idx]
                self._play_url_signal.emit(url, title)
                return True
        return False

    def _fetch_related_and_play(self, base_query: str, gen: int) -> None:
        try:
            import yt_dlp
        except ImportError:
            with self._lock:
                self._fetching = False
            return
        ydl_opts = {
            "format": "bestaudio[ext=m4a]/bestaudio[protocol^=http]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"ytsearch5:{base_query}", download=False)
                entries = (info.get("entries") if isinstance(info, dict) else None) or []
                with self._lock:
                    if gen != self._play_gen:
                        return
                    known = {t for _u, t in self._queue}
                    added = False
                    for entry in entries:
                        if not isinstance(entry, dict) or not entry.get("url"):
                            continue
                        title = str(entry.get("title") or "").strip()
                        url = str(entry["url"])
                        if title and title not in known:
                            self._queue.append((url, title))
                            known.add(title)
                            added = True
                    if added and self._q_idx + 1 < len(self._queue):
                        self._q_idx += 1
                        url, title = self._queue[self._q_idx]
                        self._play_url_signal.emit(url, title)
        except Exception:
            pass
        finally:
            with self._lock:
                self._fetching = False

    def play_query(self, query: str) -> tuple[bool, str]:
        """Find local tracks or extract YouTube audio stream via yt-dlp and play without Chrome."""
        clean = re.sub(r"\s+(?:on|in)\s+(?:spotify|youtube)$", "", query.strip(), flags=re.I).strip()
        generic_music = clean.lower() in {"", "music", "some music", "song", "songs", "a song", "anything"}

        # 1. Check local ~/Music folder first
        music_dir = Path.home() / "Music"
        if music_dir.exists():
            low_q = clean.lower()
            audio_exts = {".mp3", ".wav", ".m4a", ".flac", ".ogg"}
            local_hits: list[tuple[str, str]] = []
            try:
                for dirpath, _dirnames, filenames in os.walk(music_dir):
                    for fn in filenames:
                        fp = Path(dirpath) / fn
                        if fp.suffix.lower() in audio_exts and (generic_music or low_q in fp.stem.lower()):
                            local_hits.append((str(fp), fp.stem))
            except OSError:
                pass
            if local_hits:
                with self._lock:
                    self._play_gen += 1
                    self._queue = local_hits
                    self._q_idx = 0
                    self._last_query = clean or "music"
                url, title = local_hits[0]
                self._play_url_signal.emit(url, title)
                return True, f"Playing {title}."

        search_q = "trending chill hits audio" if generic_music else clean
        with self._lock:
            self._play_gen += 1
            cur_gen = self._play_gen
            self._last_query = search_q

        # 2. Stream audio directly with yt-dlp (no browser window!)
        try:
            import yt_dlp
        except ImportError:
            return False, "Install yt-dlp first (pip install yt-dlp) so I can play music."

        ydl_opts = {
            "format": "bestaudio[ext=m4a]/bestaudio[protocol^=http]/bestaudio/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "default_search": "ytsearch1",
            "skip_download": True,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"ytsearch1:{search_q}", download=False)
                entries = info.get("entries") if isinstance(info, dict) else None
                entry = next(iter(entries), info) if entries is not None else info
                if not isinstance(entry, dict) or not entry.get("url"):
                    return False, f"Could not find an audio stream for {search_q}."
                title = str(entry.get("title") or search_q)
                stream_url = str(entry["url"])
                with self._lock:
                    if cur_gen != self._play_gen:
                        return False, "Playback superseded."
                    self._queue = [(stream_url, title)]
                    self._q_idx = 0
                self._play_url_signal.emit(stream_url, title)
                return True, f"Playing {title}."
        except Exception as exc:
            return False, f"Music playback error: {exc}"
