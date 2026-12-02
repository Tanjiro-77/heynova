"""Ultra-suite tools for HeyNova: Word (.docx), PDF (.pdf), ZIP, Image tools, Git/Ports, Organizer, Crypto & Dictionary."""

from __future__ import annotations

import base64
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
from PIL import Image

from heynova.pc_tools import resolve_user_path
from heynova.win_target import _get_clipboard_text, _set_clipboard_text

_HTTP = httpx.Client(timeout=7.0, headers={"User-Agent": "HeyNova/1.0"})


def _unique_dest(folder: str, stem: str, ext: str) -> Path:
    base = resolve_user_path(folder)
    base.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip(" ._") or "HeyNova_File"
    cand = base / f"{safe}{ext}"
    idx = 2
    while cand.exists():
        cand = base / f"{safe}_{idx}{ext}"
        idx += 1
    return cand


def _stream_word_preview(dest: Path, title: str, sections: list[dict[str, object]]) -> None:
    """Visually stream a Word document word-by-word so the user watches Nova compose it live."""
    from heynova.live_visuals import emit_visual_event, has_visual_subscribers, is_visual_actions_enabled

    if not is_visual_actions_enabled():
        return

    emit_visual_event(
        "word_start",
        title=title or "Document",
        filename=dest.name,
        status="typing",
        doing=f"Writing Word file '{dest.name}'...",
        not_doing="Not modifying your other files or windows",
    )

    blocks: list[tuple[str, str]] = [("title", str(title or "Document"))]
    for sec in sections or []:
        if not isinstance(sec, dict):
            blocks.append(("body", str(sec)))
            continue
        h = str(sec.get("heading") or "").strip()
        b = str(sec.get("body") or "").strip()
        bullets = sec.get("bullets") or []
        if h:
            blocks.append(("heading", h))
        for para in b.splitlines():
            if para.strip():
                blocks.append(("body", para.strip()))
        if isinstance(bullets, list):
            for bul in bullets:
                if str(bul).strip():
                    blocks.append(("bullet", str(bul).strip()))

    # Tokenize words so animation stays smooth & crisp (<= ~2.6s total)
    stream_items: list[tuple[str, str, bool]] = []
    for bkind, txt in blocks:
        words = txt.split(" ")
        first = True
        buf: list[str] = []
        for idx, w in enumerate(words):
            buf.append(w)
            if len(buf) >= 2 or idx == len(words) - 1:
                piece = " ".join(buf) + (" " if idx < len(words) - 1 else "")
                stream_items.append((bkind, piece, first))
                buf.clear()
                first = False

    pace_s = min(0.042, 2.5 / max(1, len(stream_items))) if has_visual_subscribers() else 0.0
    for idx, (bkind, piece, is_new) in enumerate(stream_items, start=1):
        emit_visual_event(
            "word_chunk",
            block_kind=bkind,
            text=piece,
            new_block=is_new,
            status="typing",
            doing=f"Typing {dest.name} ({idx}/{len(stream_items)}): {piece.strip()[:28]}",
            not_doing="Not clicking or touching other windows",
        )
        if pace_s > 0:
            time.sleep(pace_s)


def create_word_document(
    title: str,
    sections: list[dict[str, object]],
    folder: str = "desktop",
    filename: str = "",
    open_after: bool = True,
    live_typing: bool = True,
) -> dict[str, object]:
    """Create a real styled Microsoft Word (.docx) document natively via OOXML, showing live typing, and open it."""
    dest = _unique_dest(folder, re.sub(r"\.docx$", "", filename, flags=re.I) if filename else str(title or "Document")[:50], ".docx")
    if live_typing:
        _stream_word_preview(dest, str(title or "Document"), sections or [])

    def _p(text: str, sz_half_pt: int = 22, bold: bool = False, color: str = "0F172A", bullet: bool = False) -> str:
        prefix = "•  " if bullet else ""
        b_tag = "<w:b/>" if bold else ""
        return (
            "<w:p><w:pPr><w:spacing w:after=\"120\"/></w:pPr>"
            f'<w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>{b_tag}'
            f'<w:color w:val="{color}"/><w:sz w:val="{sz_half_pt}"/></w:rPr>'
            f'<w:t xml:space="preserve">{escape(prefix + text)}</w:t></w:r></w:p>'
        )

    body_parts = [_p(str(title or "Document"), sz_half_pt=40, bold=True, color="1E3A8A")]
    valid_sections = 0
    for sec in sections or []:
        if not isinstance(sec, dict):
            body_parts.append(_p(str(sec), sz_half_pt=22, color="334155"))
            valid_sections += 1
            continue
        valid_sections += 1
        heading = str(sec.get("heading") or "").strip()
        text = str(sec.get("body") or "").strip()
        bullets = sec.get("bullets") or []
        if heading:
            body_parts.append(_p(heading, sz_half_pt=28, bold=True, color="0F172A"))
        if text:
            for para in text.splitlines():
                if para.strip():
                    body_parts.append(_p(para.strip(), sz_half_pt=22, color="334155"))
        if isinstance(bullets, list):
            for b in bullets:
                body_parts.append(_p(str(b), sz_half_pt=22, color="1E293B", bullet=True))

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body_parts)}<w:sectPr/></w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )

    try:
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("[Content_Types].xml", ct_xml)
            zf.writestr("_rels/.rels", rels_xml)
            zf.writestr("word/document.xml", doc_xml)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    if open_after:
        try:
            os.startfile(str(dest))  # noqa: S606
        except OSError:
            pass
    if live_typing:
        from heynova.live_visuals import clear_visual_state, emit_visual_event

        emit_visual_event(
            "word_done",
            filename=dest.name,
            path=str(dest),
            status="acting",
            doing=f"Saved & opened {dest.name}",
            not_doing="Done writing Word file",
        )
        clear_visual_state(f"Created {dest.name}", "Not typing anymore")
    return {"ok": True, "path": str(dest), "sections": valid_sections}


def create_pdf_document(
    title: str,
    body_text: str,
    folder: str = "desktop",
    filename: str = "",
    open_after: bool = True,
) -> dict[str, object]:
    """Create a clean multi-page PDF document natively in pure Python using PIL/PDF."""
    import textwrap
    from PIL import ImageDraw, ImageFont

    dest = _unique_dest(folder, re.sub(r"\.pdf$", "", filename, flags=re.I) if filename else str(title or "Document")[:50], ".pdf")
    W, H = 1240, 1754  # 150 DPI A4
    margin = 100
    try:
        font_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 36)
        font_body = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
    except Exception:
        font_title = ImageFont.load_default()
        font_body = ImageFont.load_default()

    lines: list[str] = []
    for raw_line in str(body_text or "").splitlines():
        if not raw_line.strip():
            lines.append("")
        else:
            lines.extend(textwrap.wrap(raw_line, width=76))

    pages: list[Image.Image] = []
    idx = 0
    while idx < len(lines) or not pages:
        img = Image.new("RGB", (W, H), "white")
        draw = ImageDraw.Draw(img)
        y = margin
        if not pages:
            for t_line in textwrap.wrap(str(title or "Document"), width=42) or ["Document"]:
                draw.text((margin, y), t_line, fill="#0F172A", font=font_title)
                y += 46
            y += 14
            draw.line([(margin, y), (W - margin, y)], fill="#38BDF8", width=4)
            y += 28
        while idx < len(lines) and y < H - margin - 32:
            draw.text((margin, y), lines[idx], fill="#1E293B", font=font_body)
            y += 32 if lines[idx] else 18
            idx += 1
        pages.append(img)

    try:
        pages[0].save(str(dest), "PDF", resolution=150.0, save_all=True, append_images=pages[1:])
        page_cnt = len(pages)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        for pg in pages:
            pg.close()
    if open_after:
        try:
            os.startfile(str(dest))  # noqa: S606
        except OSError:
            pass
    return {"ok": True, "path": str(dest), "pages": page_cnt}


def convert_image_or_compress(
    path: str,
    target_format: str = "",
    max_width: int = 0,
    quality: int = 82,
) -> dict[str, object]:
    """Convert image format (png/jpg/webp/ico/bmp/tiff) and/or compress/resize cleanly."""
    from PIL import ImageOps

    src = resolve_user_path(path)
    if not src.exists() or not src.is_file():
        return {"ok": False, "error": f"Image not found: {src}"}
    fmt = target_format.strip().lower().lstrip(".") or src.suffix.lower().lstrip(".")
    ext = ".jpg" if fmt in {"jpg", "jpeg"} else f".{fmt}"
    pil_fmt = {
        "jpg": "JPEG",
        "jpeg": "JPEG",
        "png": "PNG",
        "webp": "WEBP",
        "ico": "ICO",
        "bmp": "BMP",
        "tif": "TIFF",
        "tiff": "TIFF",
    }.get(fmt, fmt.upper())
    out: Image.Image | None = None
    try:
        with Image.open(src) as im:
            out = ImageOps.exif_transpose(im).copy()
        if max_width > 0 and out.width > max_width:
            nh = max(1, int(out.height * (max_width / out.width)))
            resized = out.resize((max_width, nh), Image.Resampling.LANCZOS)
            out.close()
            out = resized
        if pil_fmt in {"JPEG", "BMP"}:
            if out.mode in ("RGBA", "LA", "PA", "P", "RGBa"):
                rgba = out.convert("RGBA")
                canvas = Image.new("RGB", rgba.size, "white")
                canvas.paste(rgba, mask=rgba.split()[3])
                out.close()
                out = canvas
            elif out.mode not in ("RGB", "L"):
                conv = out.convert("RGB")
                out.close()
                out = conv
        elif pil_fmt in {"PNG", "WEBP", "ICO"} and out.mode == "CMYK":
            conv = out.convert("RGB")
            out.close()
            out = conv
        dest = src.with_name(f"{src.stem}_heynova{ext}")
        save_kw = {"quality": max(20, min(98, int(quality)))} if pil_fmt in {"JPEG", "WEBP"} else {}
        out.save(str(dest), format=pil_fmt, **save_kw)
        return {
            "ok": True,
            "path": str(dest),
            "size_kb": round(dest.stat().st_size / 1024.0, 1),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        if out is not None:
            out.close()


def convert_data_file(src_path: str, target_format: str) -> dict[str, object]:
    """Convert structured data cleanly between CSV, JSON, and Excel (.xlsx)."""
    src = resolve_user_path(src_path)
    if not src.exists():
        return {"ok": False, "error": f"File not found: {src}"}
    t_ext = target_format.strip().lower().lstrip(".")
    s_ext = src.suffix.lower().lstrip(".")
    try:
        rows: list[list[object]] = []
        headers: list[str] = []
        if s_ext == "csv":
            with src.open("r", encoding="utf-8-sig", newline="") as f:
                data = list(csv.reader(f))
            if data:
                headers, rows = [str(x) for x in data[0]], data[1:]
        elif s_ext == "json":
            obj = json.loads(src.read_text(encoding="utf-8"))
            if isinstance(obj, list) and obj and all(isinstance(it, dict) for it in obj):
                seen_h: dict[str, None] = {}
                for it in obj:
                    for hk in it.keys():
                        seen_h.setdefault(str(hk), None)
                headers = list(seen_h.keys())
                rows = [[item.get(h, "") for h in headers] for item in obj]
            else:
                return {"ok": False, "error": "JSON must be a non-empty array of objects."}
        elif s_ext == "xlsx":
            import openpyxl  # type: ignore

            wb = openpyxl.load_workbook(str(src), data_only=True, read_only=True)
            ws = wb.active
            data = [list(row) for row in ws.iter_rows(values_only=True)]
            wb.close()
            if data:
                headers = [str(x or "") for x in data[0]]
                rows = [[("" if v is None else v) for v in r] for r in data[1:]]
        else:
            return {"ok": False, "error": f"Unsupported source format: .{s_ext}"}

        if t_ext == s_ext:
            dest = src.with_name(f"{src.stem}_converted.{t_ext}")
        else:
            dest = src.with_suffix(f".{t_ext}")
        if t_ext == "json":
            out_list = [{headers[i]: (r[i] if i < len(r) else "") for i in range(len(headers))} for r in rows]
            dest.write_text(json.dumps(out_list, indent=2), encoding="utf-8")
        elif t_ext == "csv":
            with dest.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                if headers:
                    w.writerow(headers)
                w.writerows(rows)
        elif t_ext == "xlsx":
            from heynova.office_tools import create_excel_workbook

            res_xl = create_excel_workbook(
                src.stem,
                [{"name": "Data", "headers": headers, "rows": rows}],
                folder=str(src.parent),
                filename=dest.stem,
                open_after=False,
            )
            if res_xl.get("ok"):
                return {"ok": True, "path": str(res_xl.get("path", "")), "rows": len(rows)}
            return res_xl
        else:
            return {"ok": False, "error": f"Unsupported target format: .{t_ext}"}
        return {"ok": True, "path": str(dest), "rows": len(rows)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def zip_or_unzip(path: str, extract: bool = False) -> dict[str, object]:
    """Create a .zip archive from any file/folder OR extract an existing .zip archive safely."""
    src = resolve_user_path(path)
    if not src.exists():
        return {"ok": False, "error": f"Path not found: {src}"}
    try:
        if extract:
            if not src.is_file():
                return {"ok": False, "error": f"Archive file not found: {src}"}
            out_dir = src.with_suffix("") if src.suffix else src.with_name(f"{src.name}_extracted")
            out_dir.mkdir(parents=True, exist_ok=True)
            out_root = out_dir.resolve()
            with zipfile.ZipFile(src, "r") as zf:
                for member in zf.infolist():
                    dest_member = (out_root / member.filename).resolve()
                    if out_root not in dest_member.parents and dest_member != out_root:
                        return {"ok": False, "error": f"Blocked unsafe zip path traversal: {member.filename}"}
                zf.extractall(out_root)
            return {"ok": True, "extracted_to": str(out_dir)}
        if src.is_dir():
            out_zip = Path(shutil.make_archive(str(src), "zip", str(src)))
        else:
            out_zip = src.with_suffix(".zip")
            with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(src, arcname=src.name)
        return {"ok": True, "zip_path": str(out_zip)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def organize_folder(folder: str = "downloads", confirm_cb=None) -> dict[str, object]:
    """Organize files in a messy folder into Images, Documents, Audio, Video, Archives, Code."""
    root = resolve_user_path(folder)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    if confirm_cb is None or not confirm_cb(
        "HeyNova — Organize Folder",
        f"Sort loose files in:\n{root}\ninto subfolders (Images, Documents, Videos, Audio, Archives, Code)?",
    ):
        return {"ok": False, "error": "Cancelled by user."}

    cats = {
        "Images": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico"},
        "Documents": {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".md", ".csv"},
        "Videos": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
        "Audio": {".mp3", ".wav", ".m4a", ".flac", ".ogg"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".cpp", ".java"},
    }
    moved = 0
    moves: list[tuple[Path, Path]] = []
    for item in list(root.iterdir()):
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        for cat, exts in cats.items():
            if ext in exts:
                dest_dir = root / cat
                dest_dir.mkdir(exist_ok=True)
                target = dest_dir / item.name
                if not target.exists():
                    try:
                        shutil.move(str(item), str(target))
                        moves.append((item, target))
                        moved += 1
                    except OSError:
                        pass
                break
    if moves:
        from heynova.undo_vault import get_undo_vault

        get_undo_vault().record_moves(f"Organize {root.name}", moves)
    return {"ok": True, "folder": str(root), "moved_files": moved}


def find_duplicate_files(folder: str = "downloads") -> dict[str, object]:
    """Find exact duplicate files in a folder by size + SHA-256 hash."""
    root = resolve_user_path(folder)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Folder not found: {root}"}
    by_size: dict[int, list[Path]] = {}
    for dp, _dn, fns in os.walk(root):
        if any(s in dp.lower() for s in ("\\.venv", "\\node_modules", "\\.git")):
            continue
        for fn in fns:
            fp = Path(dp) / fn
            try:
                sz = fp.stat().st_size
                if sz > 0:
                    by_size.setdefault(sz, []).append(fp)
            except OSError:
                continue

    dups: list[list[str]] = []
    for sz, paths in by_size.items():
        if len(paths) < 2:
            continue
        hashes: dict[str, list[str]] = {}
        for p in paths:
            try:
                hasher = hashlib.sha256()
                with p.open("rb") as fh:
                    while chunk := fh.read(65536):
                        hasher.update(chunk)
                h = hasher.hexdigest()
                hashes.setdefault(h, []).append(str(p))
            except OSError:
                continue
        for group in hashes.values():
            if len(group) > 1:
                dups.append(group)
                if len(dups) >= 15:
                    return {"ok": True, "duplicate_groups": dups, "truncated": True}
    return {"ok": True, "duplicate_groups": dups, "truncated": False}


def find_and_launch_installed_app(app_query: str) -> tuple[bool, str]:
    """Search Windows Start Menu shortcuts (.lnk/.url) dynamically so Nova can open any installed app."""
    q = app_query.strip().lower()
    if not q:
        return False, ""
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    start_dirs = [
        Path(os.environ.get("ProgramData") or "C:/ProgramData") / "Microsoft/Windows/Start Menu/Programs",
        Path(appdata) / "Microsoft/Windows/Start Menu/Programs",
    ]
    best: Path | None = None
    for sd_root in start_dirs:
        if not sd_root.exists():
            continue
        for pat in ("*.lnk", "*.url"):
            try:
                candidates = list(sd_root.rglob(pat))
            except OSError:
                continue
            for cand in candidates:
                stem = cand.stem.lower()
                if q == stem:
                    best = cand
                    break
                if q in stem and best is None and "uninstall" not in stem:
                    best = cand
            if best is not None and best.stem.lower() == q:
                break
        if best is not None and best.stem.lower() == q:
            break
    if best is None:
        return False, ""
    try:
        os.startfile(str(best))  # noqa: S606
        return True, f"Opening {best.stem}."
    except Exception:
        return False, ""


def inspect_port(port: int) -> dict[str, object]:
    """Inspect which Windows process ID & name is listening on a given TCP port."""
    try:
        p = int(port)
    except (TypeError, ValueError):
        return {"ok": False, "error": f"Invalid port: {port}"}
    if p <= 0 or p > 65535:
        return {"ok": False, "error": f"Invalid port: {p}"}
    ps = (
        f"$c = Get-NetTCPConnection -LocalPort {p} -ErrorAction SilentlyContinue | Select-Object -First 3; "
        "if (-not $c) { Write-Output 'FREE'; exit 0 }; "
        "$c | ForEach-Object { $pr = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue; "
        "Write-Output \"$($_.State)|PID:$($_.OwningProcess)|$($pr.ProcessName)\" }"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            return {"ok": False, "port": p, "error": res.stderr.strip() or "Port inspection failed."}
        out = (res.stdout or "").strip()
        return {"ok": True, "port": p, "info": out or "FREE"}
    except Exception as exc:
        return {"ok": False, "port": p, "error": str(exc)}


def git_inspect(folder: str = ".", action: str = "status") -> dict[str, object]:
    """Run read-only git inspection ('status', 'log', 'diff', 'branch') cleanly inside folder."""
    raw_f = folder.strip()
    root = Path.cwd() if raw_f in {"", "."} else resolve_user_path(raw_f)
    if not root.exists():
        return {"ok": False, "error": f"Folder not found: {root}"}
    cmd_map = {
        "status": ["git", "status", "-sb"],
        "log": ["git", "log", "-n", "6", "--oneline"],
        "diff": ["git", "diff", "--stat"],
        "branch": ["git", "branch", "-a"],
    }
    args = cmd_map.get(action.strip().lower(), ["git", "status", "-sb"])
    try:
        res = subprocess.run(
            args, cwd=str(root), capture_output=True, text=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW
        )
        text = (res.stdout or res.stderr).strip()[:3000]
        if res.returncode != 0:
            return {"ok": False, "error": text or "Git command failed."}
        return {"ok": True, "output": text}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def format_json_clipboard() -> tuple[bool, str]:
    """Pretty-format and validate JSON currently in the Windows clipboard."""
    raw = (_get_clipboard_text() or "").strip()
    if not raw:
        return False, "Clipboard is empty."
    try:
        parsed = json.loads(raw)
        pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
        _set_clipboard_text(pretty)
        return True, "Formatted and copied valid JSON to your clipboard."
    except Exception as exc:
        return False, f"Invalid JSON on clipboard: {exc}"


def hash_or_base64(text: str, mode: str = "sha256") -> dict[str, object]:
    """Compute sha256/md5 hash or encode/decode base64."""
    m = mode.strip().lower()
    raw = text.encode("utf-8")
    if m == "sha256":
        out = hashlib.sha256(raw).hexdigest()
    elif m == "md5":
        out = hashlib.md5(raw).hexdigest()
    elif m == "b64encode":
        out = base64.b64encode(raw).decode("ascii")
    elif m == "b64decode":
        try:
            out = base64.b64decode(text, validate=True).decode("utf-8", errors="replace")
        except Exception as exc:
            return {"ok": False, "error": f"Invalid Base64 input: {exc}"}
    else:
        return {"ok": False, "error": f"Unknown mode: {mode}"}
    _set_clipboard_text(out)
    return {"ok": True, "mode": m, "result": out, "copied": True}


def define_word(word: str) -> tuple[bool, str]:
    """Fetch a clear spoken dictionary definition via free dictionaryapi.dev JSON API."""
    clean = re.sub(r"[^a-zA-Z-]", "", word.strip().lower())
    if not clean:
        return False, ""
    try:
        r = _HTTP.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{clean}")
        if r.status_code != 200:
            return False, f"No definition found for {clean}."
        data = r.json()
        meanings = data[0].get("meanings") or []
        pos = meanings[0].get("partOfSpeech", "") if meanings else ""
        defs = meanings[0].get("definitions") or [] if meanings else []
        defn = defs[0].get("definition", "") if defs else ""
        if defn:
            return True, f"{clean} ({pos}): {defn}"
        return False, f"No definition found for {clean}."
    except Exception:
        return False, "Dictionary service unavailable right now."


def get_crypto_price(coin: str = "bitcoin", currency: str = "usd") -> tuple[bool, str]:
    """Fetch live cryptocurrency price via free CoinGecko simple price API."""
    aliases = {"btc": "bitcoin", "eth": "ethereum", "sol": "solana", "doge": "dogecoin", "xrp": "ripple"}
    c = aliases.get(coin.strip().lower(), coin.strip().lower())
    cur = currency.strip().lower() or "usd"
    try:
        r = _HTTP.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": c, "vs_currencies": f"{cur},usd,inr"},
        )
        if r.status_code != 200:
            return False, "Crypto price API unavailable."
        data = r.json().get(c)
        if not isinstance(data, dict) or cur not in data or data.get(cur) is None:
            return False, f"Could not find {cur.upper()} price for {coin}."
        val = data[cur]
        sym = {"usd": "$", "inr": "₹", "eur": "€", "gbp": "£", "jpy": "¥"}.get(cur, f"{cur.upper()} ")
        return True, f"{c.title()} is currently {sym}{val:,}."
    except Exception:
        return False, "Could not fetch crypto price."


def days_until(date_expr: str) -> tuple[bool, str]:
    """Calculate days remaining until a target date (e.g. '2026-12-31', 'Dec 25', 'New Year')."""
    low = date_expr.strip().lower()
    today = dt.date.today()
    if "new year" in low:
        target = dt.date(today.year + 1, 1, 1)
    elif "christmas" in low:
        target = dt.date(today.year, 12, 25)
        if target < today:
            target = dt.date(today.year + 1, 12, 25)
    else:
        parsed = None
        for fmt in ("%Y-%m-%d", "%d %B %Y", "%B %d %Y", "%b %d %Y", "%d %b %Y", "%B %d", "%b %d"):
            try:
                d = dt.datetime.strptime(date_expr.strip(), fmt).date()
                if "%Y" not in fmt:
                    d = d.replace(year=today.year)
                    if d < today:
                        d = d.replace(year=today.year + 1)
                parsed = d
                break
            except ValueError:
                continue
        if parsed is None:
            return False, ""
        target = parsed
    diff = (target - today).days
    return True, f"There are {diff} day{'s' if diff != 1 else ''} until {target.strftime('%B %d, %Y')}."
