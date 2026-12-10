"""The integration in a running (test) Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

import custom_components.infra_alerts as integration
from custom_components.infra_alerts.const import (
    CONF_HEARTBEAT_TOKEN,
    CONF_HEARTBEAT_URL,
    DOMAIN,
)
from tests.factories import FIXTURES, alert, load, rule, ruler_reply

from .conftest import DATA, GATUS, HEARTBEAT, QUERY, VM, VML

START = "2026-01-15T12:00:00+00:00"


def mock_sources(
    aioclient_mock: AiohttpClientMocker,
    vm: Any = None,
    vml: Any = None,
    gatus: Any = None,
    labels: Any = None,
    errors: dict[str, Any] | None = None,
) -> None:
    """Content per source (default: the good fixture); errors: source -> status or exception."""
    errors = errors or {}
    aioclient_mock.clear_requests()
    for url, name, content, default in (
        (VM, "vm", vm, "vmalert_good.json"),
        (VML, "vml", vml, "vmalert_logs_good.json"),
        (GATUS, "gatus", gatus, "gatus_good.json"),
        (QUERY, "labels", labels, "gatus_labels.json"),
    ):
        err = errors.get(name)
        if isinstance(err, int):
            aioclient_mock.get(url, status=err, text="error")
        elif err is not None:
            aioclient_mock.get(url, exc=err)
        else:
            aioclient_mock.get(url, json=content if content is not None else load(default))


async def setup(hass: HomeAssistant, options: dict[str, Any] | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=DATA,
        options={"gatus_skip": "apps_ha-lan", **(options or {})},
        unique_id=DOMAIN,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int = 61) -> None:
    """61 s: the coordinator schedules each poll a fraction of a second past the interval."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.fixture
def frozen(freezer: FrozenDateTimeFactory) -> FrozenDateTimeFactory:
    freezer.move_to(START)
    return freezer


async def test_entities_from_good_replies(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    await setup(hass)

    disk = hass.states.get("binary_sensor.infra_alert_disk_filling_up")
    assert disk.state == STATE_ON
    assert disk.attributes["summary"] == "Disk on host-a is 91% full"
    assert disk.attributes["priority"] == "medium"
    assert disk.attributes["notifier"] == "sensor.notify_group_infra"
    assert disk.attributes["buttons"][0][0] == "Open dashboard"
    assert disk.name == "Disk filling up"

    assert hass.states.get("binary_sensor.infra_alert_quiet_rule").state == STATE_OFF
    assert hass.states.get("binary_sensor.infra_alert_fs_low_host_a_var").state == STATE_ON
    assert hass.states.get("binary_sensor.infra_alert_fs_low") is None  # split parent
    assert hass.states.get("binary_sensor.infra_storm_fs_low").state == STATE_OFF
    assert hass.states.get("binary_sensor.infra_alert_shared_name_vmalert_logs") is not None

    idx = hass.states.get("sensor.infra_alerts_index").attributes
    assert "service_down" in idx["4h"]
    assert "noisy_port" in idx["never"]
    assert "fs_low_host_b_data" in idx["daily"]
    assert idx["storm"] == ["backup_stale", "fs_low", "host_down"]
    assert "gatus_apps_ha_lan" not in idx["daily"]

    summary = hass.states.get("sensor.infra_alerts_summary")
    assert int(summary.state) == 7  # Gatus endpoints wait out their 110 s first
    assert summary.attributes["sources"]["gatus"]["ok"] is True

    # Gatus fires after about two minutes of failing.
    assert hass.states.get("binary_sensor.infra_alert_gatus_apps_api").state == STATE_OFF
    await tick(hass, frozen)
    assert hass.states.get("binary_sensor.infra_alert_gatus_apps_api").state == STATE_OFF
    await tick(hass, frozen)
    api = hass.states.get("binary_sensor.infra_alert_gatus_apps_api")
    assert api.state == STATE_ON
    assert api.attributes["summary"] == "API (Apps) is failing: connection refused"
    assert api.attributes["host"] == "host-b"

    for src in ("vmalert", "vmalert_logs", "gatus"):
        assert hass.states.get(f"binary_sensor.infra_source_{src}").state == STATE_OFF


async def test_contract_sensor(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    vm = ruler_reply(rule("NoSeverity", severity="", alerts=[alert("nowhere")]))
    mock_sources(aioclient_mock, vm=vm)
    await setup(hass, {"canonical_hosts": "host-a, host-b\nhost-c"})
    state = hass.states.get("sensor.infra_contract_violations")
    kinds = state.attributes["by_kind"]
    assert kinds["missing_label"] == 1
    assert kinds["unknown_host"] >= 1
    assert kinds["unmapped_endpoint"] == 1  # apps_heater-(patio) has no label
    assert int(state.state) == sum(kinds.values())


@pytest.mark.parametrize(
    "failure",
    [
        {"vm": TimeoutError()},
        {"vm": 500},
        {"vm": None, "bad_json": True},
        {"vm": None, "empty": True},
    ],
)
async def test_failure_keeps_alerts_and_raises_watchdog(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    frozen: FrozenDateTimeFactory,
    failure: dict[str, Any],
) -> None:
    mock_sources(aioclient_mock)
    await setup(hass)
    if failure.get("bad_json"):
        aioclient_mock.clear_requests()
        aioclient_mock.get(VM, text=(FIXTURES / "malformed.json").read_text())
        aioclient_mock.get(VML, json=load("vmalert_logs_good.json"))
        aioclient_mock.get(GATUS, json=load("gatus_good.json"))
        aioclient_mock.get(QUERY, json=load("gatus_labels.json"))
    elif failure.get("empty"):
        mock_sources(aioclient_mock, vm=load("vmalert_empty.json"))
    else:
        mock_sources(aioclient_mock, errors=failure)

    for _ in range(4):
        await tick(hass, frozen)
        assert hass.states.get("binary_sensor.infra_alert_disk_filling_up").state == STATE_ON
        assert hass.states.get("binary_sensor.infra_alert_quiet_rule") is not None
        assert hass.states.get("binary_sensor.infra_source_vmalert").state == STATE_OFF
    await tick(hass, frozen, 120)
    health = hass.states.get("binary_sensor.infra_source_vmalert")
    assert health.state == STATE_ON
    assert health.attributes["problem"].startswith("Home Assistant can't read vmalert at")
    assert hass.states.get("binary_sensor.infra_alert_disk_filling_up").state == STATE_ON

    mock_sources(aioclient_mock)
    await tick(hass, frozen)
    assert hass.states.get("binary_sensor.infra_source_vmalert").state == STATE_OFF


async def test_cycle_exception_still_raises_watchdog(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    await setup(hass)
    with patch(
        "custom_components.infra_alerts.coordinator.build_state", side_effect=RuntimeError("bug")
    ):
        await tick(hass, frozen, 200)
        assert hass.states.get("binary_sensor.infra_source_gatus").state == STATE_OFF
        await tick(hass, frozen, 200)
        health = hass.states.get("binary_sensor.infra_source_gatus")
        assert health.state == STATE_ON
        assert "may be stuck" in health.attributes["problem"]
        assert health.attributes["cycle_error"] == "RuntimeError: bug"
        assert hass.states.get("binary_sensor.infra_alert_disk_filling_up").state == STATE_ON


async def test_stuck_poll_raises_watchdog_on_its_own_timer(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    entry = await setup(hass)
    coordinator = entry.runtime_data
    coordinator.update_interval = timedelta(days=1)  # no more polls: the pipeline is frozen
    coordinator.async_update_listeners()
    await tick(hass, frozen, 61)  # the poll already scheduled still runs
    for _ in range(9):
        await tick(hass, frozen, 30)
        assert hass.states.get("binary_sensor.infra_source_vmalert").state == STATE_OFF
    await tick(hass, frozen, 60)  # last good reply now over 5 minutes old
    assert hass.states.get("binary_sensor.infra_source_vmalert").state == STATE_ON


async def test_state_survives_restart_with_source_down(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    mock_sources(aioclient_mock, errors={"vm": TimeoutError(), "vml": 500, "gatus": TimeoutError()})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("binary_sensor.infra_alert_disk_filling_up").state == STATE_ON
    assert hass.states.get("binary_sensor.infra_alert_fs_low_host_a_var").state == STATE_ON
    assert "quiet_rule" in hass.states.get("sensor.infra_alerts_index").attributes["daily"]


async def test_seeds_from_jinja_sensor(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    hass.states.async_set(
        "sensor.infra_alerts",
        "1",
        {
            "rules": {
                "fs_low_host_z_old": {
                    "source": "vmalert",
                    "title": "Old",
                    "remind": "daily",
                    "rule": "fs_low",
                }
            },
            "firing": {},
            "sources": {},
            "gatus_since": {"gatus_apps_api": "2026-01-15T11:50:00+00:00"},
            "storms": {},
            "split_seen": {
                "fs_low_host_z_old": {
                    "source": "vmalert",
                    "rule": "fs_low",
                    "title": "Old",
                    "remind": "daily",
                    "host": "host-z",
                    "item": "old",
                    "notifier": "sensor.notify_group_infra",
                    "quiet": True,
                    "last_seen": "2026-01-10T00:00:00+00:00",
                }
            },
            "gatus_hosts": {},
        },
    )
    mock_sources(aioclient_mock)
    await setup(hass)
    old = hass.states.get("binary_sensor.infra_alert_fs_low_host_z_old")
    assert old.state == STATE_OFF
    assert old.attributes["notifier"] == "[]"
    assert hass.states.get("binary_sensor.infra_alert_gatus_apps_api").state == STATE_ON


async def test_pruned_instance_entity_is_removed(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    await setup(hass)
    entity_id = "binary_sensor.infra_alert_fs_low_host_b_data"
    assert er.async_get(hass).async_get(entity_id) is not None
    quiet = load("vmalert_good.json")
    for g in quiet["data"]["groups"]:
        for r in g["rules"]:
            if r["name"] == "FsLow":
                r["alerts"] = [a for a in r["alerts"] if a["labels"]["a2_host"] == "host-a"]
    mock_sources(aioclient_mock, vm=quiet)
    await tick(hass, frozen)
    assert hass.states.get(entity_id).state == STATE_OFF
    await tick(hass, frozen, 31 * 86400)
    assert er.async_get(hass).async_get(entity_id) is None
    assert hass.states.get(entity_id) is None


async def test_storm(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    alerts = [alert(f"host-{i}", item="/", alert_id=str(i)) for i in range(5)]
    vm = ruler_reply(rule("FsLow", split=True, severity="critical", alerts=alerts))
    mock_sources(aioclient_mock, vm=vm)
    await setup(hass)
    storm = hass.states.get("binary_sensor.infra_storm_fs_low")
    assert storm.state == STATE_ON
    assert storm.attributes["count"] == 5
    assert storm.attributes["priority"] == "high"
    assert storm.attributes["group"] == "infra-fs-low"
    member = hass.states.get("binary_sensor.infra_alert_fs_low_host_0")
    assert member.attributes["notifier"] == "[]"


async def test_heartbeat(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    aioclient_mock.post(HEARTBEAT, status=200)
    await setup(hass, {CONF_HEARTBEAT_URL: HEARTBEAT, CONF_HEARTBEAT_TOKEN: "test-token"})
    posts = [c for c in aioclient_mock.mock_calls if c[0] == "POST"]
    assert len(posts) == 1
    _, url, _, headers = posts[0]
    assert url.query["success"] == "true"
    assert headers["Authorization"] == "Bearer test-token"


async def test_no_heartbeat_when_not_configured(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    mock_sources(aioclient_mock)
    await setup(hass)
    assert not [c for c in aioclient_mock.mock_calls if c[0] == "POST"]


async def test_event_rules_go_through_alert2_report(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    calls: list[ServiceCall] = []

    async def report(call: ServiceCall) -> None:
        calls.append(call)

    hass.services.async_register("alert2", "report", report)
    ev_rule = rule("UserLogin", a2_kind="event")
    mock_sources(aioclient_mock, vm=ruler_reply(ev_rule))
    await setup(hass)
    assert hass.states.get("binary_sensor.infra_alert_user_login") is not None
    assert "user_login" in hass.states.get("sensor.infra_alerts_index").attributes["event"]

    fired = rule("UserLogin", a2_kind="event", alerts=[alert("host-a", summary="login from x")])
    mock_sources(aioclient_mock, vm=ruler_reply(fired))
    await tick(hass, frozen)
    await tick(hass, frozen)
    assert [c.data for c in calls] == [
        {"domain": "infra", "name": "user_login", "message": "login from x"}
    ]


async def test_reconfigure_reloads_once(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, frozen: FrozenDateTimeFactory
) -> None:
    """Each reload makes every entity unavailable for a moment; a second one is a second gap."""
    mock_sources(aioclient_mock)
    entry = await setup(hass)
    urls = {k: DATA[k] for k in ("vmalert_logs_url", "gatus_url", "vm_query_url")}
    with patch.object(
        integration, "async_setup_entry", wraps=integration.async_setup_entry
    ) as setups:
        result = await entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"vmalert_url": VM.replace(":8428", ":8429"), **urls}
        )
        await hass.async_block_till_done(wait_background_tasks=True)
    assert result["reason"] == "reconfigure_successful"
    assert setups.call_count == 1
