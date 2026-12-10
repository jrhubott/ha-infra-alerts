"""First start: seed the state from the Jinja pipeline's sensor.infra_alerts attributes.

Without this, split instances that aren't firing would drop out of the generator lists (Alert2
then deletes their entities, ack state included) and failing Gatus endpoints would restart their
110 s delay, turn off and fire a second time.
"""

from __future__ import annotations

from typing import Any

from .policy import QUIET_NOTIFIER


def seed_from_jinja(attrs: dict[str, Any] | None) -> dict[str, Any]:
    if not attrs or not isinstance(attrs.get("rules"), dict):
        return {}
    split_seen = dict(attrs.get("split_seen") or {})
    firing = dict(attrs.get("firing") or {})
    last_notifier = {
        k: QUIET_NOTIFIER if v.get("quiet") else v.get("notifier", "")
        for k, v in split_seen.items()
        if v.get("quiet") or v.get("notifier")
    }
    last_notifier.update({k: v["notifier"] for k, v in firing.items() if v.get("notifier")})
    labels = {
        slug: {"a2_host": host, "a2_item": ""}
        for slug, host in (attrs.get("gatus_hosts") or {}).items()
        if host
    }
    sources = {
        k: {"ok": v.get("ok", False), "problem": "", "last_ok": v.get("last_ok"), "count": None}
        for k, v in (attrs.get("sources") or {}).items()
    }
    return {
        "rules": dict(attrs["rules"]),
        "firing": firing,
        "sources": sources,
        "gatus_since": dict(attrs.get("gatus_since") or {}),
        "storms": dict(attrs.get("storms") or {}),
        "split_seen": split_seen,
        "gatus_labels": labels,
        "last_notifier": last_notifier,
        "violations": {},
    }
