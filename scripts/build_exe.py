"""Build a protected, standalone HeyNova.exe (PyInstaller --onefile -OO or Nuitka native C++ binary)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from vc_runtime import (  # noqa: E402
    find_official_vc_redist_crt_dir,
    format_missing_vc_redist_error,
    validate_runtime_compatibility,
)

ROOT = SCRIPTS_DIR.parent
ASSETS = ROOT / "assets"
MODELS = ROOT / "models"
DOCS = ROOT / "docs"
DIST_OUT = ROOT / "dist" / "HeyNova"
VC_REDIST_PLUGIN = SCRIPTS_DIR / "nuitka_vc_redist_plugin.py"


def ensure_logo_ico() -> Path:
    """Convert logo.png (or assets/logo.png) into multi-res assets/logo.ico and sync assets/logo.png."""
    ASSETS.mkdir(parents=True, exist_ok=True)
    ico_path = ASSETS / "logo.ico"
    png_candidates = [ROOT / "logo.png", ASSETS / "logo.png"] + sorted(ASSETS.glob("*.png"))
    src_png = next((p for p in png_candidates if p.exists()), None)

    if src_png is not None and not (ASSETS / "logo.png").exists():
        shutil.copy2(src_png, ASSETS / "logo.png")
    if ico_path.exists() and (src_png is None or ico_path.stat().st_mtime >= src_png.stat().st_mtime):
        return ico_path

    if src_png is None:
        src_png = ASSETS / "logo.png"
        img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((16, 16, 240, 240), radius=56, fill=(10, 14, 24, 255), outline=(100, 210, 255, 255), width=8)
        d.rounded_rectangle((74, 88, 106, 168), radius=16, fill=(100, 210, 255, 255))
        d.rounded_rectangle((150, 88, 182, 168), radius=16, fill=(94, 92, 230, 255))
        img.save(src_png, format="PNG")
        print(f"Generated fallback icon at {src_png}")
    else:
        img = Image.open(src_png).convert("RGBA")

    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Created Windows icon: {ico_path}")
    return ico_path


def _build_nuitka(ico_path: Path) -> int:
    """Compile the entire Python codebase directly into native x64 C/C++ machine code via Nuitka."""
    for required_dir, label in ((ASSETS, "assets"), (DOCS, "docs")):
        if not required_dir.is_dir():
            print(f"ERROR: Required directory '{label}' not found at '{required_dir}'.", file=sys.stderr)
            return 1
    if not ico_path.is_file():
        print(f"ERROR: Application icon not found at '{ico_path}'.", file=sys.stderr)
        return 1
    if not VC_REDIST_PLUGIN.is_file():
        print(f"ERROR: Nuitka VC redist plugin not found at '{VC_REDIST_PLUGIN}'.", file=sys.stderr)
        return 1

    env = dict(os.environ)
    if os.name == "nt":
        crt_dir, searched = find_official_vc_redist_crt_dir()
        if crt_dir is None:
            print(format_missing_vc_redist_error(searched), file=sys.stderr)
            return 1
        try:
            validate_runtime_compatibility(crt_dir)
        except Exception as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        env["HEYNOVA_VC_REDIST_CRT_DIR"] = str(crt_dir)

    if DIST_OUT.exists():
        try:
            shutil.rmtree(DIST_OUT)
        except OSError as exc:
            print(f"ERROR: Could not clean '{DIST_OUT}' (close running HeyNova.exe first): {exc}", file=sys.stderr)
            return 1
    DIST_OUT.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        "--onefile",
        "--remove-output",
        "--assume-yes-for-downloads",
        "--windows-console-mode=disable",
        "--enable-plugin=pyside6",
        "--include-windows-runtime-dlls=yes",
        f"--user-plugin={VC_REDIST_PLUGIN}",
        f"--windows-icon-from-ico={ico_path}",
        f"--output-dir={DIST_OUT}",
        "--output-filename=HeyNova.exe",
        "--include-package=heynova",
        "--include-package-data=piper",
        "--include-package-data=pptx",
        "--include-package-data=tzdata",
        "--include-package-data=edge_tts",
        "--include-distribution-metadata=onnx-asr",
        f"--include-data-dir={ASSETS}=assets",
        f"--include-data-dir={DOCS}=docs",
        "--python-flag=no_docstrings",
        "--python-flag=no_asserts",
        str(ROOT / "heynova" / "app.py"),
    ]
    if MODELS.exists():
        cmd.append(f"--include-data-dir={MODELS}=models")

    print("Running Nuitka native C++ compilation (maximum protection)...")
    res = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if res.returncode == 0:
        out_exe = DIST_OUT / "HeyNova.exe"
        if not out_exe.is_file() or out_exe.stat().st_size == 0:
            print(f"ERROR: Expected Nuitka output executable missing or empty: '{out_exe}'.", file=sys.stderr)
            return 1
        print(f"\nNative build complete! Output: {out_exe} ({out_exe.stat().st_size:,} bytes)")
    return res.returncode


def _build_pyinstaller(ico_path: Path, onedir: bool = False) -> int:
    """Build a stripped, optimize=2 single-file PE executable with zero loose .py source files."""
    dist_target = ROOT / "dist" if onedir else DIST_OUT
    clean_target = DIST_OUT if onedir else DIST_OUT
    if clean_target.exists():
        try:
            shutil.rmtree(clean_target)
        except OSError as exc:
            print(f"ERROR: Could not clean '{clean_target}' (close running HeyNova.exe first): {exc}", file=sys.stderr)
            return 1
    dist_target.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir" if onedir else "--onefile",
        "--optimize",
        "2",
        "--name",
        "HeyNova",
        "--distpath",
        str(dist_target),
        "--paths",
        str(ROOT),
        "--icon",
        str(ico_path),
        "--collect-submodules",
        "heynova",
        "--add-data",
        f"{ASSETS};assets",
        "--add-data",
        f"{DOCS};docs",
    ]
    if MODELS.exists():
        cmd.extend(["--add-data", f"{MODELS};models"])

    hidden_imports = [
        "pptx",
        "openpyxl",
        "edge_tts",
        "yt_dlp",
        "piper",
        "onnx_asr",
        "huggingface_hub",
        "sounddevice",
        "PIL.ImageGrab",
        "winreg",
        "zoneinfo",
        "tzdata",
    ]
    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    for pkg_data in ("tzdata", "piper", "edge_tts", "onnx_asr"):
        cmd.extend(["--collect-data", pkg_data])
    cmd.extend(["--copy-metadata", "onnx-asr"])

    excludes = [
        "tkinter",
        "unittest",
        "test",
        "pydoc",
        "doctest",
        "faster_whisper",
        "ctranslate2",
        "torch",
        "scipy",
        "pandas",
        "matplotlib",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.Qt3DCore",
        "PySide6.QtPdf",
    ]
    for mod in excludes:
        cmd.extend(["--exclude-module", mod])

    cmd.append(str(ROOT / "heynova" / "app.py"))

    # Pass PYTHONOPTIMIZE=2 cleanly into build environment so docstrings & source hints are stripped
    env = dict(os.environ)
    env["PYTHONOPTIMIZE"] = "2"

    print("Running hardened PyInstaller single-binary build (-OO stripped)...")
    res = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if res.returncode == 0:
        # Remove loose spec file from workspace root if created
        spec = ROOT / "HeyNova.spec"
        if spec.exists():
            spec.unlink()
        out_bin = (DIST_OUT / "HeyNova.exe")
        if not out_bin.is_file() or out_bin.stat().st_size == 0:
            print(f"ERROR: Expected PyInstaller output missing or empty: '{out_bin}'.", file=sys.stderr)
            return 1
        print(f"\nProtected build complete! Output: {out_bin} ({out_bin.stat().st_size:,} bytes)")
    return res.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Build protected HeyNova executable")
    parser.add_argument("--nuitka", action="store_true", help="Compile all Python modules to native C++ via Nuitka")
    parser.add_argument("--onedir", action="store_true", help="Build directory bundle instead of single HeyNova.exe")
    args = parser.parse_args()

    ico_path = ensure_logo_ico()
    if args.nuitka:
        return _build_nuitka(ico_path)
    return _build_pyinstaller(ico_path, onedir=args.onedir)


if __name__ == "__main__":
    raise SystemExit(main())
