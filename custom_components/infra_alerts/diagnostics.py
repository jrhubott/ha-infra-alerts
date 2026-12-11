"""Download diagnostics: the stored state, source health and the last errors."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_GATUS_URL,
    CONF_HEARTBEAT_TOKEN,
    CONF_HEARTBEAT_URL,
    CONF_LINK_BASE,
    CONF_VM_QUERY_URL,
    CONF_VMALERT_LOGS_URL,
    CONF_VMALERT_URL,
)
from .logic.settings import SOURCES
from .logic.views import index_attributes

if TYPE_CHECKING:
    from . import InfraConfigEntry

# The token is a secret; the URLs name the owner's hosts and domain. The state still holds alert
# summaries, links and host names: the README says to review the file before sharing it.
TO_REDACT = {
    CONF_HEARTBEAT_TOKEN,
    CONF_HEARTBEAT_URL,
    CONF_LINK_BASE,
    CONF_VMALERT_URL,
    CONF_VMALERT_LOGS_URL,
    CONF_GATUS_URL,
    CONF_VM_QUERY_URL,
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: InfraConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    health = {}
    for src in SOURCES:
        unhealthy, problem = coordinator.health(src)
        health[src] = {"unhealthy": unhealthy, "problem": problem}
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "health": health,
        "last_update_success": coordinator.last_update_success,
        "last_cycle_error": coordinator.last_cycle_error,
        "last_heartbeat_error": coordinator.last_heartbeat_error,
        "heartbeat_configured": coordinator.heartbeat is not None,
        "index": index_attributes(coordinator.state),
        "state": coordinator.state,
    }
