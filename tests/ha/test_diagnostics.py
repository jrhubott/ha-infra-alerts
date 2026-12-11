"""Download diagnostics: the state and health, with the token and URLs left out."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .conftest import HEARTBEAT, VM
from .test_init import mock_sources, setup

TOKEN = "test-token-not-real"


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    mock_sources(aioclient_mock)
    aioclient_mock.post(HEARTBEAT, status=200)
    entry = await setup(hass, {"heartbeat_url": HEARTBEAT, "heartbeat_token": TOKEN})

    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    text = str(diag)
    assert TOKEN not in text
    assert VM not in text
    assert HEARTBEAT not in text
    assert diag["entry"]["options"]["heartbeat_token"] == "**REDACTED**"
    assert diag["entry"]["data"]["vmalert_url"] == "**REDACTED**"
    assert diag["entry"]["options"]["gatus_skip"] == "apps_ha-lan"

    assert diag["health"]["vmalert"] == {"unhealthy": False, "problem": ""}
    assert diag["last_update_success"] is True
    assert diag["last_cycle_error"] == ""
    assert diag["last_heartbeat_error"] == ""
    assert diag["heartbeat_configured"] is True
    assert diag["index"]["storm"] == ["backup_stale", "fs_low", "host_down"]
    assert "disk_filling_up" in diag["state"]["firing"]
