"""Synthetic API replies. No real hostnames, domains or log text: the repo is public."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)
LINK_BASE = "https://grafana.example.test"


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def alert(
    host: str = "",
    item: str = "",
    summary: str = "",
    link: str = "",
    state: str = "firing",
    active_at: str = "2026-01-15T11:00:00Z",
    alert_id: str = "1",
    **labels: str,
) -> dict[str, Any]:
    lab = dict(labels)
    if host:
        lab["a2_host"] = host
    if item:
        lab["a2_item"] = item
    if link:
        lab["link"] = link
    return {
        "id": alert_id,
        "state": state,
        "activeAt": active_at,
        "labels": lab,
        "annotations": {"summary": summary} if summary else {},
    }


def rule(
    name: str,
    severity: str = "warning",
    alerts: list[dict[str, Any]] | None = None,
    split: bool = False,
    host: str = "host-a",
    link: str = "/d/x",
    **labels: str,
) -> dict[str, Any]:
    lab: dict[str, str] = {"a2_host": host, "link": link}
    if severity:
        lab["severity"] = severity
    if split:
        lab["a2_split"] = "true"
    lab.update(labels)
    alerts = alerts or []
    firing = any(a["state"] == "firing" for a in alerts)
    pending = any(a["state"] == "pending" for a in alerts)
    return {
        "name": name,
        "type": "alerting",
        "state": "firing" if firing else ("pending" if pending else "inactive"),
        "labels": lab,
        "alerts": alerts,
    }


def ruler_reply(*rules: dict[str, Any], groups: int = 1) -> dict[str, Any]:
    """vmalert /api/v1/rules, rules spread over `groups` groups."""
    out = [{"name": f"g{i}", "rules": []} for i in range(groups)]
    for i, r in enumerate(rules):
        out[i % groups]["rules"].append(r)
    return {"status": "success", "data": {"groups": out}}


def gatus_result(
    success: bool | None = None,
    ts: str = "2026-01-15T11:59:30.123456789Z",
    errors: list[str] | None = None,
    failed_conditions: list[str] | None = None,
) -> dict[str, Any]:
    if success is None:
        success = not (errors or failed_conditions)
    r: dict[str, Any] = {"success": success, "timestamp": ts, "duration": 1000}
    if errors:
        r["errors"] = errors
    if failed_conditions:
        r["conditionResults"] = [{"condition": c, "success": False} for c in failed_conditions]
    return r


def endpoint(key: str, name: str = "", group: str = "Apps", **result: Any) -> dict[str, Any]:
    return {"key": key, "name": name or key, "group": group, "results": [gatus_result(**result)]}


def labels_reply(**hosts: str) -> dict[str, Any]:
    return {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [
                {"metric": {"key": k, "a2_host": h}, "value": [0, "1"]} for k, h in hosts.items()
            ],
        },
    }
