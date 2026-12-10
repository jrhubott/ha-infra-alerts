from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.infra_alerts.const import DOMAIN

from .conftest import DATA, HEARTBEAT


def no_setup():
    return patch("custom_components.infra_alerts.async_setup_entry", return_value=True)


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    with no_setup():
        result = await hass.config_entries.flow.async_configure(result["flow_id"], DATA)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA


async def test_user_flow_errors(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    bad = {**DATA, "gatus_url": "status.example.test", "heartbeat_url": HEARTBEAT}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"gatus_url": "invalid_url", "base": "heartbeat_incomplete"}


async def test_single_instance(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DOMAIN).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow_saves_and_clears(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DOMAIN)
    entry.add_to_hass(hass)
    with no_setup():
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "canonical_hosts": "host-a, host-b",
                "scan_interval": 60,
                "timeout": 10,
                "min_rule_ratio": 0.5,
                "require_heartbeat_rule": True,
                "storm_min": 5,
                "prune_days": 30,
                "gatus_fire_secs": 110,
                "gatus_stale_secs": 300,
                "source_down_secs": 300,
            },
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["require_heartbeat_rule"] is True
    assert entry.options["canonical_hosts"] == "host-a, host-b"
    assert entry.options["link_base"] == ""  # cleared, not the config flow's value


async def test_reconfigure_changes_urls(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id=DOMAIN)
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    urls = {k: DATA[k] for k in ("vmalert_logs_url", "gatus_url", "vm_query_url")}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"vmalert_url": "nope", **urls}
    )
    assert result["errors"] == {"vmalert_url": "invalid_url"}
    dead = "http://rules.example.test:1/vmalert/api/v1/rules"
    with no_setup():
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"vmalert_url": dead, **urls}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["vmalert_url"] == dead
    assert entry.data["link_base"] == DATA["link_base"]
