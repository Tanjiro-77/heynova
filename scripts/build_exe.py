"""Build a protected, fast-launch HeyNova distribution (PyInstaller --onedir -OO or Nuitka native C++)."""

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


def _build_nuitka(ico_path: Path, onefile: bool = False) -> int:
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
    stage_dir = DIST_OUT if onefile else (ROOT / "dist" / "_nuitka_stage")
    if not onefile and stage_dir.exists():
        shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        "--onefile" if onefile else "--standalone",
        "--remove-output",
        "--assume-yes-for-downloads",
        "--low-memory",
        "--jobs=2",
        "--windows-console-mode=disable",
        "--enable-plugin=pyside6",
        "--include-windows-runtime-dlls=yes",
        f"--user-plugin={VC_REDIST_PLUGIN}",
        f"--windows-icon-from-ico={ico_path}",
        f"--output-dir={stage_dir}",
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
        if not onefile:
            app_dist = stage_dir / "app.dist"
            if app_dist.is_dir():
                shutil.move(str(app_dist), str(DIST_OUT))
            shutil.rmtree(stage_dir, ignore_errors=True)
        out_exe = DIST_OUT / "HeyNova.exe"
        if not out_exe.is_file() or out_exe.stat().st_size == 0:
            print(f"ERROR: Expected Nuitka output executable missing or empty: '{out_exe}'.", file=sys.stderr)
            return 1
        print(f"\nNative build complete! Output: {out_exe} ({out_exe.stat().st_size:,} bytes)")
    return res.returncode


def _build_pyinstaller(
    ico_path: Path,
    onedir: bool = True,
    lite: bool = False,
    portable: bool = False,
) -> int:
    """Build a stripped, optimize=2 distribution (default --onedir multi-file folder)."""
    is_win = sys.platform == "win32"
    is_mac = sys.platform == "darwin"
    data_sep = ";" if is_win else ":"

    if lite:
        final_dir = ROOT / "dist" / "HeyNova-Lite"
        dist_target = (ROOT / "dist" / "_lite_stage") if onedir else final_dir
    else:
        final_dir = DIST_OUT
        dist_target = (ROOT / "dist") if (onedir and not is_mac) else DIST_OUT

    if final_dir.exists():
        try:
            shutil.rmtree(final_dir)
        except OSError as exc:
            print(f"ERROR: Could not clean '{final_dir}' (close running HeyNova first): {exc}", file=sys.stderr)
            return 1
    if dist_target != final_dir and dist_target != (ROOT / "dist") and dist_target.exists():
        shutil.rmtree(dist_target, ignore_errors=True)
    dist_target.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir" if (onedir or is_mac) else "--onefile",
        "--optimize",
        "2",
        "--name",
        "HeyNova",
        "--distpath",
        str(dist_target),
        "--paths",
        str(ROOT),
        "--collect-submodules",
        "heynova",
        "--add-data",
        f"{ASSETS}{data_sep}assets",
        "--add-data",
        f"{DOCS}{data_sep}docs",
    ]
    if onedir and not is_mac:
        # Place DLLs, packages, and assets directly inside the app folder (just like heynixi)
        cmd.extend(["--contents-directory", "."])
    if is_win:
        cmd.extend(["--icon", str(ico_path)])
    elif is_mac and (ASSETS / "logo.png").exists():
        cmd.extend(["--osx-bundle-identifier", "com.arnavkhari.heynova"])

    if not lite and MODELS.exists():
        cmd.extend(["--add-data", f"{MODELS}{data_sep}models"])

    hidden_imports = [
        "pptx",
        "openpyxl",
        "edge_tts",
        "yt_dlp",
        "httpx",
        "sounddevice",
        "PIL.ImageGrab",
        "zoneinfo",
        "tzdata",
    ]
    if is_win:
        hidden_imports.append("winreg")
    if not lite:
        hidden_imports.extend(["piper", "onnx_asr", "huggingface_hub"])

    for hi in hidden_imports:
        cmd.extend(["--hidden-import", hi])

    pkg_data_list = ["tzdata", "edge_tts"]
    if not lite:
        pkg_data_list.extend(["piper", "onnx_asr"])
    for pkg_data in pkg_data_list:
        cmd.extend(["--collect-data", pkg_data])
    if not lite:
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
    if lite:
        excludes.extend(["onnxruntime", "onnx_asr", "piper", "huggingface_hub", "hf_xet"])
    for mod in excludes:
        cmd.extend(["--exclude-module", mod])

    cmd.append(str(ROOT / "heynova" / "app.py"))

    env = dict(os.environ)
    env["PYTHONOPTIMIZE"] = "2"

    label = "Lite" if lite else "Standard"
    print(f"Running hardened PyInstaller build ({label}, -OO stripped)...")
    res = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if res.returncode != 0:
        return res.returncode

    spec = ROOT / "HeyNova.spec"
    if spec.exists():
        spec.unlink()

    if lite and onedir and not is_mac:
        staged_folder = dist_target / "HeyNova"
        if staged_folder.is_dir():
            shutil.move(str(staged_folder), str(final_dir))
        shutil.rmtree(dist_target, ignore_errors=True)

    if is_mac:
        out_bin = dist_target / "HeyNova.app"
    elif is_win:
        out_bin = (final_dir / "HeyNova.exe") if onedir else (final_dir / "HeyNova.exe")
    else:
        out_bin = (final_dir / "HeyNova") if onedir else (final_dir / "HeyNova")

    if not out_bin.exists():
        print(f"ERROR: Expected PyInstaller output missing: '{out_bin}'.", file=sys.stderr)
        return 1

    if portable and is_win:
        import zipfile

        rel_dir = ROOT / "dist" / "releases"
        rel_dir.mkdir(parents=True, exist_ok=True)
        zip_name = "HeyNova-2.0.0-Win64-Lite-Portable.zip" if lite else "HeyNova-2.0.0-Win64-Portable.zip"
        zip_path = rel_dir / zip_name
        bundle_dir = final_dir if onedir else out_bin.parent
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if onedir:
                for file_path in sorted(bundle_dir.rglob("*")):
                    if file_path.is_file():
                        rel_arc = file_path.relative_to(bundle_dir).as_posix()
                        zf.write(file_path, arcname=f"HeyNova/{rel_arc}")
            else:
                zf.write(out_bin, arcname="HeyNova/HeyNova.exe")
            zf.writestr(
                "HeyNova/README-PORTABLE.txt",
                "HeyNova Portable Edition\n\nDouble-click HeyNova.exe inside this folder to launch directly without installing.\n"
                "Your preferences and local memories are stored safely in %LOCALAPPDATA%\\HeyNova.\n",
            )
        print(f"Portable ZIP created: {zip_path} ({zip_path.stat().st_size:,} bytes)")

    print(f"\nBuild complete! Output: {out_bin}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build protected HeyNova distribution")
    parser.add_argument("--nuitka", action="store_true", help="Compile all Python modules to native C++ via Nuitka")
    parser.add_argument("--onedir", action="store_true", help="Build directory bundle (default)")
    parser.add_argument("--onefile", action="store_true", help="Force single-file packed binary instead of --onedir")
    parser.add_argument("--lite", action="store_true", help="Build lightweight edition without heavy local ONNX models")
    parser.add_argument("--portable", action="store_true", help="Also package a Portable ZIP archive (Windows)")
    args = parser.parse_args()

    use_onedir = not args.onefile
    ico_path = ensure_logo_ico()
    if args.nuitka:
        return _build_nuitka(ico_path, onefile=args.onefile)
    return _build_pyinstaller(ico_path, onedir=use_onedir, lite=args.lite, portable=args.portable)


if __name__ == "__main__":
    raise SystemExit(main())
