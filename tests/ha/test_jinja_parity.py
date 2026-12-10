"""Parity: the Jinja pipeline (tests/parity/infra_alerts.jinja, run by HA's own template engine)
and build_state() turn the same replies, cycle after cycle, into the same alerts."""

from __future__ import annotations

import json
import shutil
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template, async_load_custom_templates
from homeassistant.util import dt as dt_util

from custom_components.infra_alerts.logic.settings import Settings
from custom_components.infra_alerts.logic.state import Reply, build_state
from tests.factories import LINK_BASE, alert, endpoint, load, rule, ruler_reply

PARITY = Path(__file__).parent.parent / "parity"
SETTINGS = Settings(
    link_base=LINK_BASE,
    ui_urls={
        "vmalert": "http://rules.example.test:8428/vmalert/",
        "vmalert_logs": "http://logs.example.test:8881/",
        "gatus": "http://status.example.test:8080/",
    },
    gatus_ui="http://status.example.test:8080",
    gatus_skip=("apps_ha-lan",),
    min_rule_ratio=0.0,  # the Jinja had no such check (fix 2), so it is off here
)
RENDER = (
    "{% from 'infra_alerts.jinja' import infra_state %}{{ infra_state(vm, vml, gatus, hosts) }}"
)


def as_jinja(reply: Reply | None) -> Any:
    """What rest_command + continue_on_error gave the Jinja: {status, content} or undefined."""
    if reply is None or reply.status is None:
        return None
    return {"status": reply.status, "content": reply.content}


class Both:
    """Runs one cycle through each pipeline and keeps each one's own previous state."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.py: dict[str, Any] = {}
        self.jinja: dict[str, Any] = {}
        self.firing_seen: set[str] = set()

    async def cycle(self, vm, vml, gatus, labels) -> None:
        replies = {"vmalert": vm, "vmalert_logs": vml, "gatus": gatus}
        self.py, _ = build_state(replies, labels, self.py, dt_util.now(), SETTINGS)
        self.hass.states.async_set("sensor.infra_alerts", "0", deepcopy(self.jinja))
        out = Template(RENDER, self.hass).async_render(
            {
                "vm": as_jinja(vm),
                "vml": as_jinja(vml),
                "gatus": as_jinja(gatus),
                "hosts": as_jinja(labels),
            },
            parse_result=False,
        )
        self.jinja = json.loads(out)
        self.compare()
        self.firing_seen |= set(self.jinja["firing"])

    def compare(self) -> None:
        py, jj = self.py, self.jinja
        assert py["rules"] == jj["rules"]
        assert py["firing"] == jj["firing"]
        assert py["gatus_since"] == jj["gatus_since"]
        assert py["storms"] == jj["storms"]
        assert py["split_seen"] == jj["split_seen"]
        assert {k: v["a2_host"] for k, v in py["gatus_labels"].items()} == jj["gatus_hosts"]
        for src, info in jj["sources"].items():
            assert py["sources"][src]["ok"] == info["ok"]
            assert py["sources"][src]["last_ok"] == info["last_ok"]
            assert bool(py["sources"][src]["problem"]) == bool(info["problem"])


def ok(content: Any) -> Reply:
    return Reply(200, content)


async def test_parity_over_a_day_of_cycles(
    hass: HomeAssistant, tmp_path: Path, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-01-15T12:00:00+00:00")
    hass.config.config_dir = str(tmp_path)
    shutil.copytree(PARITY, tmp_path / "custom_templates")
    await async_load_custom_templates(hass)

    both = Both(hass)
    vm, vml = ok(load("vmalert_good.json")), ok(load("vmalert_logs_good.json"))
    gatus, labels = ok(load("gatus_good.json")), ok(load("gatus_labels.json"))

    async def step(seconds: int, *replies: Reply | None) -> None:
        freezer.tick(timedelta(seconds=seconds))
        await both.cycle(*replies)

    await step(0, vm, vml, gatus, labels)
    await step(60, vm, vml, gatus, labels)
    await step(60, vm, vml, gatus, labels)  # Gatus failures past 110 s fire
    assert "gatus_apps_api" in both.py["firing"]

    # Gatus reloads: push endpoints' labelled series are gone for a while.
    await step(60, vm, vml, gatus, ok(load("gatus_labels.json") | {"data": {"result": []}}))
    await step(60, vm, vml, gatus, Reply(None, error="timeout"))

    # A source goes down in each way, then comes back.
    await step(60, Reply(None, error="timeout"), vml, gatus, labels)
    await step(60, vm, Reply(503), gatus, labels)
    await step(60, vm, ok({"status": "error"}), Reply(200, "not a list"), labels)
    await step(60, vm, vml, gatus, labels)

    # Storm on a split rule, then it clears.
    storm = load("vmalert_good.json")
    storm["data"]["groups"][0]["rules"].append(
        rule(
            "GuestBackupStale",
            split=True,
            alerts=[alert("hv-1", item=f"{100 + i} guest-{i}", alert_id=str(i)) for i in range(6)],
        )
    )
    await step(60, ok(storm), vml, gatus, labels)
    assert both.py["storms"]
    await step(60, ok(storm), vml, gatus, labels)
    await step(60, vm, vml, gatus, labels)

    # A name both rulers use, and a rule firing twice in one ruler.
    dup_vm = ruler_reply(
        rule("SharedName", alerts=[alert("host-a", summary="a")]),
        rule("SharedName", alerts=[alert("host-b", summary="b")]),
        groups=2,
    )
    dup_vml = ruler_reply(rule("SharedName", alerts=[alert("host-c", summary="c")]))
    await step(60, ok(dup_vm), ok(dup_vml), ok([endpoint("apps_web-ui")]), labels)

    # A month later the quiet split instances are pruned.
    await step(31 * 86400, vm, vml, gatus, labels)
    await step(60, vm, vml, gatus, labels)
    assert not any(k.startswith("guest_backup_stale_") for k in both.py["rules"])

    # The comparison was not vacuous: these all fired in both pipelines along the way.
    assert {
        "disk_filling_up",
        "fs_low_host_a_var",
        "gatus_apps_api",
        "gatus_apps_heater_patio",
        "guest_backup_stale_hv_1_100_guest_0",
        "shared_name_vmalert_logs",
    } <= both.firing_seen
