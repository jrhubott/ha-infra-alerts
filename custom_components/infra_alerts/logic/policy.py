"""Severity, audience and cadence, as alert_policy.jinja defines them. No per-rule policy here."""

from __future__ import annotations

CADENCES = ("4h", "daily", "never")
SEVERITY_CADENCE = {"critical": "4h", "info": "never"}
DEFAULT_SEVERITY = "warning"
DEFAULT_AUDIENCE = "infra"
AUDIENCES = ("jason", "parents")
QUIET_NOTIFIER = "[]"


def remind(severity: str, label: str = "") -> str:
    """A cadence with a generator, else the severity default."""
    return label if label in CADENCES else SEVERITY_CADENCE.get(severity, "daily")


def priority(severity: str) -> str:
    return {"critical": "high", "info": "low"}.get(severity, "medium")


def push_level(severity: str) -> str:
    return {"critical": "critical-first", "info": "passive"}.get(severity, "")


def notifier(audience: str) -> str:
    return "sensor.notify_group_" + (audience if audience in AUDIENCES else DEFAULT_AUDIENCE)
