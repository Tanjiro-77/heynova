"""High-level multi-file coding tools for HeyNova: project scaffold, surgical patch, grep, tree, runner."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from heynova import safety
from heynova.pc_tools import resolve_user_path

_SKIP_DIRS = {".venv", "venv", "node_modules", ".git", "__pycache__", "dist", "build", ".next"}
_CODE_EXTS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".scss", ".json", ".yaml", ".yml",
    ".toml", ".md", ".sql", ".c", ".cpp", ".h", ".hpp", ".java", ".go", ".rs", ".cs", ".ps1", ".sh",
}


def scaffold_code_project(
    folder: str,
    files: list[dict[str, str]],
    open_in_vscode: bool = False,
) -> dict[str, object]:
    """Create a complete multi-file software project under folder from a list of {path, content}."""
    fdec = safety.evaluate_file_access(folder, "write")
    if fdec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": fdec.rule_id, "error": fdec.reason}
    root = resolve_user_path(folder)
    try:
        root.mkdir(parents=True, exist_ok=True)
        written: list[str] = []
        for entry in files:
            rel = str(entry.get("path", "")).lstrip("/\\")
            if not rel:
                continue
            target = (root / rel).resolve()
            if root.resolve() not in target.parents and target != root.resolve():
                return {"ok": False, "error": f"Refused unsafe path outside project root: {rel}"}
            tdec = safety.evaluate_file_access(str(target), "write")
            if tdec.action == "deny":
                return {"ok": False, "blocked": True, "rule_id": tdec.rule_id, "error": tdec.reason}
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(entry.get("content", "")), encoding="utf-8")
            written.append(rel)

        if open_in_vscode:
            import shutil

            code_bin = shutil.which("code")
            if code_bin:
                subprocess.Popen([code_bin, str(root)], creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                os.startfile(str(root))  # noqa: S606
        return {"ok": True, "project_root": str(root), "files_written": written, "count": len(written)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def patch_code_file(path: str, target: str, replacement: str) -> dict[str, object]:
    """Surgically replace an exact code snippet inside an existing file."""
    dec = safety.evaluate_file_access(path, "write")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    fp = resolve_user_path(path)
    if not fp.exists() or not fp.is_file():
        return {"ok": False, "error": f"File not found: {fp}"}
    try:
        text = fp.read_text(encoding="utf-8", errors="replace")
        count = text.count(target)
        if count == 0:
            return {"ok": False, "error": "Target snippet not found in file."}
        from heynova.undo_vault import get_undo_vault

        get_undo_vault().record_backups(f"Patch {fp.name}", [fp])
        fp.write_text(text.replace(target, replacement), encoding="utf-8")
        return {"ok": True, "path": str(fp), "replacements": count}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def inspect_code_tree(folder: str = "desktop", max_files: int = 120) -> dict[str, object]:
    """List clean project structure ignoring .venv, node_modules, .git, and build artifacts."""
    dec = safety.evaluate_file_access(folder, "list")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    root = resolve_user_path(folder)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Directory not found: {root}"}
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        rel_dir = Path(dirpath).relative_to(root)
        for fn in sorted(filenames):
            rel = str((rel_dir / fn)).replace("\\", "/")
            if rel.startswith("./"):
                rel = rel[2:]
            files.append(rel)
            if len(files) >= max_files:
                return {"ok": True, "root": str(root), "files": files, "truncated": True}
    return {"ok": True, "root": str(root), "files": files, "truncated": False}


def search_codebase(folder: str, query: str, max_hits: int = 40) -> dict[str, object]:
    """Search code files for a text/regex pattern with file paths and line numbers."""
    dec = safety.evaluate_file_access(folder, "list")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    root = resolve_user_path(folder)
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Directory not found: {root}"}
    try:
        pat = re.compile(query, re.IGNORECASE)
    except re.error:
        pat = re.compile(re.escape(query), re.IGNORECASE)

    hits: list[dict[str, object]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fn in filenames:
            fp = Path(dirpath) / fn
            if fp.suffix.lower() not in _CODE_EXTS:
                continue
            if safety.evaluate_file_access(str(fp), "read").action == "deny":
                continue
            try:
                for line_no, line in enumerate(fp.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
                    if pat.search(line):
                        hits.append({
                            "file": str(fp.relative_to(root)).replace("\\", "/"),
                            "line": line_no,
                            "text": line.strip()[:160],
                        })
                        if len(hits) >= max_hits:
                            return {"ok": True, "hits": hits, "truncated": True}
            except OSError:
                continue
    return {"ok": True, "hits": hits, "truncated": False}


_BLOCKED_EXEC = ("format ", "stop-computer", "restart-computer", "shutdown ", "remove-item c:\\")


def run_code_command(command: str, cwd: str = "desktop", timeout_s: int = 30) -> dict[str, object]:
    """Run build/test/script commands inside a project directory and capture stdout/stderr."""
    cmd = command.strip()
    low = cmd.lower()
    dec = safety.evaluate_shell_command(cmd, shell="powershell")
    if dec.action == "deny":
        return {"ok": False, "blocked": True, "rule_id": dec.rule_id, "error": dec.reason}
    if any(bad in low for bad in _BLOCKED_EXEC):
        return {"ok": False, "error": "Blocked unsafe command."}
    ast_res = safety.preflight_powershell_ast(cmd)
    if not ast_res.ok:
        return {
            "ok": False,
            "syntax_error": True,
            "line": ast_res.line,
            "column": ast_res.column,
            "error": (
                f"PowerShell syntax error (line {ast_res.line}, col {ast_res.column}): "
                f"{ast_res.message}. Hint: {ast_res.hint}"
            ),
        }
    work_dir = resolve_user_path(cwd)
    if not work_dir.is_dir():
        work_dir = resolve_user_path("desktop")
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=max(5, min(90, int(timeout_s))),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return {
            "ok": res.returncode == 0,
            "returncode": res.returncode,
            "stdout": (res.stdout or "").strip()[:5000],
            "stderr": (res.stderr or "").strip()[:2500],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
