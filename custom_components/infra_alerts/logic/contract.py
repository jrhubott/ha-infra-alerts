"""Label contract check (CONTRACT.md): what upstream got wrong, for the violations sensor."""

from __future__ import annotations

from typing import Any

from .rulers import all_rules
from .settings import HEARTBEAT_RULE
from .text import slugify

REQUIRED_LABELS = ("severity", "link", "a2_host")


def _violation(kind: str, source: str, rule: str, detail: str) -> dict[str, str]:
    return {"kind": kind, "source": source, "rule": rule, "detail": detail}


def check_ruler(src: str, content: Any, canonical: tuple[str, ...]) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for r in all_rules(content):
        name = r.get("name") or ""
        if name == HEARTBEAT_RULE:
            continue
        labels = r.get("labels") or {}
        missing = [k for k in REQUIRED_LABELS if not labels.get(k)]
        if missing:
            found.append(_violation("missing_label", src, name, ", ".join(missing)))
        rule_host = labels.get("a2_host", "")
        # A templated a2_host is checked on the rendered alerts below.
        if canonical and rule_host and "{{" not in rule_host and rule_host not in canonical:
            found.append(_violation("unknown_host", src, name, rule_host))
        pairs: dict[tuple[str, str], int] = {}
        bad_hosts: set[str] = set()
        for a in r.get("alerts") or []:
            al = a.get("labels") or {}
            host = al.get("a2_host", "")
            if canonical and host and host not in canonical and host != rule_host:
                bad_hosts.add(host)
            pair = (host, al.get("a2_item", ""))
            pairs[pair] = pairs.get(pair, 0) + 1
        found.extend(_violation("unknown_host", src, name, h) for h in sorted(bad_hosts))
        if str(labels.get("a2_split", "")).lower() == "true":
            for (host, item), n in sorted(pairs.items()):
                if n > 1:
                    detail = f"{n} alerts share a2_host={host!r} a2_item={item!r}"
                    found.append(_violation("split_not_unique", src, name, detail))
    return found


def check_gatus(
    content: list[dict[str, Any]],
    labels: dict[str, dict[str, str]],
    skip: tuple[str, ...],
    canonical: tuple[str, ...],
) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for ep in content:
        key = ep.get("key", "")
        if not key or key in skip:
            continue
        host = (labels.get(slugify(key)) or {}).get("a2_host", "")
        if not host:
            found.append(_violation("unmapped_endpoint", "gatus", key, "no a2_host label"))
        elif canonical and host not in canonical:
            found.append(_violation("unknown_host", "gatus", key, host))
    return found
