"""Identity verification: the only judge of whether a switch reached the right account."""
from __future__ import annotations

from dataclasses import dataclass

from .models import Account, Identity


@dataclass(frozen=True)
class Verification:
    ok: bool
    reason: str


def verify(expected: Account, observed: Identity | None) -> Verification:
    if expected.account_uuid is None:
        return Verification(False, f"{expected.nickname} has never been seen signed in, so it cannot be verified")
    if observed is None:
        return Verification(False, "Claude Desktop reports no signed-in account")
    if observed.account_uuid != expected.account_uuid:
        return Verification(False, f"Claude Desktop is signed in to {observed.account_uuid[:8]}, "
                                   f"not {expected.nickname} ({expected.account_uuid[:8]})")
    return Verification(True, f"signed in to {expected.nickname}")
