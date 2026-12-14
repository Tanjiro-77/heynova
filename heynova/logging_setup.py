"""Production rotating logger with secret redaction and global crash hooks."""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path
import re
import sys
import threading
import traceback
from typing import Any

from heynova.config import get_data_dir

LOG_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per file
LOG_BACKUP_COUNT = 3

_INIT_LOCK = threading.Lock()
_CONFIGURED_LOG_DIR: Path | None = None
_CRASH_HOOKS_INSTALLED = False
_ORIGINAL_SYS_EXCEPTHOOK = sys.excepthook
_ORIGINAL_THREADING_EXCEPTHOOK = threading.excepthook

_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Encrypted DPAPI blobs
    (re.compile(r"dpapi-v1:(?!\[REDACTED\])[A-Za-z0-9+/=_-]+"), "dpapi-v1:[REDACTED]"),
    # Bearer tokens
    (re.compile(r"(?i)\b(Bearer)\s+(?!\[REDACTED\])[A-Za-z0-9._~+/=-]{8,}"), r"\1 [REDACTED]"),
    # Anthropic / OpenAI / OpenRouter sk-* keys
    (
        re.compile(
            r"\bsk-(?!\[REDACTED\])(?:proj-|ant-[A-Za-z0-9_-]*|or-v1-|live-|svcacct-)?[A-Za-z0-9_-]{12,}"
        ),
        "sk-[REDACTED]",
    ),
    # Google Gemini / GCP API keys
    (re.compile(r"\bAIza(?!\[REDACTED\])[0-9A-Za-z_-]{20,}"), "AIza[REDACTED]"),
    # Groq API keys
    (re.compile(r"\bgsk_(?!\[REDACTED\])[0-9A-Za-z]{20,}"), "gsk_[REDACTED]"),
    # xAI / Perplexity keys
    (re.compile(r"\bxai-(?!\[REDACTED\])[A-Za-z0-9_-]{16,}"), "xai-[REDACTED]"),
    (re.compile(r"\bpplx-(?!\[REDACTED\])[A-Za-z0-9_-]{16,}"), "pplx-[REDACTED]"),
    # Common auth headers & key/token fields (skipping Bearer & already-redacted values)
    (
        re.compile(
            r"(?i)\b(authorization|x-api-key|x-goog-api-key|x-stonic-voice-token|"
            r"api[_-]?key|access[_-]?token|refresh[_-]?token|secret[_-]?key|client[_-]?secret)"
            r'(\s*[:=]\s*)(["\']?)(?!Bearer\b)(?!\[REDACTED\])([^\s"\'\n\r,;}\]]{6,})\3'
        ),
        r"\1\2\3[REDACTED]\3",
    ),
)


def redact_secrets(text: str) -> str:
    """Mask API keys, bearer tokens, DPAPI blobs, and auth headers in log text."""
    if not text:
        return text
    masked = text
    for pattern, replacement in _REDACTION_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {k: _redact_value(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return tuple(_redact_value(v) for v in value)
    if isinstance(value, list):
        return [_redact_value(v) for v in value]
    return value


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips sensitive credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            record.args = _redact_value(record.args)
        if record.exc_text:
            record.exc_text = redact_secrets(record.exc_text)
        return True


class RedactingFormatter(logging.Formatter):
    """Formatter guaranteeing formatted messages and tracebacks are scrubbed before disk write."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_secrets(super().format(record))


def default_log_dir() -> Path:
    """Return `%LOCALAPPDATA%\\HeyNova\\logs` (creating it if absent), falling back to tempdir if read-only."""
    import tempfile

    log_dir = get_data_dir() / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        return log_dir
    except OSError:
        fallback = Path(tempfile.gettempdir()) / "HeyNova" / "logs"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def configure_logging(
    *,
    log_dir: Path | None = None,
    level: int = logging.INFO,
    console_level: int = logging.WARNING,
    force: bool = False,
) -> Path:
    """Configure rotating UTF-8 log files with SecretRedactionFilter."""
    global _CONFIGURED_LOG_DIR
    import tempfile

    with _INIT_LOCK:
        target_dir = Path(log_dir) if log_dir is not None else default_log_dir()
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            target_dir = Path(tempfile.gettempdir()) / "HeyNova" / "logs"
            target_dir.mkdir(parents=True, exist_ok=True)

        if _CONFIGURED_LOG_DIR is not None and not force:
            return _CONFIGURED_LOG_DIR

        root_logger = logging.getLogger()
        root_logger.setLevel(level)

        for handler in list(root_logger.handlers):
            root_logger.removeHandler(handler)
            try:
                handler.close()
            except OSError:
                pass

        redactor = SecretRedactionFilter()
        file_formatter = RedactingFormatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        console_formatter = RedactingFormatter("%(levelname)s %(name)s: %(message)s")

        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(console_level)
        console_handler.setFormatter(console_formatter)
        console_handler.addFilter(redactor)
        root_logger.addHandler(console_handler)

        try:
            main_file_handler = logging.handlers.RotatingFileHandler(
                target_dir / "heynova.log",
                maxBytes=LOG_MAX_BYTES,
                backupCount=LOG_BACKUP_COUNT,
                encoding="utf-8",
            )
            main_file_handler.setLevel(logging.DEBUG)
            main_file_handler.setFormatter(file_formatter)
            main_file_handler.addFilter(redactor)
            root_logger.addHandler(main_file_handler)

            error_file_handler = logging.handlers.RotatingFileHandler(
                target_dir / "heynova_errors.log",
                maxBytes=LOG_MAX_BYTES,
                backupCount=LOG_BACKUP_COUNT,
                encoding="utf-8",
            )
            error_file_handler.setLevel(logging.ERROR)
            error_file_handler.setFormatter(file_formatter)
            error_file_handler.addFilter(redactor)
            root_logger.addHandler(error_file_handler)
        except OSError:
            target_dir = Path(tempfile.gettempdir()) / "HeyNova" / "logs"
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                fb_handler = logging.handlers.RotatingFileHandler(
                    target_dir / "heynova.log",
                    maxBytes=LOG_MAX_BYTES,
                    backupCount=LOG_BACKUP_COUNT,
                    encoding="utf-8",
                )
                fb_handler.setLevel(logging.DEBUG)
                fb_handler.setFormatter(file_formatter)
                fb_handler.addFilter(redactor)
                root_logger.addHandler(fb_handler)
            except OSError:
                pass

        _CONFIGURED_LOG_DIR = target_dir
        logging.getLogger("heynova.logging").info(
            "Logging initialized at %s (maxBytes=%d, backups=%d)",
            target_dir,
            LOG_MAX_BYTES,
            LOG_BACKUP_COUNT,
        )
        return target_dir


def flush_logs() -> None:
    """Flush all root logging handlers safely."""
    for handler in logging.getLogger().handlers:
        try:
            handler.flush()
        except OSError:
            pass


def _log_unhandled_exception(
    context: str,
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_tb: Any,
) -> None:
    formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    crash_logger = logging.getLogger("heynova.crash")
    crash_logger.critical("Unhandled exception (%s):\n%s", context, redact_secrets(formatted))
    flush_logs()


def install_crash_hooks(*, force: bool = False) -> None:
    """Install global sys.excepthook and threading.excepthook crash guards."""
    global _CRASH_HOOKS_INSTALLED

    with _INIT_LOCK:
        if _CRASH_HOOKS_INSTALLED and not force:
            return

        def _sys_hook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: Any) -> None:
            if issubclass(exc_type, KeyboardInterrupt):
                _ORIGINAL_SYS_EXCEPTHOOK(exc_type, exc_value, exc_tb)
                return
            _log_unhandled_exception("main-thread", exc_type, exc_value, exc_tb)

        def _thread_hook(args: threading.ExceptHookArgs) -> None:
            if issubclass(args.exc_type, KeyboardInterrupt):
                _ORIGINAL_THREADING_EXCEPTHOOK(args)
                return
            thread_name = args.thread.name if args.thread is not None else "unknown-thread"
            _log_unhandled_exception(
                f"thread:{thread_name}",
                args.exc_type,
                args.exc_value,
                args.exc_traceback,
            )

        sys.excepthook = _sys_hook
        threading.excepthook = _thread_hook
        _CRASH_HOOKS_INSTALLED = True
