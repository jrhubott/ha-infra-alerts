"""What the entities show: per-alert attributes, the generator index and the dashboard summary."""

from __future__ import annotations

import json
from typing import Any

from .state import alert_index, off_notifier

ATTR_LIMIT = 16_000  # HA warns past 16 KiB of attributes per state
ALERT_FIELDS = (
    "source",
    "rule",
    "title",
    "severity",
    "remind",
    "priority",
    "notifier",
    "push_level",
    "summary",
    "url",
    "buttons",
    "group",
    "host",
    "hosts",
    "item",
    "instance_count",
    "quiet",
    "suppressed_by",
    "hiding",
)


def alert_attributes(state: dict[str, Any], key: str, last: dict[str, Any]) -> dict[str, Any]:
    """Attributes of binary_sensor.infra_alert_<key>.

    Firing: the entry (no instance list). Off: the last entry seen, with the notifier its
    all-clear should use. last is what the entity showed before (kept across restarts by the
    Store only through last_notifier and rules, which is all the all-clear needs).
    """
    rule = (state.get("rules") or {}).get(key) or {}
    current = (state.get("firing") or {}).get(key)
    if current is not None:
        attrs = {f: current[f] for f in ALERT_FIELDS if f in current}
    else:
        attrs = {f: last[f] for f in ALERT_FIELDS if f in last}
        attrs.setdefault("title", rule.get("title", key))
        attrs.setdefault("source", rule.get("source", ""))
        attrs.setdefault("remind", rule.get("remind", ""))
        attrs.setdefault("priority", rule.get("priority", "medium"))
        attrs["notifier"] = off_notifier(state, key)
        attrs.pop("quiet", None)
        attrs.pop("suppressed_by", None)
    attrs.setdefault("title", rule.get("title", key))
    attrs["key"] = key
    return attrs


def index_attributes(state: dict[str, Any]) -> dict[str, Any]:
    return alert_index(state)


def _size(value: Any) -> int:
    return len(json.dumps(value, default=str))


def summary_attributes(state: dict[str, Any]) -> dict[str, Any]:
    """Dashboard summary: sources, storms, firing alerts and counts, kept under ATTR_LIMIT.

    The full key list is not here (it grows with split instances); each alert has its own
    binary_sensor.infra_alert_<key> with source, rule and title attributes for lists.
    Instances, then summaries, then quiet storm members are trimmed if it gets too big.
    """
    rules = state.get("rules") or {}
    counts: dict[str, dict[str, int]] = {}
    for v in rules.values():
        c = counts.setdefault(
            v.get("source", ""), {"alerts": 0, "split_rules": 0, "split_instances": 0}
        )
        if v.get("split"):
            c["split_rules"] += 1
        else:
            c["alerts"] += 1
            if v.get("rule"):
                c["split_instances"] += 1
    firing = {}
    for k, v in sorted((state.get("firing") or {}).items()):
        e = {f: v[f] for f in _SUMMARY_FIELDS if f in v}
        e["instances"] = [
            {f: i.get(f, "") for f in ("host", "item", "summary", "since", "url")}
            for i in (v.get("instances") or [])[:5]
        ]
        firing[k] = e
    out = {
        "firing": firing,
        "sources": {
            k: {f: v.get(f) for f in ("ok", "problem", "last_ok")}
            for k, v in (state.get("sources") or {}).items()
        },
        "storms": state.get("storms") or {},
        "counts": counts,
        "truncated": False,
    }
    for step in _TRIM_STEPS:
        if _size(out) <= ATTR_LIMIT:
            break
        out["truncated"] = True
        step(firing)
    return out


_SUMMARY_FIELDS = (
    "source",
    "rule",
    "title",
    "severity",
    "priority",
    "url",
    "host",
    "hosts",
    "item",
    "quiet",
    "suppressed_by",
    "instance_count",
    "summary",
)


def _cap_instances(n: int):
    def step(firing: dict[str, Any]) -> None:
        for e in firing.values():
            e["instances"] = [dict(i, summary=i["summary"][:120]) for i in e["instances"][:n]]
            e["summary"] = e.get("summary", "")[:200]

    return step


def _slim_quiet(firing: dict[str, Any]) -> None:
    for k, e in list(firing.items()):
        if e.get("quiet"):
            firing[k] = {f: e[f] for f in ("source", "rule", "title", "host", "quiet") if f in e}


def _drop_quiet(firing: dict[str, Any]) -> None:
    for k in [k for k, e in firing.items() if e.get("quiet")]:
        del firing[k]


def _bare(firing: dict[str, Any]) -> None:
    for k, e in list(firing.items()):
        firing[k] = {f: e[f] for f in ("source", "title", "priority", "host") if f in e}


_TRIM_STEPS = (
    _cap_instances(3),
    _cap_instances(1),
    _cap_instances(0),
    _slim_quiet,
    _drop_quiet,
    _bare,
)
