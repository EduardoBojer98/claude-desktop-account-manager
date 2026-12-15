"""Account detection: combines what Desktop reports with the registry into one Snapshot."""
from __future__ import annotations

import logging

from .models import AccountView, Snapshot
from .registry import AccountRegistry

log = logging.getLogger(__name__)


class AccountDetector:
    def __init__(self, platform, registry: AccountRegistry):
        self.platform = platform
        self.registry = registry

    def snapshot(self) -> Snapshot:
        problems: list[str] = []
        desktop = self.platform.desktop_status()
        active = self.platform.active_identity()
        known = self.platform.known_accounts()
        if self.platform.claude_data_dir() is None or not self.platform.claude_data_dir().is_dir():
            problems.append("Claude Desktop data folder not found")

        if active is not None:
            self.registry.mark_seen(active.account_uuid, active.org_uuid)
            cli = self.platform.cli_profile()
            if cli is not None:
                # Only the same account: the CLI may be signed in to a different one.
                self.registry.enrich_from_cli(cli.account_uuid, cli.email, cli.org_name, cli.billing_type)

        views: list[AccountView] = []
        for a in self.registry.accounts:
            is_active = active is not None and a.account_uuid == active.account_uuid
            state = "active" if is_active else ("available" if a.verified else "unverified")
            views.append(AccountView(a.id, a.nickname, a.account_uuid, state,
                                     known.get(a.account_uuid, 0) if a.account_uuid else 0, a))
        registered = {a.account_uuid for a in self.registry.accounts if a.account_uuid}
        extra = set(known) - registered
        if active is not None and active.account_uuid not in registered:
            extra.add(active.account_uuid)
        for u in sorted(extra):
            is_active = active is not None and u == active.account_uuid
            views.append(AccountView(f"uuid:{u}", "Unnamed account", u,
                                     "active" if is_active else "unregistered", known.get(u, 0)))

        active_view = next((v for v in views if v.state == "active"), None)
        return Snapshot(desktop, active, active_view, tuple(views), tuple(problems))
