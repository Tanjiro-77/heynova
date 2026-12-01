"""Styled PowerPoint (.pptx) and Excel (.xlsx) generator with native OOXML fallback."""

from __future__ import annotations

import datetime as dt
import math
import os
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from heynova.pc_tools import resolve_user_path


def _unique_path(base_dir: Path, stem: str, ext: str) -> Path:
    base_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]+', "_", stem).strip(" ._") or "HeyNova_Output"
    candidate = base_dir / f"{safe}{ext}"
    if not candidate.exists():
        return candidate
    stamp = dt.datetime.now().strftime("%H%M%S")
    return base_dir / f"{safe}_{stamp}{ext}"


def _build_pptx_ooxml(
    dest: Path,
    title: str,
    subtitle: str,
    slides: list[dict[str, object]],
    theme_mode: str = "modern_dark",
) -> None:
    """Create a valid 16:9 widescreen PowerPoint (.pptx) file using pure Python OOXML."""
    bg_hex = "0F172A" if theme_mode == "modern_dark" else "FFFFFF"
    fg_hex = "F8FAFC" if theme_mode == "modern_dark" else "0F172A"
    sub_hex = "94A3B8" if theme_mode == "modern_dark" else "475569"
    acc_hex = "38BDF8" if theme_mode == "modern_dark" else "2563EB"

    all_slides: list[dict[str, object]] = [{"_hero": True, "title": title, "subtitle": subtitle}] + list(slides)
    n = len(all_slides)

    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
    ]
    for i in range(1, n + 1):
        content_types.append(
            f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        )
    content_types.append("</Types>")

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        "</Relationships>"
    )

    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n + 1))
    pres_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f"<p:sldIdLst>{sld_ids}</p:sldIdLst>"
        '<p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>'
        "</p:presentation>"
    )

    pres_rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>',
    ]
    for i in range(1, n + 1):
        pres_rels.append(
            f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
        )
    pres_rels.append("</Relationships>")

    master_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        "<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>"
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        "</p:sldMaster>"
    )
    master_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        "</Relationships>"
    )
    layout_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>'
        "</p:sldLayout>"
    )
    layout_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>"
    )
    theme_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="HeyNovaTheme">'
        "<a:themeElements>"
        '<a:clrScheme name="HeyNova"><a:dk1><a:srgbClr val="0F172A"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1E293B"/></a:dk2><a:lt2><a:srgbClr val="F8FAFC"/></a:lt2>'
        '<a:accent1><a:srgbClr val="38BDF8"/></a:accent1><a:accent2><a:srgbClr val="818CF8"/></a:accent2>'
        '<a:accent3><a:srgbClr val="34D399"/></a:accent3><a:accent4><a:srgbClr val="FBBF24"/></a:accent4>'
        '<a:accent5><a:srgbClr val="F472B6"/></a:accent5><a:accent6><a:srgbClr val="FB7185"/></a:accent6>'
        '<a:hlink><a:srgbClr val="38BDF8"/></a:hlink><a:folHlink><a:srgbClr val="818CF8"/></a:folHlink></a:clrScheme>'
        '<a:fontScheme name="HeyNova"><a:majorFont><a:latin typeface="Segoe UI"/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Segoe UI"/></a:minorFont></a:fontScheme>'
        '<a:fmtScheme name="HeyNova"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        "</a:themeElements></a:theme>"
    )

    def _shape_textbox(sp_id: int, x: int, y: int, cx: int, cy: int, paragraphs: list[tuple[str, int, bool, str]]) -> str:
        ps = []
        for txt, pt_sz, bold, color in paragraphs:
            b_attr = ' b="1"' if bold else ""
            ps.append(
                f'<a:p><a:pPr marL="0" indent="0"/><a:r><a:rPr lang="en-US" sz="{pt_sz * 100}"{b_attr}>'
                f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
                f'<a:latin typeface="Segoe UI"/></a:rPr><a:t>{escape(txt)}</a:t></a:r></a:p>'
            )
        return (
            f'<p:sp><p:nvSpPr><p:cNvPr id="{sp_id}" name="Box{sp_id}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{"".join(ps)}</p:txBody></p:sp>'
        )

    def _accent_bar(sp_id: int, x: int, y: int, cx: int, cy: int, color: str) -> str:
        return (
            f'<p:sp><p:nvSpPr><p:cNvPr id="{sp_id}" name="Bar{sp_id}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="roundRect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill></p:spPr></p:sp>'
        )

    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "\n".join(content_types))
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("ppt/presentation.xml", pres_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", "\n".join(pres_rels))
        zf.writestr("ppt/slideMasters/slideMaster1.xml", master_xml)
        zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout_xml)
        zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels)
        zf.writestr("ppt/theme/theme1.xml", theme_xml)

        slide_rel = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            "</Relationships>"
        )

        for idx, s in enumerate(all_slides, start=1):
            shapes = []
            if s.get("_hero"):
                shapes.append(_accent_bar(2, 914400, 1750000, 1200000, 75000, acc_hex))
                shapes.append(
                    _shape_textbox(3, 914400, 2000000, 10300000, 1900000, [(str(s.get("title", "")), 42, True, fg_hex)])
                )
                shapes.append(
                    _shape_textbox(4, 914400, 3900000, 10300000, 1200000, [(str(s.get("subtitle", "")), 20, False, sub_hex)])
                )
            else:
                shapes.append(_accent_bar(2, 914400, 560000, 820000, 60000, acc_hex))
                shapes.append(
                    _shape_textbox(3, 914400, 720000, 10300000, 950000, [(str(s.get("title", "")), 28, True, fg_hex)])
                )
                bullets = s.get("bullets") or []
                paras = [(f"•  {str(b)}", 18, False, fg_hex) for b in bullets] or [(" ", 18, False, fg_hex)]
                shapes.append(_shape_textbox(4, 914400, 1850000, 10300000, 4200000, paras))
                shapes.append(
                    _shape_textbox(5, 10600000, 6250000, 900000, 360000, [(f"{idx}/{n}", 12, False, sub_hex)])
                )

            slide_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
                f'<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg_hex}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
                '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
                f'{"".join(shapes)}</p:spTree></p:cSld></p:sld>'
            )
            zf.writestr(f"ppt/slides/slide{idx}.xml", slide_xml)
            zf.writestr(f"ppt/slides/_rels/slide{idx}.xml.rels", slide_rel)


def create_powerpoint(
    title: str,
    slides: list[dict[str, object]],
    subtitle: str = "Created by HeyNova",
    folder: str = "desktop",
    filename: str = "",
    theme_mode: str = "modern_dark",
    open_after: bool = True,
) -> dict[str, object]:
    """Create a polished 16:9 PowerPoint deck (.pptx) on Desktop or given folder and open it."""
    base = resolve_user_path(folder)
    stem = re.sub(r"\.pptx$", "", filename, flags=re.I) if filename else title[:50]
    dest = _unique_path(base, stem, ".pptx")

    try:
        from pptx import Presentation  # type: ignore
        from pptx.dml.color import RGBColor  # type: ignore
        from pptx.util import Inches, Pt  # type: ignore

        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        blank = prs.slide_layouts[6]

        dark = theme_mode != "clean_light"
        bg = RGBColor(15, 23, 42) if dark else RGBColor(255, 255, 255)
        fg = RGBColor(248, 250, 252) if dark else RGBColor(15, 23, 42)
        sub = RGBColor(148, 163, 184) if dark else RGBColor(71, 85, 105)
        acc = RGBColor(56, 189, 248) if dark else RGBColor(37, 99, 235)

        def _bg(sl):
            fill = sl.background.fill
            fill.solid()
            fill.fore_color.rgb = bg

        hero = prs.slides.add_slide(blank)
        _bg(hero)
        bar = hero.shapes.add_shape(1, Inches(1.0), Inches(2.0), Inches(1.3), Inches(0.08))
        bar.fill.solid()
        bar.fill.fore_color.rgb = acc
        bar.line.fill.background()

        tb = hero.shapes.add_textbox(Inches(1.0), Inches(2.25), Inches(11.3), Inches(2.0))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = title
        p0.font.name = "Segoe UI"
        p0.font.size = Pt(42)
        p0.font.bold = True
        p0.font.color.rgb = fg

        sb = hero.shapes.add_textbox(Inches(1.0), Inches(4.3), Inches(11.3), Inches(1.1))
        stf = sb.text_frame
        stf.word_wrap = True
        sp = stf.paragraphs[0]
        sp.text = subtitle
        sp.font.name = "Segoe UI"
        sp.font.size = Pt(20)
        sp.font.color.rgb = sub

        total_n = 1 + len(slides)
        for idx, s in enumerate(slides, start=2):
            sl = prs.slides.add_slide(blank)
            _bg(sl)
            ab = sl.shapes.add_shape(1, Inches(1.0), Inches(0.65), Inches(0.9), Inches(0.06))
            ab.fill.solid()
            ab.fill.fore_color.rgb = acc
            ab.line.fill.background()

            tt = sl.shapes.add_textbox(Inches(1.0), Inches(0.82), Inches(11.3), Inches(0.95))
            ttf = tt.text_frame
            ttf.word_wrap = True
            tp = ttf.paragraphs[0]
            tp.text = str(s.get("title", f"Slide {idx}"))
            tp.font.name = "Segoe UI"
            tp.font.size = Pt(28)
            tp.font.bold = True
            tp.font.color.rgb = fg

            bt = sl.shapes.add_textbox(Inches(1.0), Inches(1.95), Inches(11.3), Inches(4.6))
            btf = bt.text_frame
            btf.word_wrap = True
            for bi, b in enumerate(s.get("bullets") or []):
                bp = btf.paragraphs[0] if bi == 0 else btf.add_paragraph()
                bp.text = f"•  {b}"
                bp.space_after = Pt(12)
                bp.font.name = "Segoe UI"
                bp.font.size = Pt(18)
                bp.font.color.rgb = fg

            notes = str(s.get("notes") or "")
            if notes:
                sl.notes_slide.notes_text_frame.text = notes

            pg = sl.shapes.add_textbox(Inches(11.6), Inches(6.85), Inches(1.1), Inches(0.4))
            pp = pg.text_frame.paragraphs[0]
            pp.text = f"{idx}/{total_n}"
            pp.font.size = Pt(11)
            pp.font.color.rgb = sub

        prs.save(str(dest))
        engine = "python-pptx"
    except ImportError:
        try:
            _build_pptx_ooxml(dest, title, subtitle, slides, theme_mode=theme_mode)
            engine = "native-ooxml"
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    if open_after:
        try:
            os.startfile(str(dest))  # noqa: S606
        except Exception:
            pass
    return {"ok": True, "path": str(dest), "slides": 1 + len(slides), "engine": engine}


def _col_letter(idx_1based: int) -> str:
    res = ""
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _coerce_excel_cell(val: object) -> object:
    if isinstance(val, (int, float, bool)) or val is None:
        return val
    s = str(val).strip()
    if s.startswith("="):
        return s
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return str(val)


def _build_xlsx_ooxml(dest: Path, sheets: list[dict[str, object]]) -> None:
    """Create a valid multi-sheet Excel (.xlsx) workbook with headers & formulas using pure Python."""
    ct_rows = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    wb_sheets = []
    wb_rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
        '<Relationship Id="rIdStyle" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>',
    ]
    seen_sheet_names: set[str] = set()
    for i, sh in enumerate(sheets, start=1):
        base_nm = re.sub(r'[\[\]:*?/\\]', "_", str(sh.get("name") or f"Sheet{i}"))[:31] or f"Sheet{i}"
        nm = base_nm
        dup_n = 2
        while nm.lower() in seen_sheet_names:
            suf = f"_{dup_n}"
            nm = f"{base_nm[: 31 - len(suf)]}{suf}"
            dup_n += 1
        seen_sheet_names.add(nm.lower())
        name = escape(nm)
        ct_rows.append(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
        wb_sheets.append(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>')
        wb_rels.append(
            f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        )
    ct_rows.append("</Types>")
    wb_rels.append("</Relationships>")

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{"".join(wb_sheets)}</sheets></workbook>'
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF0F172A"/></patternFill></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
        "</cellXfs></styleSheet>"
    )

    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "\n".join(ct_rows))
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", "\n".join(wb_rels))
        zf.writestr("xl/styles.xml", styles_xml)

        for idx, sh in enumerate(sheets, start=1):
            headers = list(sh.get("headers") or [])
            rows = list(sh.get("rows") or [])
            all_rows = ([headers] if headers else []) + rows
            row_xml = []
            for r_i, row in enumerate(all_rows, start=1):
                cells = []
                style_attr = ' s="1"' if (headers and r_i == 1) else ""
                for c_i, raw_val in enumerate(row, start=1):
                    val = raw_val if (headers and r_i == 1) else _coerce_excel_cell(raw_val)
                    ref = f"{_col_letter(c_i)}{r_i}"
                    if val is None:
                        cells.append(f'<c r="{ref}"{style_attr}/>')
                    elif isinstance(val, str) and val.startswith("=") and len(val) > 1:
                        cells.append(f'<c r="{ref}"{style_attr}><f>{escape(val[1:])}</f></c>')
                    elif isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val)):
                        cells.append(f'<c r="{ref}"{style_attr}><v>{val}</v></c>')
                    else:
                        cells.append(
                            f'<c r="{ref}" t="inlineStr"{style_attr}><is><t xml:space="preserve">{escape(str(val))}</t></is></c>'
                        )
                row_xml.append(f'<row r="{r_i}">{"".join(cells)}</row>')
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(row_xml)}</sheetData></worksheet>'
            )
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_xml)


def create_excel_workbook(
    title: str,
    sheets: list[dict[str, object]],
    folder: str = "desktop",
    filename: str = "",
    open_after: bool = True,
) -> dict[str, object]:
    """Create a styled multi-sheet Excel (.xlsx) workbook with headers, data rows, formulas & auto-widths."""
    base = resolve_user_path(folder)
    stem = re.sub(r"\.xlsx$", "", filename, flags=re.I) if filename else title[:50]
    dest = _unique_path(base, stem, ".xlsx")

    norm_sheets = sheets or [{"name": "Data", "headers": ["Item", "Value"], "rows": []}]

    try:
        import openpyxl  # type: ignore
        from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore

        wb = openpyxl.Workbook()
        hdr_fill = PatternFill("solid", fgColor="0F172A")
        hdr_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        zebra_fill = PatternFill("solid", fgColor="F1F5F9")

        for s_idx, sh in enumerate(norm_sheets):
            ws = wb.active if s_idx == 0 else wb.create_sheet()
            ws.title = re.sub(r'[\[\]:*?/\\]', "_", str(sh.get("name", f"Sheet{s_idx + 1}")))[:31] or f"Sheet{s_idx + 1}"
            headers = list(sh.get("headers") or [])
            rows = list(sh.get("rows") or [])

            if headers:
                ws.append(headers)
                for col_i in range(1, len(headers) + 1):
                    cell = ws.cell(row=1, column=col_i)
                    cell.fill = hdr_fill
                    cell.font = hdr_font
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                ws.freeze_panes = "A2"

            for r_off, r_vals in enumerate(rows, start=2 if headers else 1):
                coerced = [_coerce_excel_cell(v) for v in r_vals] if r_vals else [None]
                ws.append(coerced)
                if r_off % 2 == 1:
                    for col_i in range(1, len(coerced) + 1):
                        ws.cell(row=r_off, column=col_i).fill = zebra_fill

            # Auto-fit column widths cleanly
            for col in ws.columns:
                max_len = 8
                col_ltr = col[0].column_letter
                for cell in col:
                    val_s = str(cell.value or "")
                    if not val_s.startswith("="):
                        max_len = max(max_len, len(val_s) + 3)
                ws.column_dimensions[col_ltr].width = min(44, max_len)

        wb.save(str(dest))
        engine = "openpyxl"
    except ImportError:
        try:
            _build_xlsx_ooxml(dest, norm_sheets)
            engine = "native-ooxml"
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    if open_after:
        try:
            os.startfile(str(dest))  # noqa: S606
        except Exception:
            pass
    total_rows = sum(len(s.get("rows") or []) for s in norm_sheets)
    return {
        "ok": True,
        "path": str(dest),
        "sheets": len(norm_sheets),
        "rows": total_rows,
        "engine": engine,
    }
