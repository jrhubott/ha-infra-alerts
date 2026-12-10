"""Settings the logic needs, taken from the config entry's data and options."""

from __future__ import annotations

from dataclasses import dataclass, field

SOURCES = ("vmalert", "vmalert_logs", "gatus")
RULER_SOURCES = ("vmalert", "vmalert_logs")
SOURCE_NAMES = {"vmalert": "vmalert", "vmalert_logs": "vmalert-logs", "gatus": "Gatus"}
HEARTBEAT_RULE = "Watchdog"


@dataclass(frozen=True)
class Settings:
    """Thresholds and URLs. Defaults are the values the Jinja pipeline used."""

    link_base: str = ""
    ui_urls: dict[str, str] = field(default_factory=dict)  # source -> its own UI
    gatus_ui: str = ""
    storm_min: int = 5
    prune_days: int = 30
    gatus_fire_secs: int = 110
    gatus_stale_secs: int = 300
    source_down_secs: int = 300
    min_rule_ratio: float = 0.5
    require_heartbeat_rule: bool = False
    canonical_hosts: tuple[str, ...] = ()
    gatus_skip: tuple[str, ...] = ()
    host_down_rule: str = "HostDown"
    host_probes: tuple[str, ...] = ()  # Gatus endpoint keys that mean "the host is down"
    host_parents: dict[str, str] = field(default_factory=dict)  # guest host -> parent host
