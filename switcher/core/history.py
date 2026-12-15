"""Switch history, read from journal.jsonl. Names come from the registry now, so renames show everywhere."""
from __future__ import annotations

from .journal import Journal
from .registry import AccountRegistry

RESULTS = {"COMPLETED": "Completed", "FAILED": "Failed", "CANCELLED": "Cancelled",
           "INCONCLUSIVE": "Not confirmed"}


def _name(registry: AccountRegistry, uuid: str | None, fallback: str | None) -> str:
    if not uuid:
        return fallback or "No account"
    a = registry.by_uuid(uuid)
    return a.nickname if a else (fallback or f"Account {uuid[:8]}")


def switches(journal: Journal, registry: AccountRegistry) -> list[dict]:
    """One entry per switch, newest first."""
    ops: dict[str, list[dict]] = {}
    for r in journal.records():
        ops.setdefault(r["op"], []).append(r)
    out = []
    for op_id, recs in ops.items():
        first, last = recs[0], recs[-1]
        sync = next((r["sync"] for r in reversed(recs) if isinstance(r.get("sync"), dict)), None)
        evidence = next((r["evidence"] for r in reversed(recs) if r.get("evidence")), [])
        out.append({
            "id": op_id,
            "started": first.get("at", ""),
            "ended": last.get("at", ""),
            "duration_s": last.get("elapsed_s"),
            "from": _name(registry, first.get("from_uuid"), None),
            "from_uuid": first.get("from_uuid") or "",
            "to": _name(registry, first.get("target_uuid"), first.get("target")),
            "to_uuid": first.get("target_uuid") or "",
            "state": last["state"],
            "result": RESULTS.get(last["state"], "In progress"),
            "message": last.get("message") or "",
            "failed_stage": last.get("failed_stage") or "",
            "recovery": last.get("recovery") or "",
            "sync": sync or {},
            "evidence": evidence,
            "steps": [{"at": r.get("at", ""), "state": r["state"], "message": r.get("message") or ""} for r in recs],
        })
    out.reverse()   # the journal is append-only: its order is the order the switches started
    return out


def last_success(items: list[dict]) -> dict | None:
    return next((h for h in items if h["state"] == "COMPLETED"), None)


def last_sync(items: list[dict]) -> dict | None:
    """Most recent switch whose sync actually ran (it has a backup)."""
    return next((h for h in items if h["sync"].get("status") == "done"), None)
