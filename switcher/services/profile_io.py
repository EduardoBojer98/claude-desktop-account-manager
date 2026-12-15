"""Export and import app preferences and account profiles (JSON, documented in docs/EXPORT-FORMAT.md).

Exported: profile names, descriptions, colours, icons, email labels, order, default, the account UUID a
profile is linked to, and app preferences. Never exported: credentials, tokens, cookies, session contents,
verification times, paths, history or logs.

Import never creates identity: a profile is linked to a UUID only if it already was, or if Claude Desktop on
this computer has that account and no profile has it yet. Otherwise it arrives as pending verification.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from switcher import __version__
from switcher.core.models import is_uuid
from switcher.core.registry import AccountRegistry, RegistryError
from switcher.core.settings import DEFAULTS, Settings, validate

FORMAT = "claude-desktop-account-manager/profiles"
OLD_FORMATS = ("claude-account-switcher/profiles",)   # exports from before 0.2.0
VERSION = 1
NOT_EXPORTED = {"last_page", "schema", "onboarding_done"}
MAX_PROFILES = 50


def export(registry: AccountRegistry, settings: Settings) -> dict:
    return {
        "format": FORMAT, "version": VERSION, "app_version": __version__,
        "exported": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "settings": {k: v for k, v in settings.all().items() if k not in NOT_EXPORTED},
        "profiles": [{"name": a.nickname, "description": a.description, "color": a.color, "icon": a.icon,
                      "email": a.email if a.email_source == "user" else None, "default": a.is_default,
                      "account_uuid": a.account_uuid} for a in registry.accounts],
    }


@dataclass
class Change:
    action: str            # "update" | "create" | "skip"
    name: str
    detail: str
    profile: dict = field(default_factory=dict)
    target_id: str | None = None      # existing profile to update
    link_uuid: str | None = None      # for "create": only a UUID detected here and not registered yet


@dataclass
class ImportPlan:
    settings: dict = field(default_factory=dict)          # key -> new value (only those that change)
    setting_notes: list = field(default_factory=list)     # ignored keys and invalid values, in words
    profiles: list = field(default_factory=list)          # Change
    default: str | None = None                            # imported profile name marked default

    def summary(self) -> list[str]:
        out = [f"Setting {k}: {v!r}" for k, v in self.settings.items()]
        out += [f"{c.action.capitalize()} profile {c.name}: {c.detail}" for c in self.profiles]
        return out + self.setting_notes


def read(path: Path) -> dict:
    if path.stat().st_size > 1_000_000:
        raise ValueError("file is too large to be a profile export")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") not in (FORMAT, *OLD_FORMATS):
        raise ValueError("not a Claude Desktop Account Manager profiles export")
    if data.get("version") != VERSION:
        raise ValueError(f"export version {data.get('version')!r} is not supported (this app reads {VERSION})")
    return data


def plan(data: dict, registry: AccountRegistry, settings: Settings, detected_uuids: set[str]) -> ImportPlan:
    """What an import would change. Raises ValueError for a malformed file; never changes anything."""
    p = ImportPlan()
    raw = data.get("settings", {})
    if not isinstance(raw, dict):
        raise ValueError("settings must be an object")
    for key, value in raw.items():
        if key in NOT_EXPORTED or key not in DEFAULTS:
            p.setting_notes.append(f"Ignored unknown setting {key!r}")
            continue
        try:
            value = validate(key, value)
        except ValueError as e:
            p.setting_notes.append(f"Ignored {key}: {e}")
            continue
        if value != settings.get(key):
            p.settings[key] = value

    profiles = data.get("profiles", [])
    if not isinstance(profiles, list) or len(profiles) > MAX_PROFILES:
        raise ValueError(f"profiles must be a list of at most {MAX_PROFILES}")
    seen_names, seen_uuids = set(), set()
    for raw_p in profiles:
        if not isinstance(raw_p, dict) or not isinstance(raw_p.get("name"), str) or not raw_p["name"].strip():
            raise ValueError("every profile needs a name")
        prof = {k: raw_p.get(k) for k in ("name", "description", "color", "icon", "email")}
        for k in ("description", "color", "icon"):
            prof[k] = prof[k] if isinstance(prof[k], str) else ""
        prof["email"] = prof["email"] if isinstance(prof["email"], str) and prof["email"] else None
        name = prof["name"].strip()
        if name.casefold() in seen_names:
            raise ValueError(f"the file has two profiles called {name}")
        seen_names.add(name.casefold())
        uuid = raw_p.get("account_uuid") if is_uuid(raw_p.get("account_uuid") or "") else None
        if uuid in seen_uuids and uuid:
            raise ValueError(f"the file links two profiles to the same account ({uuid[:8]})")
        seen_uuids.add(uuid)
        if raw_p.get("default") is True:
            p.default = name
        by_uuid = registry.by_uuid(uuid) if uuid else None
        by_name = next((a for a in registry.accounts if a.nickname.casefold() == name.casefold()), None)
        target = by_uuid or by_name
        if target and by_name and by_uuid and by_name.id != by_uuid.id:
            p.profiles.append(Change("skip", name, f"its name belongs to another profile ({by_name.nickname})", prof))
            continue
        if target:
            if target.account_uuid and uuid and target.account_uuid != uuid:
                p.profiles.append(Change("skip", name, "a profile with this name is linked to a different account", prof))
                continue
            p.profiles.append(Change("update", name, "appearance and labels; its account link is unchanged", prof,
                                     target_id=target.id))
        elif uuid and uuid in detected_uuids:
            p.profiles.append(Change("create", name, f"linked to account {uuid[:8]}, found on this computer", prof,
                                     link_uuid=uuid))
        else:
            p.profiles.append(Change("create", name, "pending verification: linked once Claude Desktop reports it",
                                     prof))
    return p


def backup_current(config_dir: Path, registry: AccountRegistry, settings: Settings) -> Path:
    """A copy of today's settings and profiles, made before an import changes them."""
    folder = config_dir / "settings-backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / f"before-import-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(export(registry, settings), f, indent=1)
    return path


def apply(p: ImportPlan, registry: AccountRegistry, settings: Settings) -> list[str]:
    """Apply a plan made by plan(). Returns problems met on the way (a profile that could not be saved)."""
    problems = []
    for key, value in p.settings.items():
        settings.set(key, value)
    ordered = []
    for c in p.profiles:
        if c.action == "skip":
            continue
        prof = c.profile
        try:
            if c.action == "update":
                a = registry.get(c.target_id)
                registry.update_profile(a.id, c.name, prof["description"], prof["color"], prof["icon"],
                                        prof["email"] if prof["email"] is not None else a.email)
            else:
                a = registry.add(c.name, c.link_uuid, prof["email"], description=prof["description"],
                                 color=prof["color"], icon=prof["icon"])
            ordered.append(a.id)
        except RegistryError as e:
            problems.append(f"{c.name}: {e}")
    for i, aid in enumerate(ordered):
        registry.move(aid, i)
    if p.default:
        d = next((a for a in registry.accounts if a.nickname.casefold() == p.default.casefold()), None)
        if d:
            registry.set_default(d.id)
    return problems
