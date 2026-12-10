"""Config entry -> logic Settings."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from homeassistant.config_entries import ConfigEntry

from .const import (
    CONF_CANONICAL_HOSTS,
    CONF_GATUS_FIRE_SECS,
    CONF_GATUS_SKIP,
    CONF_GATUS_STALE_SECS,
    CONF_GATUS_URL,
    CONF_HOST_DOWN_RULE,
    CONF_HOST_PARENTS,
    CONF_HOST_PROBES,
    CONF_LINK_BASE,
    CONF_MIN_RULE_RATIO,
    CONF_PRUNE_DAYS,
    CONF_REQUIRE_HEARTBEAT_RULE,
    CONF_SOURCE_DOWN_SECS,
    CONF_STORM_MIN,
    CONF_VMALERT_LOGS_URL,
    CONF_VMALERT_URL,
    DEFAULTS,
)
from .logic.settings import Settings


def option(entry: ConfigEntry, key: str) -> Any:
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, DEFAULTS.get(key))


def split_list(text: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in (text or "").replace("\n", ",").split(",") if p.strip())


def parse_parents(text: str) -> dict[str, str]:
    """'guest-1=host-a, guest-2=host-a' -> {guest: parent}."""
    pairs = (p.split("=", 1) for p in split_list(text) if "=" in p)
    return {k.strip(): v.strip() for k, v in pairs if k.strip() and v.strip()}


def rules_ui(url: str) -> str:
    """The ruler's own UI: the rules URL without api/v1/rules."""
    marker = "api/v1/rules"
    return url[: url.index(marker)] if marker in url else url


def origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def build_settings(entry: ConfigEntry) -> Settings:
    return Settings(
        link_base=(option(entry, CONF_LINK_BASE) or "").rstrip("/"),
        ui_urls={
            "vmalert": rules_ui(entry.data[CONF_VMALERT_URL]),
            "vmalert_logs": rules_ui(entry.data[CONF_VMALERT_LOGS_URL]),
            "gatus": origin(entry.data[CONF_GATUS_URL]) + "/",
        },
        gatus_ui=origin(entry.data[CONF_GATUS_URL]),
        storm_min=int(option(entry, CONF_STORM_MIN)),
        prune_days=int(option(entry, CONF_PRUNE_DAYS)),
        gatus_fire_secs=int(option(entry, CONF_GATUS_FIRE_SECS)),
        gatus_stale_secs=int(option(entry, CONF_GATUS_STALE_SECS)),
        source_down_secs=int(option(entry, CONF_SOURCE_DOWN_SECS)),
        min_rule_ratio=float(option(entry, CONF_MIN_RULE_RATIO)),
        require_heartbeat_rule=bool(option(entry, CONF_REQUIRE_HEARTBEAT_RULE)),
        canonical_hosts=split_list(option(entry, CONF_CANONICAL_HOSTS)),
        gatus_skip=split_list(option(entry, CONF_GATUS_SKIP)),
        host_down_rule=(option(entry, CONF_HOST_DOWN_RULE) or "").strip(),
        host_probes=split_list(option(entry, CONF_HOST_PROBES)),
        host_parents=parse_parents(option(entry, CONF_HOST_PARENTS)),
    )
