"""Storms and host suppression: alerts that stay on but go quiet (notifier '[]')."""

from __future__ import annotations

from typing import Any

from .policy import QUIET_NOTIFIER
from .text import SUMMARY_MAX, gatus_key, rule_key


def apply_storms(
    rules: dict[str, dict[str, Any]],
    firing: dict[str, dict[str, Any]],
    seen: dict[str, dict[str, Any]],
    prev_storms: dict[str, dict[str, Any]],
    storm_min: int,
    now_s: str,
) -> dict[str, dict[str, Any]]:
    """>= storm_min instances of one split rule firing at once: members go quiet, and stay
    quiet for their all-clear (seen[...].quiet); the rule's storm alert notifies instead."""
    storms: dict[str, dict[str, Any]] = {}
    for pk, pv in rules.items():
        if not pv.get("split"):
            continue
        members = sorted((k, v) for k, v in firing.items() if v.get("rule") == pk and k != pk)
        if len(members) < storm_min:
            continue
        storms[pk] = {
            "title": pv["title"],
            "count": len(members),
            "hosts": list(dict.fromkeys(v["host"] for _, v in members)),
            "since": (prev_storms.get(pk) or {}).get("since") or now_s,
        }
        for k, v in members:
            firing[k] = dict(v, notifier=QUIET_NOTIFIER, quiet=True)
            if k in seen:
                seen[k] = dict(seen[k], quiet=True)
    return storms


def apply_host_suppression(
    firing: dict[str, dict[str, Any]],
    seen: dict[str, dict[str, Any]],
    host_down_rule: str,
    host_probes: tuple[str, ...],
    host_parents: dict[str, str],
) -> dict[str, str]:
    """While a host is down, other alerts about it are quiet and the host-down alert lists them.

    A host is down when the host-down rule fires for it (a2_host), or a Gatus endpoint listed as
    its host probe fails. A guest whose parent (host_parents) is down counts as down too.
    Returns quiet alert key -> the key of the alert hiding it.
    """
    down_rule = rule_key(host_down_rule) if host_down_rule else ""
    probe_keys = {gatus_key(p) for p in host_probes}
    down: dict[str, str] = {}  # host -> alert key reporting it down
    for k, v in sorted(firing.items()):
        if (down_rule and v.get("rule") == down_rule) or k in probe_keys:
            for host in v.get("hosts") or [v.get("host", "")]:
                if host:
                    down.setdefault(host, k)

    def hidden_by(hosts: list[str]) -> str:
        keys = []
        for host in hosts:
            if host in down:
                keys.append(down[host])
            elif host_parents.get(host) in down:
                keys.append(down[host_parents[host]])
            else:
                return ""
        return keys[0] if keys else ""

    suppressed: dict[str, str] = {}
    hiding: dict[str, list[str]] = {}
    for k, v in sorted(firing.items()):
        if k in down.values():
            continue
        by = hidden_by(v.get("hosts") or ([v["host"]] if v.get("host") else []))
        if not by:
            continue
        suppressed[k] = by
        firing[k] = dict(v, notifier=QUIET_NOTIFIER, quiet=True, suppressed_by=by)
        if k in seen:
            seen[k] = dict(seen[k], quiet=True)
        hiding.setdefault(by, []).append(v["title"])
    for by, titles in hiding.items():
        e = firing[by]
        firing[by] = dict(
            e,
            hiding=titles,
            summary=(e["summary"] + " Also hiding: " + ", ".join(titles) + ".")[:SUMMARY_MAX],
        )
    return suppressed
