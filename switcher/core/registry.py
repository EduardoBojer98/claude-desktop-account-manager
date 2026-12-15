"""Account registry: the user's names and order for accounts. Holds no credentials."""
from __future__ import annotations

import re
import uuid as uuidlib
from datetime import datetime, timezone
from pathlib import Path

from .models import Account, is_uuid, now_iso
from .storage import read_json, write_json

VERSION = 2   # v2: description, color, icon (v1 files load with defaults)

ICONS = ("person", "briefcase", "code", "home", "star", "shield", "flask", "rocket", "book", "heart",
         "bolt", "globe")
PALETTE = ("#5A8F7B", "#5B8BD9", "#C9824A", "#A877C9", "#CC6B7A", "#4FA3A8", "#B5A642", "#8C8F96")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class RegistryError(ValueError):
    pass


class AccountRegistry:
    def __init__(self, path: Path):
        self.path = path
        self._accounts: list[Account] = []
        self.load()

    # persistence
    def load(self) -> None:
        data = read_json(self.path, {"version": VERSION, "accounts": []})
        accounts = []
        for d in data.get("accounts", []) if isinstance(data, dict) else []:
            try:
                a = Account.from_dict(d)
            except TypeError:
                continue
            if a.account_uuid is not None and not is_uuid(a.account_uuid):
                a.account_uuid, a.verified_at = None, None
            accounts.append(a)
        self._accounts = accounts

    def save(self) -> None:
        write_json(self.path, {"version": VERSION, "accounts": [a.to_dict() for a in self._accounts]})

    # queries
    @property
    def accounts(self) -> list[Account]:
        return list(self._accounts)

    def get(self, account_id: str) -> Account | None:
        return next((a for a in self._accounts if a.id == account_id), None)

    def by_uuid(self, account_uuid: str) -> Account | None:
        return next((a for a in self._accounts if a.account_uuid == account_uuid), None)

    def default(self) -> Account | None:
        return next((a for a in self._accounts if a.is_default), None)

    # changes (each one saves)
    def add(self, nickname: str, account_uuid: str | None = None, email: str | None = None,
            org_uuid: str | None = None, description: str = "", color: str = "", icon: str = "") -> Account:
        nickname = self._name(nickname)
        description, color, icon = _clean_description(description), _clean_color(color), _clean_icon(icon)
        if account_uuid is not None:
            if not is_uuid(account_uuid):
                raise RegistryError("not an account UUID")
            if self.by_uuid(account_uuid):
                raise RegistryError("this account is already registered")
        email = _clean_email(email)
        a = Account(id=uuidlib.uuid4().hex, nickname=nickname, account_uuid=account_uuid, org_uuid=org_uuid,
                    email=email, email_source="user" if email else None, description=description,
                    color=color, icon=icon)
        self._accounts.append(a)
        self.save()
        return a

    def remove(self, account_id: str) -> None:
        a = self._require(account_id)
        self._accounts.remove(a)
        self.save()

    def rename(self, account_id: str, nickname: str) -> None:
        self._require(account_id).nickname = self._name(nickname, account_id)
        self.save()

    def update_profile(self, account_id: str, nickname: str, description: str = "", color: str = "",
                       icon: str = "", email: str | None = None) -> Account:
        """The custom profile only. Identity fields (UUIDs, verification) are never touched here."""
        a = self._require(account_id)
        nickname = self._name(nickname, account_id)
        description, color, icon = _clean_description(description), _clean_color(color), _clean_icon(icon)
        email = _clean_email(email)
        a.nickname, a.description, a.color, a.icon = nickname, description, color, icon
        if email != a.email:
            a.email, a.email_source = email, "user" if email else None
        self.save()
        return a

    def reset_appearance(self, account_id: str) -> None:
        a = self._require(account_id)
        a.color, a.icon = "", ""
        self.save()

    def color_of(self, a: Account) -> str:
        if a.color:
            return a.color
        try:
            return PALETTE[self._accounts.index(a) % len(PALETTE)]
        except ValueError:
            return PALETTE[0]

    def _name(self, nickname: str, own_id: str | None = None) -> str:
        nickname = _clean(nickname, "Name", 40)
        clash = next((a for a in self._accounts if a.id != own_id and a.nickname.casefold() == nickname.casefold()), None)
        if clash:
            raise RegistryError(f"another account is already called {clash.nickname}")
        return nickname

    def set_email(self, account_id: str, email: str | None) -> None:
        a = self._require(account_id)
        a.email = _clean_email(email)
        a.email_source = "user" if a.email else None
        self.save()

    def set_default(self, account_id: str | None) -> None:
        if account_id is not None:
            self._require(account_id)
        for a in self._accounts:
            a.is_default = a.id == account_id
        self.save()

    def move(self, account_id: str, new_index: int) -> None:
        a = self._require(account_id)
        self._accounts.remove(a)
        self._accounts.insert(max(0, min(new_index, len(self._accounts))), a)
        self.save()

    def bind(self, account_id: str, account_uuid: str) -> None:
        """Link an unverified entry to a UUID Desktop reported as signed in."""
        if not is_uuid(account_uuid):
            raise RegistryError("not an account UUID")
        other = self.by_uuid(account_uuid)
        if other and other.id != account_id:
            raise RegistryError(f"this account is already registered as {other.nickname}")
        a = self._require(account_id)
        a.account_uuid = account_uuid
        a.verified_at = now_iso()
        self.save()

    def mark_seen(self, account_uuid: str, org_uuid: str | None) -> Account | None:
        """Desktop reports this UUID signed in: that is the only thing that verifies an account."""
        a = self.by_uuid(account_uuid)
        if a is None:
            return None
        if a.verified_at and _age_s(a.verified_at) < 300 and (not org_uuid or org_uuid == a.org_uuid):
            return a  # refreshes are frequent; don't rewrite the file each time
        a.verified_at = a.last_used_at = now_iso()
        if org_uuid:
            a.org_uuid = org_uuid
        self.save()
        return a

    def enrich_from_cli(self, account_uuid: str, email: str | None, org_name: str | None, plan: str | None) -> None:
        """Fill in details from the CLI login, only when its UUID is the same account. A user-typed email wins."""
        a = self.by_uuid(account_uuid)
        if a is None:
            return
        changed = False
        if email and a.email_source != "user" and a.email != email:
            a.email, a.email_source, changed = email, "cli", True
        for attr, value in (("org_name", org_name), ("plan", plan)):
            if value and getattr(a, attr) != value:
                setattr(a, attr, value)
                changed = True
        if changed:
            self.save()

    def _require(self, account_id: str) -> Account:
        a = self.get(account_id)
        if a is None:
            raise RegistryError("no such account")
        return a


def _age_s(iso: str) -> float:
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    except ValueError:
        return float("inf")


def _clean(value: str, what: str, limit: int) -> str:
    value = " ".join((value or "").split())
    if not value:
        raise RegistryError(f"{what} is empty")
    if len(value) > limit:
        raise RegistryError(f"{what} is longer than {limit} characters")
    return value


def _clean_email(email: str | None) -> str | None:
    email = (email or "").strip()
    if not email:
        return None
    if len(email) > 254 or "@" not in email or any(c.isspace() for c in email):
        raise RegistryError("that does not look like an email address")
    return email


def _clean_description(value: str) -> str:
    value = " ".join((value or "").split())
    if len(value) > 200:
        raise RegistryError("description is longer than 200 characters")
    return value


def _clean_color(value: str) -> str:
    value = (value or "").strip()
    if value and not HEX_RE.match(value):
        raise RegistryError("colour must look like #RRGGBB")
    return value.upper()


def _clean_icon(value: str) -> str:
    value = (value or "").strip()
    if value and value not in ICONS:
        raise RegistryError("unknown icon")
    return value
