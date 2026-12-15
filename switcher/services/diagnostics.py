"""Diagnostics export: what a bug report needs, never credentials. Emails are masked; everything is redacted."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

from switcher.core.logs import redact

EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")


def mask(text: str) -> str:
    """Secrets redacted, emails masked, your home folder shown as ~ (it holds your user name)."""
    home = str(Path.home())
    text = EMAIL_RE.sub(r"\1***@\2", redact(text))
    return text.replace(home, "~") if len(home) > 1 else text


def build(status: dict, settings: dict, history: list[dict], log_path: Path) -> str:
    """The exact text export() writes, so it can be shown before saving."""
    try:
        log_tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
    except OSError:
        log_tail = []
    report = {"created": datetime.now().astimezone().isoformat(timespec="seconds"), "status": status,
              "settings": settings, "history": history[:50], "log_tail": log_tail}
    return mask(json.dumps(report, indent=2, default=str))


def export(out_dir: Path, text: str) -> Path:
    """Saves exactly the report from build() that the user reviewed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"diagnostics-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    return path
