"""Structured, dependency-free logging for the Scrapling studio.

All loggers live under the ``scrapling_studio`` hierarchy and share a single
handler attached to the package logger, so importing a collector never grows
the handler list.  ``STUDIO_LOG_LEVEL`` (``DEBUG``, ``INFO``, ``WARNING``,
``ERROR``, ...) sets the default level; :func:`configure_logging` overrides it
at runtime and can switch the output to one JSON object per line for piping
into log shippers.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
from datetime import datetime, timezone
from typing import Any

__all__ = ["configure_logging", "get_logger"]

_STUDIO_LOGGER_NAME = "scrapling_studio"
_TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_TIME_FORMAT = "%H:%M:%S"
_DEFAULT_HANDLER_FLAG = "_studio_default_handler"

_INIT_LOCK = threading.RLock()
_CONFIGURED = False


class _JsonFormatter(logging.Formatter):
    """One compact JSON object per line: time, level, logger, message."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="seconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def _text_formatter() -> logging.Formatter:
    return logging.Formatter(_TEXT_FORMAT, datefmt=_TIME_FORMAT)


def _studio_logger() -> logging.Logger:
    logger = logging.getLogger(_STUDIO_LOGGER_NAME)
    logger.propagate = False
    return logger


def _resolve_level() -> int:
    raw = os.environ.get("STUDIO_LOG_LEVEL", "").strip().upper()
    level = getattr(logging, raw, None) if raw else None
    return level if isinstance(level, int) else logging.INFO


def _ensure_default_handler(logger: logging.Logger) -> logging.Handler:
    """Attach the shared stderr handler exactly once and return it."""
    for handler in logger.handlers:
        if getattr(handler, _DEFAULT_HANDLER_FLAG, False):
            return handler
    handler = logging.StreamHandler(sys.stderr)
    handler.set_name("scrapling-studio-stderr")
    handler.setFormatter(_text_formatter())
    setattr(handler, _DEFAULT_HANDLER_FLAG, True)
    logger.addHandler(handler)
    return handler


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced logger, creating the shared handler at most once."""
    if name == _STUDIO_LOGGER_NAME or name.startswith(_STUDIO_LOGGER_NAME + "."):
        logger_name = name
    else:
        logger_name = f"{_STUDIO_LOGGER_NAME}.{name}"
    logger = logging.getLogger(logger_name)
    studio = _studio_logger()
    with _INIT_LOCK:
        if not _CONFIGURED:
            studio.setLevel(_resolve_level())
        _ensure_default_handler(studio)
    return logger


def configure_logging(verbose: bool = False, quiet: bool = False, json_mode: bool = False) -> None:
    """Configure the studio logger hierarchy.

    Args:
        verbose: emit ``DEBUG`` records (highest priority).
        quiet: emit only ``ERROR`` and above.
        json_mode: format every record as a single JSON line.
    """
    global _CONFIGURED

    if verbose:
        level = logging.DEBUG
    elif quiet:
        level = logging.ERROR
    else:
        level = _resolve_level()

    formatter: logging.Formatter = _JsonFormatter() if json_mode else _text_formatter()
    studio = _studio_logger()
    with _INIT_LOCK:
        _ensure_default_handler(studio)
        studio.setLevel(level)
        for handler in studio.handlers:
            handler.setFormatter(formatter)
            # Filtering happens on the logger so repeated calls can re-widen the level.
            handler.setLevel(logging.NOTSET)
        _CONFIGURED = True
