import json

from custom_components.infra_alerts.logic.settings import Settings
from custom_components.infra_alerts.logic.state import Reply, build_state
from custom_components.infra_alerts.logic.views import (
    ATTR_LIMIT,
    alert_attributes,
    index_attributes,
    summary_attributes,
)
from tests.factories import NOW, alert, rule, ruler_reply

S = Settings(link_base="https://grafana.example.test")


def state_for(*rules, prev=None):
    st, _ = build_state(
        {
            "vmalert": Reply(200, ruler_reply(*rules)),
            "vmalert_logs": Reply(200, ruler_reply()),
            "gatus": Reply(200, []),
        },
        None,
        prev or {},
        NOW,
        S,
    )
    return st


def test_alert_attributes_firing_and_off() -> None:
    st = state_for(
        rule("Disk", alerts=[alert("host-a", summary="full", link="/d/x")], audience="parents")
    )
    on = alert_attributes(st, "disk", {})
    assert on["summary"] == "full"
    assert on["notifier"] == "sensor.notify_group_parents"
    assert on["key"] == "disk"
    assert "instances" not in on
    st2 = state_for(rule("Disk", audience="parents"), prev=st)
    off = alert_attributes(st2, "disk", on)
    assert off["summary"] == "full"  # last known text stays for the record
    assert off["notifier"] == "sensor.notify_group_parents"


def test_alert_attributes_never_seen_firing() -> None:
    st = state_for(rule("Calm"))
    attrs = alert_attributes(st, "calm", {})
    assert attrs["title"] == "Calm"
    assert attrs["notifier"] == "sensor.notify_group_infra"


def test_index() -> None:
    st = state_for(
        rule("A", severity="critical"), rule("B"), rule("C", severity="info"), rule("D", split=True)
    )
    assert index_attributes(st) == {
        "4h": ["a"],
        "daily": ["b"],
        "never": ["c"],
        "storm": ["d"],
        "event": [],
    }


def test_summary_stays_under_limit_in_a_storm() -> None:
    alerts = [
        alert(f"host-{i}", item=f"/mnt/{i}", summary="s" * 900 + str(i), alert_id=str(i))
        for i in range(60)
    ]
    big = [rule(f"Rule{i}") for i in range(150)]
    st = state_for(rule("Split", split=True, alerts=alerts), *big)
    out = summary_attributes(st)
    assert len(json.dumps(out)) <= ATTR_LIMIT
    assert out["truncated"] is True
    assert out["sources"]["vmalert"]["ok"] is True
    assert out["storms"]["split"]["count"] == 60


def test_summary_small_is_untouched() -> None:
    st = state_for(rule("Disk", alerts=[alert("host-a", summary="full")]))
    out = summary_attributes(st)
    assert out["truncated"] is False
    assert out["firing"]["disk"]["instances"][0]["summary"] == "full"
    assert out["counts"]["vmalert"] == {"alerts": 1, "split_rules": 0, "split_instances": 0}
