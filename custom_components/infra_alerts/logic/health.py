"""Source health, computed from timestamps alone, apart from the alert logic.

It runs on its own timer, so a poll that hangs or a cycle that throws still turns a source
unhealthy once its last good reply is too old.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .gatus import parse_time
from .settings import SOURCE_NAMES, Settings


def source_health(
    src: str,
    source: dict[str, Any] | None,
    started: datetime,
    now: datetime,
    s: Settings,
) -> tuple[bool, str]:
    """(unhealthy, problem). problem is the watchdog alert's message; '' when healthy."""
    source = source or {}
    last_ok = parse_time(source.get("last_ok") or "")
    reference = max(t for t in (last_ok, started) if t is not None)
    problem = source.get("problem") or ""
    if source.get("ok") and problem:
        return True, problem  # answers, but something it reports is wrong (Gatus stopped checking)
    if (now - reference).total_seconds() <= s.source_down_secs:
        return False, ""
    if problem and not source.get("ok"):
        return True, problem
    when = last_ok.astimezone(now.tzinfo).strftime("%I:%M %p").lstrip("0") if last_ok else "never"
    return True, (
        f"No good reply from {SOURCE_NAMES[src]} since {when}: the infra_alerts poll may be stuck."
    )
