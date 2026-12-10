"""Constants for infra_alerts."""

from __future__ import annotations

import logging

DOMAIN = "infra_alerts"
LOGGER = logging.getLogger(__package__)

# Config entry data (set once in the config flow).
CONF_VMALERT_URL = "vmalert_url"
CONF_VMALERT_LOGS_URL = "vmalert_logs_url"
CONF_GATUS_URL = "gatus_url"
CONF_VM_QUERY_URL = "vm_query_url"

# Options (data supplies the first value of the ones also asked in the config flow).
CONF_LINK_BASE = "link_base"
CONF_HEARTBEAT_URL = "heartbeat_url"
CONF_HEARTBEAT_TOKEN = "heartbeat_token"
CONF_CANONICAL_HOSTS = "canonical_hosts"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_TIMEOUT = "timeout"
CONF_MIN_RULE_RATIO = "min_rule_ratio"
CONF_REQUIRE_HEARTBEAT_RULE = "require_heartbeat_rule"
CONF_STORM_MIN = "storm_min"
CONF_PRUNE_DAYS = "prune_days"
CONF_GATUS_FIRE_SECS = "gatus_fire_secs"
CONF_GATUS_STALE_SECS = "gatus_stale_secs"
CONF_SOURCE_DOWN_SECS = "source_down_secs"
CONF_GATUS_SKIP = "gatus_skip"
CONF_HOST_DOWN_RULE = "host_down_rule"
CONF_HOST_PROBES = "host_probes"
CONF_HOST_PARENTS = "host_parents"

DEFAULTS: dict[str, object] = {
    CONF_LINK_BASE: "",
    CONF_HEARTBEAT_URL: "",
    CONF_HEARTBEAT_TOKEN: "",
    CONF_CANONICAL_HOSTS: "",
    CONF_SCAN_INTERVAL: 60,
    CONF_TIMEOUT: 10,
    CONF_MIN_RULE_RATIO: 0.5,
    CONF_REQUIRE_HEARTBEAT_RULE: False,
    CONF_STORM_MIN: 5,
    CONF_PRUNE_DAYS: 30,
    CONF_GATUS_FIRE_SECS: 110,
    CONF_GATUS_STALE_SECS: 300,
    CONF_SOURCE_DOWN_SECS: 300,
    CONF_GATUS_SKIP: "",
    CONF_HOST_DOWN_RULE: "HostDown",
    CONF_HOST_PROBES: "",
    CONF_HOST_PARENTS: "",
}

# Gatus has no labels in its statuses API; a2_host comes from its metrics in VictoriaMetrics.
# 10 days: a push endpoint's series only returns at its next push after a Gatus reload.
GATUS_LABELS_QUERY = (
    "max by (key, a2_host, a2_item) "
    '(last_over_time(gatus_results_endpoint_success{a2_host!=""}[10d]))'
)

# The Jinja pipeline's sensor, read once on first start to seed the state.
JINJA_SENSOR = "sensor.infra_alerts"

ALERT2_DOMAIN = "alert2"
ALERT2_ALERT_DOMAIN = "infra"
HEALTH_INTERVAL_SECS = 30
SAVE_DELAY_SECS = 10
