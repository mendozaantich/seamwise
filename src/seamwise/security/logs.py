# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Structured logging: one JSON object per line, with personal data masked before it is written.

Operational events (requests, commands, integrity checks) go to the `seamwise` logger. Case content
never does: the masking below is a second line of defence, not a licence to log case data. Keys that
name people or free text are replaced, and e-mail addresses, phone numbers and bearer tokens found in
any string value are redacted (OWASP Logging Cheat Sheet; NIST SP 800-92)."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import datetime, timezone
from typing import Any

LOGGER_NAME = "seamwise"
REDACTED = "[redacted]"

# Keys whose values are personal or free text: masked whatever their content.
SENSITIVE_KEYS = frozenset(
    {
        "actor",
        "author",
        "approver",
        "description",
        "email",
        "name",
        "notes",
        "owner",
        "phone",
        "recorder",
        "reporter",
        "requester",
        "reviewer",
        "authorization",
        "password",
        "secret",
        "token",
    }
)
_PATTERNS = (
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),  # e-mail
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),  # bearer token
    re.compile(r"\+?\d[\d\s().-]{7,}\d"),  # phone-like digit runs
)
_STD_ATTRS = frozenset(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}


def mask(value: Any, key: str = "") -> Any:
    """Return a copy of `value` with sensitive keys and personal patterns redacted."""
    if key.lower() in SENSITIVE_KEYS:
        return REDACTED
    if isinstance(value, dict):
        return {k: mask(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v) for v in value]
    if isinstance(value, str):
        for pat in _PATTERNS:
            value = pat.sub(REDACTED, value)
    return value


class JsonFormatter(logging.Formatter):
    """Formats a record as one JSON line: time (UTC), level, logger, event and masked extra fields."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": mask(record.getMessage()),
        }
        for k, v in record.__dict__.items():
            if k not in _STD_ATTRS and not k.startswith("_"):
                entry[k] = mask(v, k)
        if record.exc_info and record.exc_info[0] is not None:
            entry["error"] = record.exc_info[0].__name__  # type only: messages may carry data
        return json.dumps(entry, ensure_ascii=False, sort_keys=True, default=str)


def configure(level: str = "INFO", stream: Any = None) -> logging.Logger:
    """Attach a JSON handler to the `seamwise` logger (idempotent) and return it."""
    log = logging.getLogger(LOGGER_NAME)
    log.setLevel(level.upper())
    for h in list(log.handlers):
        if getattr(h, "_seamwise_json", False):
            log.removeHandler(h)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    handler._seamwise_json = True  # type: ignore[attr-defined]
    log.addHandler(handler)
    log.propagate = False
    return log


def get_logger(child: str = "") -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{child}" if child else LOGGER_NAME)
