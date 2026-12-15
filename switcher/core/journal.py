"""Append-only record of every switch transition (journal.jsonl). The source for history and recovery."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .models import now_iso
from .storage import ensure_private_dir

TERMINAL_NAMES = {"COMPLETED", "FAILED", "CANCELLED", "INCONCLUSIVE"}
MAX_BYTES = 1_000_000


class Journal:
    def __init__(self, path: Path):
        self.path = path

    def append(self, op_id: str, state: str, **data) -> None:
        ensure_private_dir(self.path.parent)
        rec = {"op": op_id, "at": now_iso(), "state": state, **data}
        new = not self.path.exists()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if new and os.name == "posix":
            os.chmod(self.path, 0o600)
        if self.path.stat().st_size > MAX_BYTES:
            lines = self.path.read_text(encoding="utf-8").splitlines()[-500:]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(tmp, self.path)

    def records(self) -> list[dict]:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        out = []
        for line in text.splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue  # a torn last line after a crash
            if isinstance(r, dict) and "op" in r and "state" in r:
                out.append(r)
        return out

    def unfinished(self) -> list[dict]:
        """Last record of every switch that never reached COMPLETED / FAILED / CANCELLED."""
        last: dict[str, dict] = {}
        for r in self.records():
            last[r["op"]] = r
        return [r for r in last.values() if r["state"] not in TERMINAL_NAMES]
