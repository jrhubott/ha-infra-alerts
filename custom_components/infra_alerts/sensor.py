"""The generator index, the dashboard summary and the contract check."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .logic.views import index_attributes, summary_attributes

if TYPE_CHECKING:
    from . import InfraConfigEntry
    from .coordinator import InfraCoordinator

VIOLATIONS_SHOWN = 100


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InfraConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            IndexSensor(coordinator, "index", "Infra alerts index"),
            SummarySensor(coordinator, "summary", "Infra alerts summary"),
            ContractSensor(coordinator, "contract_violations", "Infra contract violations"),
        ]
    )


class _Base(CoordinatorEntity["InfraCoordinator"], SensorEntity):
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, coordinator: InfraCoordinator, key: str, name: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}-{key}"
        self._attr_name = name
        self.entity_id = (
            f"sensor.infra_{key}" if key == "contract_violations" else f"sensor.infra_alerts_{key}"
        )

    @property
    def available(self) -> bool:
        return True

    @property
    def state_dict(self) -> dict[str, Any]:
        return self.coordinator.state


class IndexSensor(_Base):
    """What the Alert2 generators select on: keys per cadence, storm and event."""

    _attr_icon = "mdi:format-list-bulleted"

    @property
    def native_value(self) -> int:
        return sum(len(v) for v in index_attributes(self.state_dict).values())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return index_attributes(self.state_dict)


class SummarySensor(_Base):
    """State: firing alerts. Attributes: sources, storms, firing, counts (for the dashboard)."""

    _attr_icon = "mdi:alert-circle-outline"

    @property
    def native_value(self) -> int:
        return len(self.state_dict.get("firing") or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return summary_attributes(self.state_dict)


class ContractSensor(_Base):
    """Labels upstream got wrong (CONTRACT.md)."""

    _attr_icon = "mdi:file-alert-outline"

    def _all(self) -> list[dict[str, str]]:
        found = self.state_dict.get("violations") or {}
        return [v for src in sorted(found) for v in found[src]]

    @property
    def native_value(self) -> int:
        return len(self._all())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        found = self._all()
        kinds: dict[str, int] = {}
        for v in found:
            kinds[v["kind"]] = kinds.get(v["kind"], 0) + 1
        return {"by_kind": kinds, "violations": found[:VIOLATIONS_SHOWN]}
