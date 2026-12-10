"""Gatus statuses and host labels -> alert entries. Port of infra_alerts.jinja."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from . import policy
from .rulers import Parsed, entry
from .settings import Settings
from .text import INSTANCE_SUMMARY_MAX, gatus_key, slugify, url_path_quote

# Every Gatus endpoint, for now (no per-endpoint policy yet).
GATUS_POLICY = ("warning", "infra", "daily")
UNMAPPED = "unmapped"


def parse_time(value: str) -> datetime | None:
    """Gatus and HA timestamps; Gatus gives nanoseconds, which datetime can't hold."""
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    head, dot, rest = text.partition(".")
    if dot:
        digits = len(rest) - len(rest.lstrip("0123456789"))
        text = f"{head}.{rest[:digits][:6]}{rest[digits:]}"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def check_reply(content: Any, last_count: int | None, s: Settings) -> str:
    if not isinstance(content, list):
        return "unexpected response"
    if last_count and len(content) < last_count * s.min_rule_ratio:
        return f"only {len(content)} endpoints, last good reply had {last_count}"
    return ""


def parse_labels(content: Any) -> dict[str, dict[str, str]] | None:
    """VictoriaMetrics query result -> {endpoint slug: {a2_host, a2_item}}; None if unusable."""
    if not (
        isinstance(content, dict)
        and content.get("status") == "success"
        and isinstance(content.get("data"), dict)
        and isinstance(content["data"].get("result"), list)
    ):
        return None
    labels: dict[str, dict[str, str]] = {}
    for series in content["data"]["result"]:
        metric = (series or {}).get("metric") or {}
        if metric.get("a2_host") and metric.get("key"):
            labels[slugify(metric["key"])] = {
                "a2_host": metric["a2_host"],
                "a2_item": metric.get("a2_item", ""),
            }
    return labels


def parse(
    content: list[dict[str, Any]],
    labels: dict[str, dict[str, str]],
    prev_since: dict[str, str],
    s: Settings,
    now: datetime,
) -> tuple[Parsed, dict[str, str], str]:
    """Returns the entries, the first-failure times of failing keys, and the newest result time."""
    out = Parsed(count=len(content))
    since_map: dict[str, str] = {}
    newest = ""
    severity, audience, remind_label = GATUS_POLICY
    remind = policy.remind(severity, remind_label)
    for ep in content:
        if not ep.get("results") or ep.get("key") in s.gatus_skip:
            continue
        result = ep["results"][-1]
        slug = slugify(ep["key"])
        key = gatus_key(ep["key"])
        host = (labels.get(slug) or {}).get("a2_host") or UNMAPPED
        name = ep.get("name", ep["key"])
        out.rules[key] = {"source": "gatus", "title": name, "remind": remind}
        stamp = result.get("timestamp", "")
        if stamp > newest:
            newest = stamp
        if result.get("success"):
            continue
        since = prev_since.get(key) or now.isoformat()
        since_map[key] = since
        first = parse_time(since)
        if first is None or (now - first).total_seconds() < s.gatus_fire_secs:
            continue
        details = list(result.get("errors") or []) + [
            c.get("condition", "")
            for c in (result.get("conditionResults") or [])
            if not c.get("success")
        ]
        url = f"{s.gatus_ui}/endpoints/{url_path_quote(ep['key'])}"
        summary = f"{name} ({ep.get('group', '')}) is failing" + (
            ": " + "; ".join(details) if details else ""
        )
        e = entry("gatus", name, severity, audience, remind, summary, url, "Open Gatus")
        e.update(
            rule=key,
            group="",
            host=host,
            hosts=[host],
            instance_count=1,
            instances=[
                {
                    "host": host,
                    "item": "",
                    "summary": summary[:INSTANCE_SUMMARY_MAX],
                    "since": since,
                    "url": url,
                }
            ],
        )
        out.firing[key] = e
    return out, since_map, newest


def stale_problem(newest: str, now: datetime, s: Settings) -> str:
    """Gatus answers but has stopped checking."""
    newest_t = parse_time(newest)
    if newest_t is None or (now - newest_t).total_seconds() <= s.gatus_stale_secs:
        return ""
    local = newest_t.astimezone(now.tzinfo)
    clock = local.strftime("%I:%M %p").lstrip("0")
    return f"Gatus answers but hasn't checked anything since {clock}."
