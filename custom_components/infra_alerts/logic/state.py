"""One poll cycle: replies + the previous state -> the new state. Port of infra_state().

The state is plain JSON so it can go straight into HA's Store:
  rules        every key -> {source, title, remind[, split, rule, kind, notifier, priority,
               push_level]}
  firing       firing keys -> the full entry (summary, url, buttons, notifier, ...)
  sources      source -> {ok, problem, last_ok, count}
  gatus_since  failing Gatus keys -> first failing poll
  storms       split rule -> {title, count, hosts, since}
  split_seen   split instance key -> {source, rule, title, remind, host, item, notifier, quiet,
               last_seen}
  gatus_labels endpoint slug -> {a2_host, a2_item}; kept for good
  last_notifier key -> the notifier it last fired with ('[]' = quiet), for its all-clear
  violations   source -> contract violations from its last good reply
  events_seen  event instance id -> first seen
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from . import contract, gatus, rulers
from .gatus import parse_time
from .policy import CADENCES, notifier
from .settings import RULER_SOURCES, SOURCE_NAMES, SOURCES, Settings
from .storm import apply_host_suppression, apply_storms


@dataclass(frozen=True)
class Reply:
    """One HTTP reply, or the error that stopped it (status None)."""

    status: int | None
    content: Any = None
    error: str = ""


def _reply_problem(reply: Reply | None) -> str:
    if reply is None:
        return "no response"
    if reply.status is None:
        return reply.error or "no response"
    if reply.status != 200:
        return f"HTTP {reply.status}"
    return ""


def unreachable_text(src: str, err: str, s: Settings) -> str:
    where = urlsplit(s.ui_urls.get(src, "")).netloc
    at = f" at {where}" if where else ""
    return f"Home Assistant can't read {SOURCE_NAMES[src]}{at} ({err})."


def build_state(
    replies: dict[str, Reply | None],
    labels_reply: Reply | None,
    prev: dict[str, Any],
    now: datetime,
    s: Settings,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Returns the new state and the event-rule instances to report now."""
    now_s = now.isoformat()
    prev_rules = prev.get("rules") or {}
    prev_firing = prev.get("firing") or {}
    prev_sources = prev.get("sources") or {}
    prev_violations = prev.get("violations") or {}

    labels = dict(prev.get("gatus_labels") or {})
    if labels_reply is not None and labels_reply.status == 200:
        fresh = gatus.parse_labels(labels_reply.content)
        if fresh:
            labels.update(fresh)

    rules: dict[str, dict[str, Any]] = {}
    firing: dict[str, dict[str, Any]] = {}
    seen: dict[str, dict[str, Any]] = {}
    since: dict[str, str] = {}
    sources: dict[str, dict[str, Any]] = {}
    violations: dict[str, list[dict[str, str]]] = {}
    events: list[dict[str, Any]] = []
    taken: dict[str, str] = {}

    for src in SOURCES:
        reply = replies.get(src)
        last = prev_sources.get(src) or {}
        err = _reply_problem(reply)
        if not err:
            check = rulers.check_reply if src in RULER_SOURCES else gatus.check_reply
            err = check(reply.content, last.get("count"), s)
        problem = ""
        if not err:
            if src in RULER_SOURCES:
                parsed = rulers.parse(src, reply.content, taken, s, now_s)
                violations[src] = contract.check_ruler(src, reply.content, s.canonical_hosts)
            else:
                parsed, since, newest = gatus.parse(
                    reply.content, labels, prev.get("gatus_since") or {}, s, now
                )
                problem = gatus.stale_problem(newest, now, s)
                violations[src] = contract.check_gatus(
                    reply.content, labels, s.gatus_skip, s.canonical_hosts
                )
            rules.update(parsed.rules)
            firing.update(parsed.firing)
            seen.update(parsed.seen)
            events.extend(parsed.events)
            count = parsed.count
        else:
            # Last good list: keep this source's previous entries so nothing vanishes or recreates.
            rules.update({k: v for k, v in prev_rules.items() if v.get("source") == src})
            firing.update({k: v for k, v in prev_firing.items() if v.get("source") == src})
            if src == "gatus":
                since = dict(prev.get("gatus_since") or {})
            violations[src] = list(prev_violations.get(src) or [])
            count = last.get("count")
            problem = unreachable_text(src, err, s)
        taken.update({k: src for k, v in rules.items() if v.get("source") == src})
        sources[src] = {
            "ok": not err,
            "problem": problem,
            "last_ok": now_s if not err else last.get("last_ok"),
            "count": count,
        }

    _keep_split_instances(seen, prev.get("split_seen") or {}, sources, now, s)
    storms = apply_storms(rules, firing, seen, prev.get("storms") or {}, s.storm_min, now_s)
    apply_host_suppression(firing, seen, s.host_down_rule, s.host_probes, s.host_parents)

    for k, v in seen.items():
        rules.setdefault(
            k,
            {"source": v["source"], "title": v["title"], "remind": v["remind"], "rule": v["rule"]},
        )

    prev_notifier = prev.get("last_notifier") or {}
    last_notifier = {k: prev_notifier[k] for k in rules if k in prev_notifier}
    last_notifier.update({k: v["notifier"] for k, v in firing.items()})

    state = {
        "rules": rules,
        "firing": firing,
        "sources": sources,
        "gatus_since": since,
        "storms": storms,
        "split_seen": seen,
        "gatus_labels": labels,
        "last_notifier": last_notifier,
        "violations": violations,
    }
    new_events = _events(state, prev, events, now, s)
    return state, new_events


def _keep_split_instances(seen, prev_seen, sources, now, s: Settings) -> None:
    """Instances stay (with their Alert2 entity) until quiet for prune_days; a source that is
    down keeps all of its instances."""
    limit = timedelta(days=s.prune_days)
    for k, v in prev_seen.items():
        if k in seen:
            continue
        src_ok = (sources.get(v.get("source")) or {}).get("ok", False)
        last = parse_time(v.get("last_seen", ""))
        if not src_ok or last is None or now - last < limit:
            seen[k] = v


def _events(state, prev, events, now, s: Settings) -> list[dict[str, Any]]:
    """Event-rule instances not reported before. On the very first cycle (no events_seen yet)
    everything already firing is recorded, not reported, so a new install doesn't replay.
    A rule new this cycle waits one cycle, so Alert2's generator has declared its alert first
    (alert2.report on an undeclared name raises alert2_error)."""
    first_run = "events_seen" not in prev
    known = prev.get("rules") or {}
    seen_before: dict[str, str] = dict(prev.get("events_seen") or {})
    limit = timedelta(days=s.prune_days)
    kept = {
        k: t
        for k, t in seen_before.items()
        if (parsed := parse_time(t)) is not None and now - parsed < limit
    }
    new = []
    for ev in events:
        if ev["id"] in kept or (not first_run and ev["key"] not in known):
            continue
        kept[ev["id"]] = now.isoformat()
        if not first_run:
            new.append(ev)
    state["events_seen"] = kept
    return new


def alert_index(state: dict[str, Any]) -> dict[str, list[str]]:
    """Keys per generator: one list per cadence, split rules (storm), event rules."""
    out: dict[str, list[str]] = {c: [] for c in CADENCES}
    out["storm"] = []
    out["event"] = []
    for k, v in sorted((state.get("rules") or {}).items()):
        if v.get("kind") == "event":
            out["event"].append(k)
        elif v.get("split"):
            out["storm"].append(k)
        elif v.get("remind") in out:
            out[v["remind"]].append(k)
    return out


def off_notifier(state: dict[str, Any], key: str) -> str:
    """Notifier for an alert that is not firing (its all-clear): what it last fired with."""
    last = (state.get("last_notifier") or {}).get(key)
    if last:
        return last
    return (state.get("rules") or {}).get(key, {}).get("notifier") or notifier("")
