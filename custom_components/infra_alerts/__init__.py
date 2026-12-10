"""Infra alerts: vmalert, vmalert-logs and Gatus as entities for Alert2 generators."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import GatusClient, GatusLabelsClient, HeartbeatClient, VmalertClient
from .const import (
    CONF_GATUS_URL,
    CONF_HEARTBEAT_TOKEN,
    CONF_HEARTBEAT_URL,
    CONF_TIMEOUT,
    CONF_VM_QUERY_URL,
    CONF_VMALERT_LOGS_URL,
    CONF_VMALERT_URL,
    JINJA_SENSOR,
    LOGGER,
)
from .coordinator import InfraCoordinator
from .logic.migrate import seed_from_jinja
from .settings import build_settings, option
from .store import InfraStore

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

type InfraConfigEntry = ConfigEntry[InfraCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: InfraConfigEntry) -> bool:
    store = InfraStore(hass, entry.entry_id)
    state = await store.async_load()
    if state is None:
        old = hass.states.get(JINJA_SENSOR)
        state = seed_from_jinja(dict(old.attributes) if old else None)
        if state:
            LOGGER.info("First start: seeded from %s", JINJA_SENSOR)
            store.schedule_save(state)

    session = async_get_clientsession(hass)
    timeout = float(option(entry, CONF_TIMEOUT))
    data = entry.data
    sources = {
        "vmalert": VmalertClient(session, data[CONF_VMALERT_URL], timeout),
        "vmalert_logs": VmalertClient(session, data[CONF_VMALERT_LOGS_URL], timeout),
        "gatus": GatusClient(session, data[CONF_GATUS_URL], timeout),
    }
    labels = GatusLabelsClient(session, data[CONF_VM_QUERY_URL], timeout)
    hb_url = option(entry, CONF_HEARTBEAT_URL)
    hb_token = option(entry, CONF_HEARTBEAT_TOKEN)
    heartbeat = HeartbeatClient(session, hb_url, hb_token, timeout) if hb_url and hb_token else None

    coordinator = InfraCoordinator(
        hass, entry, build_settings(entry), store, sources, labels, heartbeat, state or {}
    )
    entry.runtime_data = coordinator
    # Entities come up at once from the Store, so Alert2's generators find their keys at start;
    # the first poll runs in the background.
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    entry.async_create_background_task(hass, coordinator.async_refresh(), "infra_alerts first poll")
    return True


async def _async_reload(hass: HomeAssistant, entry: InfraConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: InfraConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_shutdown()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: InfraConfigEntry) -> None:
    await InfraStore(hass, entry.entry_id).async_remove()
