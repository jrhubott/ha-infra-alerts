"""Config flow (source URLs, link base, heartbeat) and options flow (thresholds and lists)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CANONICAL_HOSTS,
    CONF_GATUS_FIRE_SECS,
    CONF_GATUS_SKIP,
    CONF_GATUS_STALE_SECS,
    CONF_GATUS_URL,
    CONF_HEARTBEAT_TOKEN,
    CONF_HEARTBEAT_URL,
    CONF_HOST_DOWN_RULE,
    CONF_HOST_PARENTS,
    CONF_HOST_PROBES,
    CONF_LINK_BASE,
    CONF_MIN_RULE_RATIO,
    CONF_PRUNE_DAYS,
    CONF_REQUIRE_HEARTBEAT_RULE,
    CONF_SCAN_INTERVAL,
    CONF_SOURCE_DOWN_SECS,
    CONF_STORM_MIN,
    CONF_TIMEOUT,
    CONF_VM_QUERY_URL,
    CONF_VMALERT_LOGS_URL,
    CONF_VMALERT_URL,
    DEFAULTS,
    DOMAIN,
)

URL = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL))
SECRET = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))
TEXT = selector.TextSelector()
LONG_TEXT = selector.TextSelector(selector.TextSelectorConfig(multiline=True))
TEXT_OPTIONS = (
    CONF_LINK_BASE,
    CONF_CANONICAL_HOSTS,
    CONF_GATUS_SKIP,
    CONF_HEARTBEAT_URL,
    CONF_HEARTBEAT_TOKEN,
    CONF_HOST_DOWN_RULE,
    CONF_HOST_PROBES,
    CONF_HOST_PARENTS,
)
SOURCE_URLS = (CONF_VMALERT_URL, CONF_VMALERT_LOGS_URL, CONF_GATUS_URL, CONF_VM_QUERY_URL)


def _number(lo: float, hi: float, step: float = 1, unit: str | None = None):
    config = selector.NumberSelectorConfig(
        min=lo, max=hi, step=step, mode=selector.NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _url_errors(values: dict[str, Any], keys: tuple[str, ...]) -> dict[str, str]:
    return {
        k: "invalid_url"
        for k in keys
        if values.get(k) and not str(values[k]).startswith(("http://", "https://"))
    }


def _heartbeat_errors(values: dict[str, Any]) -> dict[str, str]:
    if bool(values.get(CONF_HEARTBEAT_URL)) != bool(values.get(CONF_HEARTBEAT_TOKEN)):
        return {"base": "heartbeat_incomplete"}
    return {}


class InfraAlertsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _url_errors(user_input, (*SOURCE_URLS, CONF_LINK_BASE, CONF_HEARTBEAT_URL))
            errors |= _heartbeat_errors(user_input)
            if not errors:
                return self.async_create_entry(title="Infra alerts", data=user_input)
        schema = vol.Schema(
            {
                vol.Required(CONF_VMALERT_URL): URL,
                vol.Required(CONF_VMALERT_LOGS_URL): URL,
                vol.Required(CONF_GATUS_URL): URL,
                vol.Required(CONF_VM_QUERY_URL): URL,
                vol.Optional(CONF_LINK_BASE, default=""): URL,
                vol.Optional(CONF_HEARTBEAT_URL, default=""): URL,
                vol.Optional(CONF_HEARTBEAT_TOKEN, default=""): SECRET,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the source URLs. The reload keeps the stored state, alerts included."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _url_errors(user_input, SOURCE_URLS)
            if not errors:
                # The update listener in __init__.py reloads the entry; reloading here too
                # would make every entity unavailable twice.
                return self.async_update_and_abort(entry, data_updates=user_input)
        schema = vol.Schema({vol.Required(k): URL for k in SOURCE_URLS})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or entry.data),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> InfraAlertsOptionsFlow:
        return InfraAlertsOptionsFlow()


class InfraAlertsOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _url_errors(user_input, (CONF_LINK_BASE, CONF_HEARTBEAT_URL))
            errors |= _heartbeat_errors(user_input)
            if not errors:
                # A cleared text field is absent from user_input; store it as cleared, so it
                # doesn't fall back to the value given in the config flow.
                cleared = {k: "" for k in TEXT_OPTIONS if k not in user_input}
                return self.async_create_entry(data=cleared | user_input)
        current = {
            k: self.config_entry.options.get(k, self.config_entry.data.get(k, default))
            for k, default in DEFAULTS.items()
        }
        schema = vol.Schema(
            {
                vol.Optional(CONF_LINK_BASE): URL,
                vol.Optional(CONF_CANONICAL_HOSTS): LONG_TEXT,
                vol.Optional(CONF_GATUS_SKIP): TEXT,
                vol.Optional(CONF_HEARTBEAT_URL): URL,
                vol.Optional(CONF_HEARTBEAT_TOKEN): SECRET,
                vol.Required(CONF_SCAN_INTERVAL): _number(30, 600, unit="s"),
                vol.Required(CONF_TIMEOUT): _number(2, 30, unit="s"),
                vol.Required(CONF_MIN_RULE_RATIO): _number(0, 1, 0.05),
                vol.Required(CONF_REQUIRE_HEARTBEAT_RULE): selector.BooleanSelector(),
                vol.Required(CONF_STORM_MIN): _number(2, 100),
                vol.Required(CONF_PRUNE_DAYS): _number(1, 365, unit="d"),
                vol.Required(CONF_GATUS_FIRE_SECS): _number(0, 3600, unit="s"),
                vol.Required(CONF_GATUS_STALE_SECS): _number(60, 3600, unit="s"),
                vol.Required(CONF_SOURCE_DOWN_SECS): _number(60, 3600, unit="s"),
                vol.Optional(CONF_HOST_DOWN_RULE): TEXT,
                vol.Optional(CONF_HOST_PROBES): TEXT,
                vol.Optional(CONF_HOST_PARENTS): LONG_TEXT,
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or current),
            errors=errors,
        )
