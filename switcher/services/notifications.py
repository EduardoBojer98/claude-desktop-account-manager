"""Notifications: one policy (the user's per-kind settings) in front of a platform sink."""
from __future__ import annotations

import logging
from typing import Callable

from switcher.core.settings import NOTIFICATION_KINDS, Settings

log = logging.getLogger(__name__)

Sink = Callable[[str, str, str], None]   # (level "info"|"warning"|"error", title, body)


class Notifier:
    def __init__(self, settings: Settings, sink: Sink | None = None):
        self.settings = settings
        self.sink = sink

    def notify(self, kind: str, title: str, body: str = "", level: str = "info") -> bool:
        if kind not in NOTIFICATION_KINDS:
            raise ValueError(f"unknown notification kind {kind}")
        if not (self.settings.get("notifications_enabled") and self.settings.get(f"notify_{kind}")):
            return False
        log.info("notify %s: %s %s", kind, title, body)
        if self.sink is not None:
            self.sink(level, title, body)
        return True
