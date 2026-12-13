"""
HeyNova Observability Module
Provides structured logging, metrics tracing, and performance monitoring.
All logs go to %LOCALAPPDATA%\\HeyNova\\logs\\ (Windows) or ~/.local/share/HeyNova/logs/ (Linux/macOS).
"""

from __future__ import annotations

import atexit
import logging
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heynova.config import get_data_dir
from heynova.logging_setup import configure_logging, install_crash_hooks


# Global logger registry
_LOGGERS: dict[str, logging.Logger] = {}
_LOG_DIR: Path | None = None
_INITIALIZED = False
_INIT_LOCK = threading.Lock()


def _get_log_dir() -> Path:
    """Get the log directory, creating it if necessary."""
    global _LOG_DIR
    if _LOG_DIR is None:
        _LOG_DIR = get_data_dir() / "logs"
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
    return _LOG_DIR


def init_logging(level: int = logging.INFO) -> None:
    """Initialize the global logging system with secret redaction and crash hooks."""
    global _INITIALIZED, _LOG_DIR

    with _INIT_LOCK:
        if _INITIALIZED:
            return

        _LOG_DIR = configure_logging(level=level)
        install_crash_hooks()
        _INITIALIZED = True

        logger = get_logger("heynova.observability")
        logger.info("HeyNova observability initialized")
        logger.info(f"Log directory: {_LOG_DIR}")
        logger.info(f"Python: {sys.version}")
        logger.info(f"Platform: {sys.platform}")


def get_logger(name: str) -> logging.Logger:
    """Get a logger by name, creating it if necessary."""
    if name not in _LOGGERS:
        if not _INITIALIZED:
            init_logging()
        _LOGGERS[name] = logging.getLogger(name)
    return _LOGGERS[name]


# Convenience loggers for core modules
def app_log() -> logging.Logger:
    return get_logger("heynova.app")

def agent_log() -> logging.Logger:
    return get_logger("heynova.agent")

def updater_log() -> logging.Logger:
    return get_logger("heynova.updater")

def storage_log() -> logging.Logger:
    return get_logger("heynova.storage")

def llm_log() -> logging.Logger:
    return get_logger("heynova.llm")

def commands_log() -> logging.Logger:
    return get_logger("heynova.commands")

def audio_log() -> logging.Logger:
    return get_logger("heynova.audio")

def voice_log() -> logging.Logger:
    return get_logger("heynova.voice")

def ui_log() -> logging.Logger:
    return get_logger("heynova.ui")


@dataclass
class TurnTrace:
    """Trace data for a single voice interaction turn."""
    turn_id: str
    started_at: float = field(default_factory=time.perf_counter)
    stt_ms: float = 0.0
    route_ms: float = 0.0
    llm_ttft_ms: float = 0.0  # Time to first token
    tool_ms: float = 0.0
    tts_ms: float = 0.0
    total_ms: float = 0.0
    provider: str = ""
    model: str = ""
    tools_called: list[str] = field(default_factory=list)
    error: str | None = None

    def finish(self) -> None:
        self.total_ms = (time.perf_counter() - self.started_at) * 1000

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "stt_ms": round(self.stt_ms, 2),
            "route_ms": round(self.route_ms, 2),
            "llm_ttft_ms": round(self.llm_ttft_ms, 2),
            "tool_ms": round(self.tool_ms, 2),
            "tts_ms": round(self.tts_ms, 2),
            "total_ms": round(self.total_ms, 2),
            "provider": self.provider,
            "model": self.model,
            "tools_called": self.tools_called,
            "error": self.error,
        }


class TurnTracer:
    """Lightweight tracer for measuring voice interaction pipeline performance."""

    def __init__(self) -> None:
        self._current_trace: TurnTrace | None = None
        self._lock = threading.Lock()
        self._trace_logger = get_logger("heynova.trace")

    def start_turn(self, turn_id: str | None = None) -> TurnTrace:
        """Start a new turn trace."""
        with self._lock:
            if turn_id is None:
                turn_id = f"turn_{int(time.time() * 1000)}"
            self._current_trace = TurnTrace(turn_id=turn_id)
            return self._current_trace

    def get_current(self) -> TurnTrace | None:
        """Get the current active trace."""
        with self._lock:
            return self._current_trace

    def end_turn(self) -> TurnTrace | None:
        """End the current turn and log the trace."""
        with self._lock:
            trace = self._current_trace
            if trace:
                trace.finish()
                self._trace_logger.info(
                    "Turn completed",
                    extra={"trace": trace.to_dict()},
                )
                self._current_trace = None
            return trace

    @contextmanager
    def measure(self, trace: TurnTrace, attr: str):
        """Context manager to measure a specific phase."""
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed = (time.perf_counter() - start) * 1000
            setattr(trace, attr, elapsed)


# Global tracer instance
_tracer = TurnTracer()


def get_tracer() -> TurnTracer:
    """Get the global turn tracer."""
    return _tracer


@contextmanager
def trace_phase(name: str, trace: TurnTrace | None = None):
    """Context manager to trace a named phase."""
    tracer = get_tracer()
    if trace is None:
        trace = tracer.get_current()
    if trace is None:
        trace = tracer.start_turn()
    start = time.perf_counter()
    try:
        yield trace
    finally:
        elapsed = (time.perf_counter() - start) * 1000
        get_logger("heynova.trace").debug(f"Phase {name}: {elapsed:.2f}ms")


def log_exception(logger: logging.Logger, msg: str, *args, **kwargs) -> None:
    """Log an exception with full traceback."""
    logger.exception(msg, *args, **kwargs)


# Initialize on import
init_logging()