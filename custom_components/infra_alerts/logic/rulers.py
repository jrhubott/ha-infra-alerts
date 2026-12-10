"""vmalert and vmalert-logs (/api/v1/rules) -> alert entries. Port of infra_alerts.jinja."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import policy
from .settings import HEARTBEAT_RULE, Settings
from .text import (
    INSTANCE_SUMMARY_MAX,
    SUMMARY_MAX,
    join_summaries,
    rule_key,
    rule_title,
    split_key,
    split_title,
    unique,
)


@dataclass
class Parsed:
    """One source's contribution to the state."""

    rules: dict[str, dict[str, Any]] = field(default_factory=dict)
    firing: dict[str, dict[str, Any]] = field(default_factory=dict)
    seen: dict[str, dict[str, Any]] = field(default_factory=dict)  # split instances firing now
    events: list[dict[str, Any]] = field(default_factory=list)  # firing event-rule instances
    count: int = 0


def all_rules(content: Any) -> list[dict[str, Any]]:
    return [r for g in content["data"]["groups"] for r in (g.get("rules") or [])]


def check_reply(content: Any, last_count: int | None, s: Settings) -> str:
    """'' when the reply can be trusted, else why it can't (it is then treated as failed)."""
    if not (
        isinstance(content, dict)
        and isinstance(content.get("data"), dict)
        and isinstance(content["data"].get("groups"), list)
    ):
        return "unexpected response"
    rules = all_rules(content)
    if last_count and len(rules) < last_count * s.min_rule_ratio:
        return f"only {len(rules)} rules, last good reply had {last_count}"
    if s.require_heartbeat_rule and not any(
        r.get("name") == HEARTBEAT_RULE and r.get("state") == "firing" for r in rules
    ):
        return f"the always-firing {HEARTBEAT_RULE} rule is missing or not firing"
    return ""


def source_url(src: str, link: str, s: Settings) -> str:
    """infra_url(): the rendered per-alert link, else the source's own UI."""
    return s.link_base + link if link else s.ui_urls.get(src, "")


def entry(
    src: str,
    title: str,
    severity: str,
    audience: str,
    remind: str,
    summary: str,
    url: str,
    label: str,
) -> dict[str, Any]:
    """infra_entry()."""
    return {
        "source": src,
        "title": title,
        "severity": severity,
        "remind": remind,
        "priority": policy.priority(severity),
        "notifier": policy.notifier(audience),
        "push_level": policy.push_level(severity),
        "summary": summary[:SUMMARY_MAX],
        "url": url,
        "buttons": [[label, "URI", url], ["Acknowledge", "ACK", "self"]],
    }


def parse(src: str, content: Any, taken: dict[str, str], s: Settings, now_s: str) -> Parsed:
    """Rules and firing entries of one ruler. taken: keys already used -> their source."""
    out = Parsed()
    rules = all_rules(content)
    out.count = len(rules)
    for r in rules:
        name = r.get("name") or ""
        if name == HEARTBEAT_RULE:
            continue  # always firing by design; it proves the ruler works, it is not an alert
        labels = r.get("labels") or {}
        key = rule_key(name)
        if taken.get(key, src) != src:
            key = f"{key}_{src}"
        sev = labels.get("severity", policy.DEFAULT_SEVERITY)
        audience = labels.get("audience", policy.DEFAULT_AUDIENCE)
        split = str(labels.get("a2_split", "")).lower() == "true"
        event = labels.get("a2_kind", "") == "event"
        remind = policy.remind(sev, labels.get("remind", ""))
        title = rule_title(name)
        if key not in out.rules:
            out.rules[key] = {
                "source": src,
                "title": title,
                "remind": remind,
                "split": split,
                "notifier": policy.notifier(audience),
                "priority": policy.priority(sev),
                "push_level": policy.push_level(sev),
            }
            if event:
                out.rules[key]["kind"] = "event"
        if r.get("state") != "firing":
            continue
        alerts = [a for a in (r.get("alerts") or []) if a.get("state") == "firing"]
        if event:
            for a in alerts:
                al = a.get("labels") or {}
                summary = (a.get("annotations") or {}).get("summary", "") or title
                out.events.append(
                    {
                        "key": key,
                        "id": f"{key}|{a.get('id', '')}|{a.get('activeAt', '')}",
                        "message": summary[:SUMMARY_MAX],
                        "host": al.get("a2_host", ""),
                        "item": al.get("a2_item", ""),
                    }
                )
        elif split:
            _split_instances(out, src, key, title, sev, audience, remind, alerts, s, now_s)
        else:
            _rule_alert(out, src, key, title, sev, audience, remind, alerts, s)
    return out


def _split_instances(out, src, key, title, sev, audience, remind, alerts, s, now_s) -> None:
    """One Alert2 alert per (a2_host, a2_item)."""
    for a in alerts:
        al = a.get("labels") or {}
        host = al.get("a2_host", "") or "unknown"
        item = al.get("a2_item", "")
        ikey = split_key(key, host, item)
        isum = (a.get("annotations") or {}).get("summary", "") or title
        link = al.get("link", "")
        url = source_url(src, link, s)
        ititle = split_title(title, host, item)
        inst = {
            "host": host,
            "item": item,
            "summary": isum[:INSTANCE_SUMMARY_MAX],
            "since": a.get("activeAt", ""),
            "url": url,
        }
        if ikey in out.firing:
            e = dict(out.firing[ikey], summary=join_summaries([out.firing[ikey]["summary"], isum]))
        else:
            label = "Open dashboard" if link else "Open vmalert"
            e = entry(src, ititle, sev, audience, remind, isum, url, label)
            e.update(
                rule=key,
                group="infra-" + key.replace("_", "-"),
                host=host,
                hosts=[host],
                item=item,
                instances=[inst],
                instance_count=1,
            )
        out.firing[ikey] = e
        out.seen[ikey] = {
            "source": src,
            "rule": key,
            "title": ititle,
            "remind": remind,
            "host": host,
            "item": item,
            "notifier": e["notifier"],
            "quiet": False,
            "last_seen": now_s,
        }


def _rule_alert(out, src, key, title, sev, audience, remind, alerts, s) -> None:
    """One alert for the rule; its firing instances are listed for the dashboard."""
    insts, hosts, sums = [], [], []
    for a in alerts:
        al = a.get("labels") or {}
        summary = (a.get("annotations") or {}).get("summary", "")
        host = al.get("a2_host", "")
        insts.append(
            {
                "host": host,
                "item": al.get("a2_item", ""),
                "summary": (summary or title)[:INSTANCE_SUMMARY_MAX],
                "since": a.get("activeAt", ""),
                "url": source_url(src, al.get("link", ""), s),
                "link": al.get("link", ""),
            }
        )
        if host and host not in hosts:
            hosts.append(host)
        if summary:
            sums.append(summary)
    first = insts[0] if insts else {"url": source_url(src, "", s), "link": ""}
    if key in out.firing:
        old = out.firing[key]
        out.firing[key] = dict(
            old,
            summary=join_summaries([old["summary"], *sums]),
            instances=(old["instances"] + insts)[:10],
            instance_count=old["instance_count"] + len(insts),
            hosts=unique(old["hosts"] + hosts),
        )
        return
    label = "Open dashboard" if first["link"] else "Open vmalert"
    e = entry(
        src, title, sev, audience, remind, "; ".join(unique(sums)) or title, first["url"], label
    )
    e.update(
        rule=key,
        group="",
        host=hosts[0] if len(hosts) == 1 else "",
        hosts=hosts,
        instances=insts[:10],
        instance_count=len(insts),
    )
    out.firing[key] = e
