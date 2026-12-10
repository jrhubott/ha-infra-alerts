"""Alert entities (one per Alert2 key), storm entities and source health."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, HEALTH_INTERVAL_SECS
from .logic.settings import SOURCE_NAMES, SOURCES
from .logic.state import alert_index
from .logic.views import alert_attributes

if TYPE_CHECKING:
    from . import InfraConfigEntry
    from .coordinator import InfraCoordinator

ALERT_PREFIX = "alert"
STORM_PREFIX = "storm"


def wanted_keys(state: dict[str, Any]) -> tuple[set[str], set[str]]:
    """(alert keys, storm rules) that need an entity: everything the generators list."""
    idx = alert_index(state)
    alerts = {k for name, keys in idx.items() if name != "storm" for k in keys}
    return alerts, set(idx["storm"])


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InfraConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(SourceHealthSensor(coordinator, src) for src in SOURCES)
    manager = _AlertEntities(hass, entry, coordinator, async_add_entities)
    manager.remove_stale_registry_entries()
    manager.sync()
    entry.async_on_unload(coordinator.async_add_listener(manager.sync))


class _AlertEntities:
    """Adds an entity when a key appears and removes it (registry included) when the key is
    gone from the state; keys of a source that is down stay, as the last good list keeps them."""

    def __init__(self, hass, entry, coordinator, add) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self.add = add
        self.alerts: dict[str, InfraAlertSensor] = {}
        self.storms: dict[str, InfraStormSensor] = {}

    def _uid(self, prefix: str, key: str) -> str:
        return f"{self.entry.entry_id}-{prefix}-{key}"

    def remove_stale_registry_entries(self) -> None:
        alerts, storms = wanted_keys(self.coordinator.state)
        keep = {self._uid(ALERT_PREFIX, k) for k in alerts} | {
            self._uid(STORM_PREFIX, k) for k in storms
        }
        registry = er.async_get(self.hass)
        prefixes = (self._uid(ALERT_PREFIX, ""), self._uid(STORM_PREFIX, ""))
        for reg in er.async_entries_for_config_entry(registry, self.entry.entry_id):
            if reg.unique_id.startswith(prefixes) and reg.unique_id not in keep:
                registry.async_remove(reg.entity_id)

    @callback
    def sync(self) -> None:
        alerts, storms = wanted_keys(self.coordinator.state)
        new: list[BinarySensorEntity] = []
        for k in sorted(alerts - self.alerts.keys()):
            self.alerts[k] = InfraAlertSensor(self.coordinator, k, self._uid(ALERT_PREFIX, k))
            new.append(self.alerts[k])
        for k in sorted(storms - self.storms.keys()):
            self.storms[k] = InfraStormSensor(self.coordinator, k, self._uid(STORM_PREFIX, k))
            new.append(self.storms[k])
        if new:
            self.add(new)
        registry = er.async_get(self.hass)
        for known, keep in ((self.alerts, alerts), (self.storms, storms)):
            for k in sorted(known.keys() - keep):
                entity = known.pop(k)
                if entity.entity_id and registry.async_get(entity.entity_id):
                    registry.async_remove(entity.entity_id)
                elif entity.hass is not None:
                    self.hass.async_create_task(entity.async_remove())


class _Base(CoordinatorEntity["InfraCoordinator"], BinarySensorEntity):
    """Always available: an alert must not turn off because a poll failed."""

    _attr_should_poll = False
    _unrecorded_attributes = frozenset({MATCH_ALL})

    @property
    def available(self) -> bool:
        return True


class InfraAlertSensor(_Base):
    """On while alert2.infra_<key> should be on; its attributes are everything Alert2 reads."""

    def __init__(self, coordinator: InfraCoordinator, key: str, unique_id: str) -> None:
        super().__init__(coordinator)
        self.key = key
        self._attr_unique_id = unique_id
        self.entity_id = f"binary_sensor.infra_{ALERT_PREFIX}_{key}"
        self._last: dict[str, Any] = {}

    @property
    def name(self) -> str:
        rule = (self.coordinator.state.get("rules") or {}).get(self.key) or {}
        return rule.get("title", self.key)

    @property
    def is_on(self) -> bool:
        return self.key in (self.coordinator.state.get("firing") or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = alert_attributes(self.coordinator.state, self.key, self._last)
        if self.is_on:
            self._last = attrs
        return attrs


class InfraStormSensor(_Base):
    """On while >= storm_min instances of one split rule fire; its members are quiet."""

    def __init__(self, coordinator: InfraCoordinator, rule: str, unique_id: str) -> None:
        super().__init__(coordinator)
        self.rule = rule
        self._attr_unique_id = unique_id
        self.entity_id = f"binary_sensor.infra_{STORM_PREFIX}_{rule}"

    @property
    def name(self) -> str:
        rule = (self.coordinator.state.get("rules") or {}).get(self.rule) or {}
        return f"{rule.get('title', self.rule)} (storm)"

    @property
    def is_on(self) -> bool:
        return self.rule in (self.coordinator.state.get("storms") or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        rule = (self.coordinator.state.get("rules") or {}).get(self.rule) or {}
        storm = (self.coordinator.state.get("storms") or {}).get(self.rule) or {}
        title = rule.get("title", self.rule)
        hosts = storm.get("hosts") or []
        return {
            "key": self.rule,
            "title": title,
            "count": storm.get("count", 0),
            "hosts": hosts,
            "since": storm.get("since"),
            "summary": (
                f"{storm.get('count', 'Many')} x {title} at once ({', '.join(hosts)}). "
                "Those alerts stay silent until this clears."
            ),
            "priority": rule.get("priority", "medium"),
            "notifier": rule.get("notifier", "sensor.notify_group_infra"),
            "push_level": rule.get("push_level", ""),
            "group": "infra-" + self.rule.replace("_", "-"),
        }


class SourceHealthSensor(BinarySensorEntity):
    """Problem sensor per source, re-checked on its own timer from the last good reply's age,
    so a stuck or failing poll still turns it on. Not tied to the coordinator's success."""

    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, coordinator: InfraCoordinator, src: str) -> None:
        self.coordinator = coordinator
        self.src = src
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}-source-{src}"
        self.entity_id = f"binary_sensor.infra_source_{src}"
        self._attr_name = f"{SOURCE_NAMES[src]} health"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.coordinator.async_add_listener(self.async_write_ha_state))
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._tick, timedelta(seconds=HEALTH_INTERVAL_SECS)
            )
        )

    @callback
    def _tick(self, _now: Any) -> None:
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        return self.coordinator.health(self.src)[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        info = (self.coordinator.state.get("sources") or {}).get(self.src) or {}
        _, problem = self.coordinator.health(self.src)
        return {
            "problem": problem,
            "last_error": info.get("problem", ""),
            "last_ok": info.get("last_ok"),
            "ui_url": self.coordinator.settings.ui_urls.get(self.src, ""),
            "cycle_error": self.coordinator.last_cycle_error,
            "heartbeat_error": self.coordinator.last_heartbeat_error,
            "integration": DOMAIN,
        }
