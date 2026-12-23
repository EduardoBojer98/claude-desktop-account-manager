"""Plan usage per account, as Claude Desktop recorded it. Read only: no login, no network, no estimate.

Desktop writes the percentages it shows to plan-usage-history.json in its data folder, at most every few minutes
while it runs: {"version": 2, "samples": [{"t": ms, "org": uuid, "u": {"fh": 5-hour %, "sd": 7-day %}}]}. One file can
hold several organizations. It holds no reset times.

shortcut: relies on Claude Desktop's undocumented file layout; a Desktop update can make usage unavailable.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

FILE = "plan-usage-history.json"
HOUR = 3600


@dataclass(frozen=True)
class Usage:
    at: float                  # when Desktop recorded it (seconds)
    five_hour: float | None    # percent used; None = not recorded
    seven_day: float | None
    five_hour_reset: bool      # that limit's period has certainly ended since
    seven_day_reset: bool

    def short(self) -> str:
        parts = [f"{name} " + ("reset" if reset else f"{pct:.0f}%") for name, pct, reset in
                 (("5 h", self.five_hour, self.five_hour_reset), ("7 d", self.seven_day, self.seven_day_reset))
                 if pct is not None]
        return ", ".join(parts)


def _pct(u: dict, key: str) -> float | None:
    v = u.get(key)
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def _latest(folders: list[Path]) -> dict[str, tuple[float, dict]]:
    """The newest reading of each organization, from all data folders."""
    out: dict[str, tuple[float, dict]] = {}
    for folder in folders:
        try:
            samples = json.loads((folder / FILE).read_text())["samples"]
            for s in samples:
                at, org, u = s["t"] / 1000, s["org"], s["u"]
                if isinstance(org, str) and isinstance(u, dict) and at > out.get(org, (0,))[0]:
                    out[org] = (at, u)
        except (OSError, ValueError, KeyError, TypeError):
            continue       # missing or in a form we don't know
    return out


def per_account(accounts, folders: list[Path], now: float | None = None) -> dict[str, Usage]:
    """{account id: usage}. A reading names only the organization, so accounts that share one get none."""
    now = time.time() if now is None else now
    latest = _latest(folders)
    shared = Counter(a.org_uuid for a in accounts)
    out = {}
    for a in accounts:
        if shared[a.org_uuid] > 1 or a.org_uuid not in latest:
            continue
        at, u = latest[a.org_uuid]
        five, seven = _pct(u, "fh"), _pct(u, "sd")
        if five is None and seven is None:
            continue
        out[a.id] = Usage(at, five, seven, now - at >= 5 * HOUR, now - at >= 7 * 24 * HOUR)
    return out
