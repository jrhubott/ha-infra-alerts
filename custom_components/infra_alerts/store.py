"""Everything persisted: the whole logic state, through HA's Store (never entity attributes)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, SAVE_DELAY_SECS

STORAGE_VERSION = 1


class InfraStore:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")
        self._pending: dict[str, Any] | None = None

    async def async_load(self) -> dict[str, Any] | None:
        return await self._store.async_load()

    def schedule_save(self, state: dict[str, Any]) -> None:
        self._pending = state
        self._store.async_delay_save(lambda: self._pending or {}, SAVE_DELAY_SECS)

    async def async_flush(self) -> None:
        if self._pending is not None:
            await self._store.async_save(self._pending)

    async def async_remove(self) -> None:
        await self._store.async_remove()
