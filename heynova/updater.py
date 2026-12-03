"""In-app GitHub Releases auto-updater for HeyNova (checks, downloads, and launches installers)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from heynova.config import APP_VERSION, get_data_dir
from heynova.theme import apply_dialog_theme

GITHUB_REPO = "Tanjiro-77/heynova"
RELEASES_API_LATEST = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_API_LIST = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=3"
RELEASES_WEB_URL = f"https://github.com/{GITHUB_REPO}/releases"


@dataclass
class UpdateCheckResult:
    ok: bool
    has_update: bool
    current_version: str
    latest_version: str = ""
    release_name: str = ""
    release_notes: str = ""
    html_url: str = RELEASES_WEB_URL
    asset_name: str = ""
    asset_url: str = ""
    asset_size_bytes: int = 0
    error: str = ""


def parse_semver(raw: str) -> tuple[int, ...]:
    """Extract numeric version tuple from tags like 'heynova_v2.0.1', 'v2.0.0', or '2.1.0'."""
    m = re.search(r"(\d+(?:\.\d+)+)", (raw or "").strip())
    if not m:
        return (0, 0, 0)
    return tuple(int(x) for x in m.group(1).split("."))


def format_version_str(raw: str) -> str:
    tup = parse_semver(raw)
    return ".".join(str(x) for x in tup) if any(tup) else (raw or "").strip()


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    lt = parse_semver(latest)
    ct = parse_semver(current)
    max_len = max(len(lt), len(ct))
    lt_pad = lt + (0,) * (max_len - len(lt))
    ct_pad = ct + (0,) * (max_len - len(ct))
    return lt_pad > ct_pad


def pick_best_asset(assets: list[dict[str, object]]) -> dict[str, object] | None:
    """Pick the most suitable release asset for this OS and install privilege."""
    if not assets:
        return None
    names_to_asset = {str(a.get("name") or "").lower(): a for a in assets if a.get("browser_download_url")}
    if sys.platform == "win32":
        # Prefer standard Setup -> User Setup -> Lite Setup -> Portable ZIP
        is_user_install = str(Path(sys.executable)).lower().find("appdata\\local") >= 0
        priority = (
            ["user-setup", "setup", "lite-setup", "portable"]
            if is_user_install
            else ["setup", "user-setup", "lite-setup", "portable"]
        )
        for key in priority:
            for lname, asset in names_to_asset.items():
                if key in lname and (lname.endswith(".exe") or (key == "portable" and lname.endswith(".zip"))):
                    if key == "setup" and ("user-setup" in lname or "lite-setup" in lname):
                        continue
                    return asset
        for lname, asset in names_to_asset.items():
            if lname.endswith(".exe"):
                return asset
    elif sys.platform == "darwin":
        for lname, asset in names_to_asset.items():
            if lname.endswith(".dmg"):
                return asset
    else:
        for ext in (".appimage", ".deb", ".tar.gz"):
            for lname, asset in names_to_asset.items():
                if lname.endswith(ext):
                    return asset
    return next(iter(names_to_asset.values()), None)


def check_for_updates(timeout_s: float = 8.0) -> UpdateCheckResult:
    """Query GitHub Releases for a newer HeyNova release."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"HeyNova/{APP_VERSION}"}
    try:
        with httpx.Client(timeout=timeout_s, follow_redirects=True) as client:
            r = client.get(RELEASES_API_LATEST, headers=headers)
            data = None
            if r.status_code == 200:
                data = r.json()
            elif r.status_code == 404:
                r2 = client.get(RELEASES_API_LIST, headers=headers)
                if r2.status_code == 200:
                    arr = r2.json()
                    if isinstance(arr, list) and arr:
                        data = arr[0]
            if not isinstance(data, dict):
                return UpdateCheckResult(
                    ok=False,
                    has_update=False,
                    current_version=APP_VERSION,
                    error=f"GitHub Releases returned HTTP {r.status_code}.",
                )

            tag = str(data.get("tag_name") or data.get("name") or "")
            latest_ver = format_version_str(tag)
            newer = is_newer_version(latest_ver, APP_VERSION)
            best = pick_best_asset(list(data.get("assets") or []))
            return UpdateCheckResult(
                ok=True,
                has_update=newer,
                current_version=APP_VERSION,
                latest_version=latest_ver,
                release_name=str(data.get("name") or f"HeyNova v{latest_ver}"),
                release_notes=str(data.get("body") or "Bug fixes and performance improvements."),
                html_url=str(data.get("html_url") or RELEASES_WEB_URL),
                asset_name=str(best.get("name") or "") if best else "",
                asset_url=str(best.get("browser_download_url") or "") if best else "",
                asset_size_bytes=int(best.get("size") or 0) if best else 0,
            )
    except Exception as exc:
        return UpdateCheckResult(
            ok=False,
            has_update=False,
            current_version=APP_VERSION,
            error=str(exc),
        )


def download_update_asset(
    url: str,
    filename: str,
    on_progress: Callable[[int], None] | None = None,
    cancel_ev: threading.Event | None = None,
    dest_dir: Path | None = None,
) -> Path:
    """Download a release installer/archive cleanly into %LOCALAPPDATA%\\HeyNova\\updates."""
    out_dir = dest_dir if dest_dir is not None else (get_data_dir() / "updates")
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", filename or "HeyNova-Update.exe")
    dest = out_dir / safe_name
    tmp = out_dir / f"{safe_name}.part"

    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        with client.stream("GET", url, headers={"User-Agent": f"HeyNova/{APP_VERSION}"}) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            done = 0
            with tmp.open("wb") as fh:
                for chunk in r.iter_bytes(chunk_size=65536):
                    if cancel_ev is not None and cancel_ev.is_set():
                        raise InterruptedError("Download cancelled.")
                    fh.write(chunk)
                    done += len(chunk)
                    if on_progress is not None and total > 0:
                        on_progress(min(99, int(done * 100 / total)))
    tmp.replace(dest)
    if on_progress is not None:
        on_progress(100)
    return dest


def launch_downloaded_installer(file_path: Path) -> dict[str, object]:
    """Launch downloaded installer (.exe/.dmg/.AppImage) or reveal archive in Explorer."""
    if not file_path.exists():
        return {"ok": False, "error": f"Installer not found: {file_path}"}
    try:
        if sys.platform == "win32":
            if file_path.suffix.lower() == ".exe":
                subprocess.Popen([str(file_path)], close_fds=True)
            else:
                os.startfile(str(file_path.parent))  # noqa: S606
            return {"ok": True, "launched": str(file_path)}
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(file_path)])
            return {"ok": True, "launched": str(file_path)}
        subprocess.Popen(["xdg-open", str(file_path.parent)])
        return {"ok": True, "launched": str(file_path)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class UpdateDialog(QDialog):
    """Liquid-Glass Update Available & 1-Click Installer Downloader Dialog."""

    _progress_sig = Signal(int)
    _done_sig = Signal(bool, str)

    def __init__(self, result: UpdateCheckResult, parent=None) -> None:
        super().__init__(parent)
        self.result = result
        self._cancel_ev = threading.Event()
        self.setWindowTitle(f"HeyNova Software Update — v{result.latest_version or APP_VERSION}")
        self.resize(560, 440)
        apply_dialog_theme(self)

        self._progress_sig.connect(self._on_progress)
        self._done_sig.connect(self._on_download_done)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        hdr = QLabel(
            f"HeyNova v{result.latest_version} is available!"
            if result.has_update
            else f"You're on the latest HeyNova (v{result.current_version})"
        )
        hdr.setObjectName("HeaderTitle")
        sub = QLabel(
            f"Installed: v{result.current_version}  →  Latest: v{result.latest_version}"
            + (f"  •  {result.asset_name}" if result.asset_name else "")
        )
        sub.setObjectName("HeaderSub")
        root.addWidget(hdr)
        root.addWidget(sub)

        card = QFrame()
        card.setObjectName("CardPanel")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(8)
        cl.addWidget(QLabel("<b>Release Notes</b>"))
        self.notes_box = QTextEdit()
        self.notes_box.setReadOnly(True)
        pal = self.notes_box.palette()
        pal.setColor(QPalette.ColorRole.Base, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.Window, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#F1F5F9"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#F1F5F9"))
        pal.setColor(QPalette.ColorRole.Link, QColor("#22E8FF"))
        self.notes_box.setPalette(pal)
        self.notes_box.viewport().setPalette(pal)
        self.notes_box.setStyleSheet(
            "QTextEdit { background: #0F172A; color: #F1F5F9; "
            "border: 1px solid rgba(255,255,255,0.12); border-radius: 10px; "
            "padding: 10px; font-size: 13px; selection-background-color: #0284C7; }"
        )
        self.notes_box.document().setDefaultStyleSheet(
            "body, p, li, ul, ol, h1, h2, h3, h4, strong, em { color: #F1F5F9; } "
            "h1, h2, h3 { color: #38BDF8; margin-top: 8px; margin-bottom: 4px; } "
            "code, pre { background-color: #1E293B; color: #38BDF8; padding: 1px 4px; } "
            "a { color: #22E8FF; text-decoration: none; }"
        )
        self.notes_box.setMarkdown(result.release_notes or "No release notes.")
        cl.addWidget(self.notes_box, stretch=1)
        root.addWidget(card, stretch=1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("MutedLabel")
        root.addWidget(self.status_lbl)

        row = QHBoxLayout()
        web_btn = QPushButton("Open GitHub Release ↗")
        web_btn.setObjectName("SoftBtn")
        web_btn.clicked.connect(lambda: webbrowser.open(self.result.html_url or RELEASES_WEB_URL))
        row.addWidget(web_btn)
        row.addStretch(1)

        self.later_btn = QPushButton("Later" if result.has_update else "Close")
        self.later_btn.clicked.connect(self.reject)
        row.addWidget(self.later_btn)

        self.install_btn = QPushButton("Download && Install Update")
        self.install_btn.setObjectName("PrimaryBtn")
        self.install_btn.setVisible(bool(result.has_update and result.asset_url))
        self.install_btn.clicked.connect(self._start_download)
        row.addWidget(self.install_btn)
        root.addLayout(row)

    def _start_download(self) -> None:
        self.install_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        mb = f" ({self.result.asset_size_bytes / (1024*1024):.1f} MB)" if self.result.asset_size_bytes else ""
        self.status_lbl.setText(f"Downloading {self.result.asset_name}{mb}...")

        def _worker() -> None:
            try:
                path = download_update_asset(
                    self.result.asset_url,
                    self.result.asset_name or "HeyNova-Update.exe",
                    on_progress=lambda pct: self._progress_sig.emit(pct),
                    cancel_ev=self._cancel_ev,
                )
                self._done_sig.emit(True, str(path))
            except Exception as exc:
                self._done_sig.emit(False, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_progress(self, pct: int) -> None:
        self.progress.setValue(pct)

    def _on_download_done(self, ok: bool, msg: str) -> None:
        if not ok:
            self.install_btn.setEnabled(True)
            self.status_lbl.setText(f"Download failed: {msg}")
            return
        self.status_lbl.setText(f"Launching installer: {Path(msg).name}...")
        res = launch_downloaded_installer(Path(msg))
        if res.get("ok"):
            self.accept()
        else:
            self.install_btn.setEnabled(True)
            self.status_lbl.setText(f"Launch failed: {res.get('error')}")

    def done(self, result: int) -> None:
        self._cancel_ev.set()
        super().done(result)
