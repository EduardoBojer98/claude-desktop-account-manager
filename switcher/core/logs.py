"""Logging to a private, rotating file, with anything token-shaped masked before it is written."""
from __future__ import annotations

import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .storage import ensure_private_dir

# Anthropic keys/tokens, bearer headers, JWTs, long opaque strings.
SECRET_RE = re.compile(
    r"(sk-ant-[A-Za-z0-9_\-]{8,}|(?i:bearer)\s+[A-Za-z0-9._\-]{8,}|eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-.]+"
    r"|\b[A-Za-z0-9_\-]{40,}\b)")


def redact(text: str) -> str:
    return SECRET_RE.sub("[redacted]", text)


class RedactingFormatter(logging.Formatter):
    def format(self, record):
        return redact(super().format(record))


def setup(log_dir: Path, debug: bool = False, keep: int = 3) -> Path:
    ensure_private_dir(log_dir)
    path = log_dir / "switcher.log"
    handler = RotatingFileHandler(path, maxBytes=512_000, backupCount=keep, encoding="utf-8")
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    if os.name == "posix" and path.exists():
        os.chmod(path, 0o600)
    return path


def apply(debug: bool, keep: int) -> None:
    """Change level and retention of the running log without restarting."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    for h in root.handlers:
        if isinstance(h, RotatingFileHandler):
            h.backupCount = keep
