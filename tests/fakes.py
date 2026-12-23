"""Isolated test data: a fake Claude Desktop folder under a temp dir, never the real one."""
import json
import tempfile
from pathlib import Path

from switcher.core.models import DesktopStatus
from switcher.platform.base import IMPLEMENTED, Capability, Platform
from switcher.platform.linux import LinuxPlatform

A = "aaaaaaaa-0000-4000-8000-000000000001"
B = "bbbbbbbb-0000-4000-8000-000000000002"
C = "c0ffee00-1111-4222-8333-444455556666"
ORG = "00000000-0000-4000-8000-0000000000aa"


class FakePlatform(Platform):
    name = "fake"

    def __init__(self, root: Path):
        super().__init__(home=root / "home")
        self.root = root
        self.running = True
        (root / "home").mkdir(parents=True, exist_ok=True)
        self.data.mkdir(parents=True, exist_ok=True)
        self.autostart = False

    @property
    def data(self) -> Path:
        return self.root / "Claude"

    def claude_data_dir(self):
        return self.data

    def app_config_dir(self):
        return self.root / "app"

    def desktop_status(self):
        return DesktopStatus(self.running, 1 if self.running else None, "running" if self.running else "closed")

    def autostart_enabled(self):
        return self.autostart

    def set_autostart(self, enabled, command):
        self.autostart = enabled
        self.autostart_cmd = list(command)

    def autostart_method(self):
        return "fake autostart"

    def capabilities(self):
        return {"desktop_detection": Capability(IMPLEMENTED)}

    exchange = LinuxPlatform.exchange

    # helpers to shape the fake Desktop
    def sign_in(self, account, org=ORG, signed_in=True):
        c = {"lastKnownAccountUuid": account, "lastActiveOrgUuid": org}
        if signed_in is not None:
            c["windowSizeWasSignedIn"] = signed_in
        (self.data / "config.json").write_text(json.dumps(c))

    def save_login(self, account, org=ORG, signed_in=True):
        """A waiting data folder, as an earlier switch leaves it."""
        d = self.root / "Claude-accounts" / account
        d.mkdir(parents=True)
        (d / "config.json").write_text(json.dumps({"lastKnownAccountUuid": account, "lastActiveOrgUuid": org,
                                                   "windowSizeWasSignedIn": signed_in}))
        (d / "Cookies").write_text(f"login of {account}")
        return d

    def add_sessions(self, account, n, org=ORG):
        d = self.data / "claude-code-sessions" / account / org
        d.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            (d / f"local_{account[:4]}{i}.json").write_text("{}")

    def set_cli(self, account, email="cli@example.com"):
        (self.home / ".claude.json").write_text(json.dumps({"oauthAccount": {
            "accountUuid": account, "emailAddress": email, "organizationName": "Org", "billingType": "stripe"}}))


def tmpdir(test):
    t = tempfile.TemporaryDirectory()
    test.addCleanup(t.cleanup)
    return Path(t.name)
