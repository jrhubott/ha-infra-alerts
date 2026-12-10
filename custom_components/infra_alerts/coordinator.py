"""Polling, the last good state, event reports and the heartbeat."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import GatusLabelsClient, HeartbeatClient, JsonSource
from .const import ALERT2_ALERT_DOMAIN, ALERT2_DOMAIN, CONF_SCAN_INTERVAL, DOMAIN, LOGGER
from .logic.health import source_health
from .logic.settings import SOURCES, Settings
from .logic.state import build_state
from .settings import option
from .store import InfraStore


class InfraCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """One poll a minute. Never raises: a failed cycle keeps the previous state, and source
    health (from last_ok, on its own timer) turns the watchdog on if that goes on too long."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        settings: Settings,
        store: InfraStore,
        sources: dict[str, JsonSource],
        labels: GatusLabelsClient,
        heartbeat: HeartbeatClient | None,
        state: dict[str, Any],
    ) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=int(option(entry, CONF_SCAN_INTERVAL))),
            always_update=True,
        )
        self.settings = settings
        self.store = store
        self.sources = sources
        self.labels = labels
        self.heartbeat = heartbeat
        self.state = state
        self.data = state
        self.started = dt_util.now()
        self.last_cycle_error = ""
        self.last_heartbeat_error = ""
        self._was_ok: dict[str, bool] = {}

    def health(self, src: str, now: datetime | None = None) -> tuple[bool, str]:
        return source_health(
            src,
            (self.state.get("sources") or {}).get(src),
            self.started,
            now or dt_util.now(),
            self.settings,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        fetched = await asyncio.gather(
            *(self.sources[src].fetch() for src in SOURCES), self.labels.fetch()
        )
        replies = dict(zip(SOURCES, fetched[:-1], strict=True))
        try:
            state, events = build_state(
                replies, fetched[-1], self.state, dt_util.now(), self.settings
            )
        except Exception as err:
            self.last_cycle_error = f"{type(err).__name__}: {err}"
            LOGGER.exception("infra_alerts cycle failed; keeping the previous state")
            return self.state
        self.last_cycle_error = ""
        self._log_transitions(state)
        self.state = state
        self.store.schedule_save(state)
        for event in events:
            await self._report(event)
        await self._push_heartbeat()
        return state

    def _log_transitions(self, state: dict[str, Any]) -> None:
        for src, info in (state.get("sources") or {}).items():
            ok = bool(info.get("ok"))
            if self._was_ok.get(src, True) != ok:
                if ok:
                    LOGGER.info("%s answers again", src)
                else:
                    LOGGER.warning("%s", info.get("problem"))
            self._was_ok[src] = ok

    async def _report(self, event: dict[str, Any]) -> None:
        if not self.hass.services.has_service(ALERT2_DOMAIN, "report"):
            LOGGER.warning("alert2.report not available; event %s not sent", event["key"])
            return
        try:
            await self.hass.services.async_call(
                ALERT2_DOMAIN,
                "report",
                {"domain": ALERT2_ALERT_DOMAIN, "name": event["key"], "message": event["message"]},
                blocking=False,
            )
        except HomeAssistantError as err:
            LOGGER.warning("alert2.report for %s failed: %s", event["key"], err)

    async def _push_heartbeat(self) -> None:
        if self.heartbeat is None:
            return
        err = await self.heartbeat.push()
        if err != self.last_heartbeat_error:
            if err:
                LOGGER.warning("Gatus heartbeat failed: %s", err)
            else:
                LOGGER.info("Gatus heartbeat works again")
        self.last_heartbeat_error = err

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self.store.async_flush()
