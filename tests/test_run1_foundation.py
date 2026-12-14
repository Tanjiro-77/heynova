"""Run 1 Foundation Verification Tests for HeyNova v3.0 (Windows-only)."""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path
import sys
import threading
import uuid

import pytest

from heynova.agent import NovaAgent, TOOL_DECLARATIONS
from heynova.logging_setup import (
    LOG_BACKUP_COUNT,
    LOG_MAX_BYTES,
    SecretRedactionFilter,
    configure_logging,
    flush_logs,
    install_crash_hooks,
    redact_secrets,
)
from heynova.win_boot import (
    MIN_WINDOWS_BUILD,
    DpiAwarenessResult,
    SingleInstanceMutex,
    UnsupportedPlatformError,
    WindowsBuildInfo,
    detect_windows_build,
    enable_per_monitor_dpi_v2,
    ensure_windows_platform,
    parse_cli_flags,
)


def test_windows_platform_and_build_capabilities() -> None:
    ensure_windows_platform("win32")
    with pytest.raises(UnsupportedPlatformError):
        ensure_windows_platform("linux")
    with pytest.raises(UnsupportedPlatformError):
        ensure_windows_platform("darwin")

    info = detect_windows_build()
    assert isinstance(info, WindowsBuildInfo)
    assert info.major >= 10
    assert info.build > 0
    assert info.meets_min_build is (info.build >= MIN_WINDOWS_BUILD)
    assert info.supports_exclude_from_capture is info.meets_min_build

    legacy = detect_windows_build((10, 0, 18363))
    assert legacy.meets_min_build is False
    assert legacy.supports_exclude_from_capture is False

    supported = detect_windows_build((10, 0, 19041))
    assert supported.meets_min_build is True
    assert supported.supports_exclude_from_capture is True


def test_dpi_awareness_returns_structured_result() -> None:
    dpi = enable_per_monitor_dpi_v2()
    assert isinstance(dpi, DpiAwarenessResult)
    assert dpi.enabled is True
    assert dpi.mode in {"per_monitor_v2", "per_monitor_v1"}


def test_cli_flags_quiet_launch_and_passthrough() -> None:
    flags = parse_cli_flags(["--heynova-quiet-launch", "--setup", "--custom-qt-flag=1"])
    assert flags.quiet_launch is True
    assert flags.setup_mode is True
    assert flags.mcp_mode is False
    assert "--custom-qt-flag=1" in flags.remaining_args

    mcp_flags = parse_cli_flags(["--mcp"])
    assert mcp_flags.mcp_mode is True
    assert mcp_flags.quiet_launch is False


def test_single_instance_mutex_blocks_duplicate_and_releases() -> None:
    mutex_name = f"Local\\HeyNova_Test_{uuid.uuid4().hex}"
    first = SingleInstanceMutex(mutex_name)
    second = SingleInstanceMutex(mutex_name)
    third = SingleInstanceMutex(mutex_name)

    try:
        assert first.acquire() is True
        assert first.is_owner is True
        assert second.acquire() is False
        assert second.is_owner is False
    finally:
        second.release()
        first.release()

    assert first.is_owner is False
    try:
        assert third.acquire() is True
        assert third.is_owner is True
    finally:
        third.release()


def test_rotating_logger_utf8_and_secret_redaction(tmp_path: Path) -> None:
    log_dir = configure_logging(log_dir=tmp_path, level=logging.DEBUG, force=True)
    assert log_dir == tmp_path

    root = logging.getLogger()
    file_handlers = [
        h for h in root.handlers if isinstance(h, logging.handlers.RotatingFileHandler)
    ]
    assert len(file_handlers) == 2
    for fh in file_handlers:
        assert fh.maxBytes == LOG_MAX_BYTES == 5 * 1024 * 1024
        assert fh.backupCount == LOG_BACKUP_COUNT == 3
        assert fh.encoding == "utf-8"
        assert any(isinstance(f, SecretRedactionFilter) for f in fh.filters)

    sample_openai = "sk-proj-testOpenAIKey1234567890abcd"
    sample_anthropic = "sk-ant-api03-testAnthropicKey12345678"
    sample_gemini = "AIzaSyTestGeminiKey1234567890abcdefg"
    sample_groq = "gsk_TestGroqSecretKey1234567890abcdef"
    sample_bearer = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test"
    sample_dpapi = "dpapi-v1:AQAAANCMnd8BFdERjHoAwE/Cl+sBAAAAtest"

    test_logger = logging.getLogger("heynova.test.redaction")
    test_logger.info(
        "UTF-8 check: नमस्ते · مرحبا · اردو | %s | %s | %s | %s | %s | %s",
        sample_openai,
        sample_anthropic,
        sample_gemini,
        sample_groq,
        sample_bearer,
        sample_dpapi,
    )
    test_logger.error("Header test x-api-key: supersecretvalue123")
    flush_logs()

    log_text = (tmp_path / "heynova.log").read_text(encoding="utf-8")
    err_text = (tmp_path / "heynova_errors.log").read_text(encoding="utf-8")

    assert "नमस्ते" in log_text
    assert "اردو" in log_text
    for secret in (
        sample_openai,
        sample_anthropic,
        sample_gemini,
        sample_groq,
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test",
        "AQAAANCMnd8BFdERjHoAwE/Cl+sBAAAAtest",
        "supersecretvalue123",
    ):
        assert secret not in log_text
        assert secret not in err_text

    assert "[REDACTED]" in log_text
    assert "dpapi-v1:[REDACTED]" in log_text
    assert "Bearer [REDACTED]" in log_text
    assert "supersecretvalue123" not in err_text
    assert redact_secrets("Authorization: Bearer abcdef123456") == "Authorization: Bearer [REDACTED]"


def test_crash_hooks_capture_sys_and_thread_exceptions(tmp_path: Path) -> None:
    configure_logging(log_dir=tmp_path, level=logging.DEBUG, force=True)
    prev_sys_hook = sys.excepthook
    prev_thread_hook = threading.excepthook
    install_crash_hooks(force=True)
    try:
        # Verify sys.excepthook logs and redacts exceptions cleanly
        try:
            raise RuntimeError("Crash secret leak AIzaSyCrashTestKey123456789012345")
        except RuntimeError:
            exc_type, exc_val, exc_tb = sys.exc_info()
            assert exc_type is not None and exc_val is not None
            sys.excepthook(exc_type, exc_val, exc_tb)

        # Verify threading.excepthook logs worker thread failures cleanly
        def _boom() -> None:
            raise ValueError("Thread crash sk-ant-api03-ThreadLeakSecret999999")

        t = threading.Thread(target=_boom, name="run1-crash-test")
        t.start()
        t.join(timeout=3.0)
        flush_logs()
    finally:
        sys.excepthook = prev_sys_hook
        threading.excepthook = prev_thread_hook

    err_text = (tmp_path / "heynova_errors.log").read_text(encoding="utf-8")
    assert "Unhandled exception (main-thread)" in err_text
    assert "Unhandled exception (thread:run1-crash-test)" in err_text
    assert "AIzaSyCrashTestKey123456789012345" not in err_text
    assert "sk-ant-api03-ThreadLeakSecret999999" not in err_text


def test_agent_tool_registry_loads_without_regressions() -> None:
    import heynova.app as app_mod

    assert callable(app_mod.main)
    assert NovaAgent is not None
    assert len(TOOL_DECLARATIONS) >= 170
    names = [tool["name"] for tool in TOOL_DECLARATIONS]
    assert len(names) == len(set(names))
    assert "run_powershell" in names
    assert "start_meeting_copilot" in names
    assert "teach_me_step_by_step" in names
    assert "soul_memory" in names
    assert "manage_background_task" in names
    assert "manage_routine" in names
    assert "manage_skills" in names
    assert "world_briefing" in names
    assert "discover_tools" in names
