"""Unified PreToolUse safety firewall, path normalizer, and PowerShell AST pre-flight."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Literal

SafetyAction = Literal["allow", "ask", "deny"]
FileOperation = Literal["read", "write", "delete", "list"]

_AST_PARSER_SCRIPT = (
    "$src = [Console]::In.ReadToEnd(); "
    "$tokens = $null; $errors = $null; "
    "[void][Management.Automation.Language.Parser]::ParseInput($src, [ref]$tokens, [ref]$errors); "
    "if ($errors -and $errors.Count -gt 0) { "
    "$e = $errors[0]; "
    "$msg = ($e.Message -replace '[\\r\\n]+', ' ').Trim(); "
    "Write-Output ('ERR|' + $e.Extent.StartLineNumber + '|' + $e.Extent.StartColumnNumber + '|' + $msg); "
    "exit 2 "
    "} else { Write-Output 'OK'; exit 0 }"
)

_ENV_FALLBACKS: dict[str, str] = {
    "systemdrive": "C:",
    "systemroot": r"C:\Windows",
    "windir": r"C:\Windows",
    "programfiles": r"C:\Program Files",
    "programfiles(x86)": r"C:\Program Files (x86)",
    "programdata": r"C:\ProgramData",
}

_AT_COMMAND = (
    r"(?:^|[;|&({\n]\s*|\b(?:cmd(?:\.exe)?\s*/c|powershell(?:\.exe)?|pwsh(?:\.exe)?)\s+(?:-\w+\s+)*[\"']?\s*)"
)

_DELETE_CMD_RE = re.compile(
    _AT_COMMAND
    + r"(?:remove-item|rm|ri|del|erase|rd|rmdir|clear-content|clear-recyclebin|remove-itemproperty)(?![\w-])"
    r"|\[system\.io\.(?:file|directory)\]::delete|\.delete\(\s*\)|\bfsutil\s+file\s+setzerodata\b",
    re.IGNORECASE,
)

_HARD_DENY_SHELL_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "DISK_BOOT_WIPE",
        re.compile(
            r"\b(format-volume|clear-disk|remove-partition|initialize-disk|diskpart|bcdedit|bootrec)\b",
            re.IGNORECASE,
        ),
        "Blocked destructive disk, partition, or Windows boot configuration command.",
    ),
    (
        "DISK_FORMAT_DRIVE",
        re.compile(_AT_COMMAND + r"format(?:\.com)?\s+[a-z]:", re.IGNORECASE),
        "Blocked drive formatting command.",
    ),
    (
        "BACKUP_WIPE",
        re.compile(
            r"\bvssadmin\b.*\bdelete\b|\bwbadmin\b.*\bdelete\b|\bcipher\b[^\n;]*\s/w\b",
            re.IGNORECASE,
        ),
        "Blocked command that destroys shadow copies, backups, or wipes free space.",
    ),
    (
        "REG_HIVE_DESTRUCTIVE",
        re.compile(
            r"\breg(?:\.exe)?\s+delete\s+hklm\\(system|sam|security)\b"
            r"|\breg(?:\.exe)?\s+save\s+hklm\\(system|sam|security)\b",
            re.IGNORECASE,
        ),
        "Blocked destructive or credential-dumping HKLM registry hive operation.",
    ),
    (
        "CREDENTIAL_DUMP_TOOL",
        re.compile(r"\b(mimikatz|lsass|procdump|sekurlsa)\b", re.IGNORECASE),
        "Blocked credential dumping or LSASS memory inspection command.",
    ),
    (
        "CREDENTIAL_FILE_SHELL",
        re.compile(
            r"(?:\\|/|\b)(?:login data(?:-journal)?|cookies(?:-journal)?|local state|web data|"
            r"\.ssh(?:\\|/)id_[^\\\s\"']*|"
            r"wallet\.dat|key4\.db|logins\.json|config\.json\.pre-dpapi\.bak)\b"
            r"|(?:^|[\s\"'\\/])\.env(?:\.[a-z0-9_.-]+)?(?:$|[\s\"'])"
            r"|\.(?:pem|pfx|p12|kdbx)\b"
            r"|heynova(?:\\|/)config\.json\b"
            r"|(?:heynova|stonic ai)(?:\\|/)+faces\b",
            re.IGNORECASE,
        ),
        "Blocked shell access to credentials, private keys, browser secrets, HeyNova config, or Faces biometrics.",
    ),
    (
        "REMOTE_CODE_EXEC",
        re.compile(
            r"\b(?:irm|iwr|invoke-restmethod|invoke-webrequest|curl(?:\.exe)?|wget)\b[^\n|]*\|[^\n]*\b(?:iex|invoke-expression|powershell|pwsh|cmd|bash|sh)(?:\.exe)?\b"
            r"|\bdownloadstring\b"
            r"|\bdownloadfile\b[^\n;]*\.(?:ps1|bat|cmd|exe)\b"
            r"|(?:^|\s)-e(?:ncodedcommand|nc|c)\s+[A-Za-z0-9+/=]{8,}",
            re.IGNORECASE,
        ),
        "Blocked remote download-and-execute chain or base64-encoded PowerShell payload.",
    ),
)

_ASK_SHELL_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "ASK_RECURSIVE_DELETE",
        re.compile(
            r"\b(?:remove-item|rm|ri)\b[^\n;]*\s-(?:recurse|r)\b|\b(?:rmdir|rd)\b[^\n;]*/s\b|\bdel\b[^\n;]*/s\b",
            re.IGNORECASE,
        ),
        "Recursive deletion requires explicit user confirmation.",
    ),
    (
        "ASK_STARTUP_REGISTRY",
        re.compile(
            r"(?:reg\s+add|set-itemproperty|new-itemproperty|remove-itemproperty)[^\n;]*\\currentversion\\run(?:once)?\b",
            re.IGNORECASE,
        ),
        "Modifying Windows startup registry entries requires explicit user confirmation.",
    ),
    (
        "ASK_FORCE_KILL",
        re.compile(
            r"\b(?:stop-process[^\n;]*-force|taskkill(?:\.exe)?[^\n;]*/f)\b",
            re.IGNORECASE,
        ),
        "Force-terminating a process requires explicit user confirmation.",
    ),
    (
        "ASK_SYSTEM_POWER",
        re.compile(r"\b(?:shutdown(?:\.exe)?|restart-computer|stop-computer|clear-recyclebin)\b", re.IGNORECASE),
        "System power or Recycle Bin purge command requires explicit user confirmation.",
    ),
)

_SENSITIVE_FILENAMES = frozenset(
    {
        "login data",
        "login data-journal",
        "cookies",
        "cookies-journal",
        "local state",
        "web data",
        "wallet.dat",
        "key4.db",
        "logins.json",
        "config.json.pre-dpapi.bak",
    }
)
_SENSITIVE_EXTENSIONS = frozenset({".pem", ".pfx", ".p12", ".kdbx"})

_SHELL_TOOLS = frozenset({"run_powershell", "run_code_command"})
_READ_FILE_TOOLS = frozenset(
    {"read_file_text", "read_document_text", "file_checksums", "convert_data_file", "convert_image_or_compress"}
)
_LIST_FILE_TOOLS = frozenset({"list_directory", "find_files", "find_largest_files", "find_recent_files", "find_duplicate_files", "inspect_code_tree", "search_codebase", "index_second_brain", "open_in_explorer"})
_WRITE_FILE_TOOLS = frozenset({"write_file_text", "patch_code_file", "scaffold_code_project", "batch_rename_files", "organize_folder", "zip_or_unzip"})
_DELETE_FILE_TOOLS = frozenset({"delete_path_confirmed"})
_ASK_TOOLS = frozenset({"delete_path_confirmed", "clean_temp_files", "empty_recycle_bin", "kill_process_on_port", "batch_rename_files", "organize_folder"})


@dataclass(frozen=True)
class SafetyDecision:
    """Structured outcome returned by the PreToolUse safety firewall."""

    action: SafetyAction
    rule_id: str
    reason: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PowerShellAstResult:
    """Result of non-executing PowerShell AST syntax verification."""

    ok: bool
    line: int | None = None
    column: int | None = None
    message: str = ""
    hint: str = ""


def _expand_windows_env(text: str) -> str:
    def _lookup(name: str) -> str:
        low = name.lower()
        for k, v in os.environ.items():
            if k.lower() == low:
                return v
        if low == "home":
            return str(Path.home())
        return _ENV_FALLBACKS.get(low, "")

    out = re.sub(
        r"%([A-Za-z0-9_()]+)%",
        lambda m: _lookup(m.group(1)) or m.group(0),
        text,
    )
    out = re.sub(
        r"\$\{env:([A-Za-z0-9_()]+)\}|\$env:([A-Za-z0-9_()]+)",
        lambda m: _lookup(m.group(1) or m.group(2)) or m.group(0),
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"(?i)(?:^|(?<=[\s\"']))(?:\$home|~)(?=[\\/]|$|\s|[\"'])",
        lambda _m: str(Path.home()),
        out,
    )
    return out


def normalize_shell_command(command: str, *, expand_whitespace_escapes: bool = False) -> str:
    """Normalize PowerShell backtick/string-concat obfuscation, env vars, and whitespace."""
    text = str(command or "")
    # Line-continuation backtick followed by newline becomes a single space
    text = re.sub(r"`\r?\n", " ", text)
    if expand_whitespace_escapes:
        # Optional pass for whitespace escapes such as irm`thttps://...
        text = re.sub(r"`[nrt]", " ", text)
    # Strip backtick character obfuscation inside identifiers/flags/paths (e.g. d`i`s`k`p`a`r`t)
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"`([A-Za-z0-9_.\-:/\\])", r"\1", text)
        text = re.sub(r"([A-Za-z0-9_])`", r"\1", text)
    # Collapse trivial string concatenation ('dis' + 'kpart' -> 'diskpart')
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"""(['"])([^'"]*)\1\s*\+\s*\1([^'"]*)\1""", r"\1\2\3\1", text)
    text = _expand_windows_env(text)
    return re.sub(r"[ \t]+", " ", text).strip()


def _friendly_roots() -> dict[str, Path]:
    home = Path.home()
    onedrive = Path(os.environ.get("OneDrive") or str(home / "OneDrive"))
    desktop = onedrive / "Desktop" if (onedrive / "Desktop").exists() else home / "Desktop"
    documents = onedrive / "Documents" if (onedrive / "Documents").exists() else home / "Documents"
    pictures = onedrive / "Pictures" if (onedrive / "Pictures").exists() else home / "Pictures"
    return {
        "desktop": desktop,
        "documents": documents,
        "downloads": home / "Downloads",
        "pictures": pictures,
        "home": home,
    }


def normalize_windows_path(raw_path: str) -> Path:
    """Resolve shortcuts, Windows env vars, and canonicalize a Windows path."""
    cleaned = str(raw_path or "").strip().strip('"').strip("'")
    cleaned = _expand_windows_env(cleaned)
    low = cleaned.lower().replace("\\", "/")

    roots = _friendly_roots()
    for alias, root in roots.items():
        if low == alias:
            return root.resolve(strict=False)
        if low.startswith(alias + "/"):
            sub = cleaned[len(alias) + 1 :].lstrip("/\\")
            return (root / sub if sub else root).resolve(strict=False)

    candidate = Path(cleaned).expanduser()
    if not candidate.is_absolute():
        candidate = roots["desktop"] / candidate
    return Path(os.path.normpath(str(candidate))).resolve(strict=False)


def _protected_root_paths() -> set[str]:
    home = Path.home()
    onedrive = Path(os.environ.get("OneDrive") or str(home / "OneDrive"))
    raw = [
        os.environ.get("SystemDrive", "C:") + "\\",
        os.environ.get("SystemRoot", r"C:\Windows"),
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        os.environ.get("ProgramData", r"C:\ProgramData"),
        str(home.parent),
        str(home),
        os.environ.get("APPDATA", ""),
        os.environ.get("LOCALAPPDATA", ""),
        *(str(home / name) for name in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "OneDrive")),
        *(str(onedrive / name) for name in ("Desktop", "Documents", "Downloads", "Pictures")),
    ]
    out: set[str] = set()
    for item in raw:
        if item:
            out.add(str(Path(os.path.normpath(item)).resolve(strict=False)).lower().rstrip("\\"))
    return out


def _is_protected_root(norm_path: Path) -> bool:
    s = str(norm_path).lower().rstrip("\\")
    if re.fullmatch(r"[a-z]:", s):
        return True
    return s in _protected_root_paths()


def _is_sensitive_path(norm_path: Path) -> tuple[bool, str]:
    s = str(norm_path).lower().replace("/", "\\")
    name = norm_path.name.lower()

    if name in _SENSITIVE_FILENAMES:
        return True, f"Protected credential or browser secret file '{norm_path.name}'."
    if name == ".env" or name.startswith(".env."):
        return True, "Protected environment secret file (.env)."
    if norm_path.suffix.lower() in _SENSITIVE_EXTENSIONS:
        return True, f"Protected key/certificate/vault file ('{norm_path.suffix}')."
    if "\\.ssh\\" in s and name.startswith("id_"):
        return True, "Protected SSH private key under .ssh."
    if "\\.ssh" == s[-5:]:
        return True, "Protected .ssh key directory."

    from heynova.config import get_data_dir

    data_dir = str(get_data_dir().resolve(strict=False)).lower().replace("/", "\\")
    cfg_path = f"{data_dir}\\config.json"
    cfg_bak = f"{data_dir}\\config.json.pre-dpapi.bak"
    if s in {cfg_path, cfg_bak}:
        return True, "Protected HeyNova configuration secret store."
    if s.endswith("\\heynova\\config.json") or s.endswith("\\heynova\\config.json.pre-dpapi.bak"):
        return True, "Protected HeyNova configuration secret store."

    faces_markers = (f"{data_dir}\\faces", "\\heynova\\faces", "\\stonic ai\\faces")
    if any(m in s and (s.endswith(m) or f"{m}\\" in s) for m in faces_markers):
        return True, "Protected local biometric Faces directory."

    return False, ""


def _shell_targets_protected_root(normalized_cmd: str) -> bool:
    roots = _protected_root_paths()
    token_re = re.compile(r'"[^"]*"|\'[^\']*\'|\S+')
    for stmt in re.split(r"[;\n|]", normalized_cmd):
        if not _DELETE_CMD_RE.search(stmt):
            continue
        for tok in token_re.findall(stmt):
            cleaned = tok.strip().strip('"').strip("'").replace("/", "\\")
            if not cleaned or cleaned.startswith("-"):
                continue
            cleaned = re.sub(r"(\\\*)+$", "", cleaned).rstrip("\\").lower()
            if re.fullmatch(r"[a-z]:", cleaned) or cleaned in roots:
                return True
    return False


def evaluate_shell_command(command: str, shell: str = "powershell") -> SafetyDecision:
    """Evaluate a shell/PowerShell/CMD command against PreToolUse firewall rules."""
    normalized = normalize_shell_command(command, expand_whitespace_escapes=False)
    if not normalized:
        return SafetyDecision(
            action="deny",
            rule_id="EMPTY_COMMAND",
            reason="Empty command rejected.",
            details={"shell": shell},
        )

    variants = [normalized]
    escaped_variant = normalize_shell_command(command, expand_whitespace_escapes=True)
    if escaped_variant and escaped_variant != normalized:
        variants.append(escaped_variant)

    for cand in variants:
        for rule_id, pattern, reason in _HARD_DENY_SHELL_PATTERNS:
            if pattern.search(cand):
                return SafetyDecision(
                    action="deny",
                    rule_id=rule_id,
                    reason=reason,
                    details={"shell": shell, "normalized_preview": cand[:160]},
                )

        if _shell_targets_protected_root(cand):
            return SafetyDecision(
                action="deny",
                rule_id="ROOT_WIPE",
                reason="Blocked deletion targeting a drive root, OS directory, or top-level user profile folder.",
                details={"shell": shell, "normalized_preview": cand[:160]},
            )

    for cand in variants:
        for rule_id, pattern, reason in _ASK_SHELL_PATTERNS:
            if pattern.search(cand):
                return SafetyDecision(
                    action="ask",
                    rule_id=rule_id,
                    reason=reason,
                    details={"shell": shell, "normalized_preview": cand[:160]},
                )

    return SafetyDecision(
        action="allow",
        rule_id="ALLOW_SHELL",
        reason="Shell command passed PreToolUse safety checks.",
        details={"shell": shell},
    )


def evaluate_file_access(path: str, operation: FileOperation) -> SafetyDecision:
    """Evaluate a filesystem read/write/delete/list target against PreToolUse rules."""
    raw = str(path or "").strip()
    if not raw:
        return SafetyDecision(
            action="deny",
            rule_id="EMPTY_PATH",
            reason="Empty file path rejected.",
            details={"operation": operation},
        )

    norm_path = normalize_windows_path(raw)
    is_sensitive, why = _is_sensitive_path(norm_path)
    if is_sensitive:
        return SafetyDecision(
            action="deny",
            rule_id="CREDENTIAL_HARVEST",
            reason=why,
            details={"operation": operation, "path": str(norm_path)},
        )

    if operation in {"delete", "write"} and _is_protected_root(norm_path):
        return SafetyDecision(
            action="deny",
            rule_id="ROOT_WIPE",
            reason=f"Blocked {operation} operation targeting protected OS or user root folder '{norm_path}'.",
            details={"operation": operation, "path": str(norm_path)},
        )

    if operation == "delete":
        return SafetyDecision(
            action="ask",
            rule_id="ASK_FILE_DELETE",
            reason=f"Deleting '{norm_path}' requires explicit user confirmation.",
            details={"operation": operation, "path": str(norm_path)},
        )

    return SafetyDecision(
        action="allow",
        rule_id="ALLOW_FILE",
        reason="File access passed PreToolUse safety checks.",
        details={"operation": operation, "path": str(norm_path)},
    )


def evaluate_tool_call(tool_name: str, args: dict[str, Any] | None = None) -> SafetyDecision:
    """Central PreToolUse dispatcher guard covering shell, file, and high-impact OS tools."""
    clean_args = dict(args or {})
    name = str(tool_name or "").strip()

    if name in _SHELL_TOOLS:
        cmd = str(clean_args.get("command") or "")
        return evaluate_shell_command(cmd, shell="powershell" if name == "run_powershell" else "shell")

    if name in _READ_FILE_TOOLS:
        target = str(clean_args.get("path") or clean_args.get("src") or clean_args.get("image_path") or "")
        if target:
            return evaluate_file_access(target, "read")

    if name in _LIST_FILE_TOOLS:
        folder = str(clean_args.get("path") or clean_args.get("folder") or "")
        if folder:
            return evaluate_file_access(folder, "list")

    if name in _WRITE_FILE_TOOLS:
        for key in ("path", "folder", "src", "dst"):
            val = str(clean_args.get(key) or "")
            if val:
                dec = evaluate_file_access(val, "write")
                if dec.action == "deny":
                    return dec
        if name in _ASK_TOOLS:
            return SafetyDecision(
                action="ask",
                rule_id=f"ASK_{name.upper()}",
                reason=f"High-impact filesystem transformation '{name}' requires confirmation.",
                details={"tool": name},
            )

    if name == "move_or_copy_path":
        src = str(clean_args.get("src") or "")
        dst = str(clean_args.get("dst") or "")
        is_copy = bool(clean_args.get("copy", False))
        src_dec = evaluate_file_access(src, "read" if is_copy else "delete")
        if src_dec.action == "deny":
            return src_dec
        dst_dec = evaluate_file_access(dst, "write")
        if dst_dec.action == "deny":
            return dst_dec
        if not is_copy and src_dec.action == "ask":
            return SafetyDecision(
                action="allow",
                rule_id="ALLOW_SAFE_MOVE",
                reason="Move source and destination validated.",
                details={"src": src, "dst": dst},
            )

    if name in _DELETE_FILE_TOOLS:
        return evaluate_file_access(str(clean_args.get("path") or ""), "delete")

    if name == "system_power":
        act = str(clean_args.get("action") or "").strip().lower()
        if act in {"sleep", "restart", "shutdown"}:
            return SafetyDecision(
                action="ask",
                rule_id="ASK_SYSTEM_POWER",
                reason=f"Power action '{act}' requires confirmation.",
                details={"action": act},
            )

    if name == "schedule_pc_power":
        act = str(clean_args.get("action") or "").strip().lower()
        if act != "cancel":
            return SafetyDecision(
                action="ask",
                rule_id="ASK_SCHEDULE_POWER",
                reason="Scheduling delayed shutdown or restart requires confirmation.",
                details={"action": act},
            )

    if name in _ASK_TOOLS:
        return SafetyDecision(
            action="ask",
            rule_id=f"ASK_{name.upper()}",
            reason=f"Tool '{name}' performs a high-impact operation and requires confirmation.",
            details={"tool": name},
        )

    return SafetyDecision(
        action="allow",
        rule_id="ALLOW_TOOL",
        reason="Tool call passed PreToolUse safety checks.",
        details={"tool": name},
    )


def _syntax_hint(message: str) -> str:
    low = message.lower()
    if "string is missing the terminator" in low or "missing terminator" in low:
        return "Check for an unclosed single (') or double (\") quote."
    if "missing closing '}'" in low or "missing closing ')'" in low:
        return "Check for an unclosed brace '{' or parenthesis '('."
    if "unexpected token" in low:
        return "Check command separators (';' or newlines) and PowerShell parameter syntax."
    return "Fix the PowerShell syntax error reported at the indicated line and column."


def preflight_powershell_ast(command: str, *, timeout_s: float = 3.0) -> PowerShellAstResult:
    """Parse PowerShell syntax read-only using Parser::ParseInput without executing code."""
    src = str(command or "")
    if not src.strip():
        return PowerShellAstResult(
            ok=False,
            line=1,
            column=1,
            message="Empty PowerShell script.",
            hint="Provide a valid PowerShell command.",
        )

    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _AST_PARSER_SCRIPT],
            input=src,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return PowerShellAstResult(
            ok=False,
            message="PowerShell AST pre-flight check timed out.",
            hint="Simplify the command or split it into smaller steps.",
        )
    except OSError as exc:
        return PowerShellAstResult(
            ok=False,
            message=f"Could not invoke PowerShell AST parser: {exc}",
            hint="Ensure Windows PowerShell is available on PATH.",
        )

    stdout = (res.stdout or "").strip()
    if res.returncode == 0 and stdout == "OK":
        return PowerShellAstResult(ok=True)

    if stdout.startswith("ERR|"):
        parts = stdout.split("|", 3)
        line = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        col = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        msg = parts[3] if len(parts) > 3 else "PowerShell syntax error."
        return PowerShellAstResult(
            ok=False,
            line=line,
            column=col,
            message=msg,
            hint=_syntax_hint(msg),
        )

    err_msg = (res.stderr or stdout or f"PowerShell parser exited with code {res.returncode}").strip()
    return PowerShellAstResult(
        ok=False,
        message=err_msg[:300],
        hint=_syntax_hint(err_msg),
    )
