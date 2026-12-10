"""build_state(): parity with infra_state() in infra_alerts.jinja, plus the fixes."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from custom_components.infra_alerts.logic.settings import Settings
from custom_components.infra_alerts.logic.state import Reply, alert_index, build_state, off_notifier
from tests.factories import (
    LINK_BASE,
    NOW,
    alert,
    endpoint,
    labels_reply,
    rule,
    ruler_reply,
)


def ok(content: Any) -> Reply:
    return Reply(200, content)


def run(
    s: Settings,
    vm: Any = None,
    vml: Any = None,
    gatus: Any = None,
    labels: Any = None,
    prev: dict[str, Any] | None = None,
    now=NOW,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Replies may be content (wrapped as HTTP 200) or a Reply."""

    def wrap(x: Any) -> Reply | None:
        if x is None or isinstance(x, Reply):
            return x
        return ok(x)

    return build_state(
        {"vmalert": wrap(vm), "vmalert_logs": wrap(vml), "gatus": wrap(gatus)},
        wrap(labels),
        prev or {},
        now,
        s,
    )


EMPTY_GATUS: list[dict[str, Any]] = []


# --- vmalert rules ---------------------------------------------------------------------------


def test_rule_entry_fields(settings: Settings) -> None:
    vm = ruler_reply(
        rule(
            "DiskFillingUp",
            alerts=[alert("host-a", summary="disk at 91%", link="/d/disk?var-node=host-a")],
        ),
        rule("QuietRule"),
    )
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    assert st["rules"]["disk_filling_up"] == {
        "source": "vmalert",
        "title": "Disk filling up",
        "remind": "daily",
        "split": False,
        "notifier": "sensor.notify_group_infra",
        "priority": "medium",
        "push_level": "",
    }
    assert "quiet_rule" in st["rules"]
    e = st["firing"]["disk_filling_up"]
    url = LINK_BASE + "/d/disk?var-node=host-a"
    assert e["summary"] == "disk at 91%"
    assert e["url"] == url
    assert e["buttons"] == [["Open dashboard", "URI", url], ["Acknowledge", "ACK", "self"]]
    assert e["host"] == "host-a"
    assert e["hosts"] == ["host-a"]
    assert e["group"] == ""
    assert e["instance_count"] == 1
    assert list(st["firing"]) == ["disk_filling_up"]


def test_severity_audience_remind_labels(settings: Settings) -> None:
    vm = ruler_reply(
        rule("Crit", severity="critical", alerts=[alert("h")]),
        rule("Info", severity="info", alerts=[alert("h")]),
        rule("NoSeverity", severity="", alerts=[alert("h")]),
        rule("Family", alerts=[alert("h")], audience="parents", remind="4h"),
    )
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    f = st["firing"]
    assert (f["crit"]["priority"], f["crit"]["push_level"], f["crit"]["remind"]) == (
        "high",
        "critical-first",
        "4h",
    )
    assert (f["info"]["priority"], f["info"]["push_level"], f["info"]["remind"]) == (
        "low",
        "passive",
        "never",
    )
    assert f["no_severity"]["severity"] == "warning"
    assert f["family"]["notifier"] == "sensor.notify_group_parents"
    assert f["family"]["remind"] == "4h"


def test_summaries_unique_joined_and_capped(settings: Settings) -> None:
    alerts = [alert("h", summary="same"), alert("h", summary="same"), alert("h", summary="other")]
    long = [alert("h", summary=str(i) * 600, alert_id=str(i)) for i in range(3)]
    vm = ruler_reply(rule("Many", alerts=alerts), rule("Long", alerts=long))
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    assert st["firing"]["many"]["summary"] == "same; other"
    assert st["firing"]["many"]["instance_count"] == 3
    assert len(st["firing"]["long"]["summary"]) == 1000


def test_no_summary_uses_title_and_no_link_uses_source_ui(settings: Settings) -> None:
    vm = ruler_reply(rule("NoText", alerts=[alert("h")]))
    vml = ruler_reply(rule("LogThing", alerts=[alert("h")]))
    st, _ = run(settings, vm, vml, EMPTY_GATUS)
    assert st["firing"]["no_text"]["summary"] == "No text"
    assert st["firing"]["no_text"]["url"] == settings.ui_urls["vmalert"]
    assert st["firing"]["no_text"]["buttons"][0][0] == "Open vmalert"
    assert st["firing"]["log_thing"]["url"] == settings.ui_urls["vmalert_logs"]


def test_pending_alerts_are_not_firing(settings: Settings) -> None:
    vm = ruler_reply(rule("Pending", alerts=[alert("h", state="pending")]))
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    assert st["firing"] == {}
    assert "pending" in st["rules"]


def test_multi_host_rule_lists_instances(settings: Settings) -> None:
    alerts = [alert(f"host-{i}", summary=f"s{i}", alert_id=str(i)) for i in range(12)]
    st, _ = run(settings, ruler_reply(rule("Spread", alerts=alerts)), ruler_reply(), EMPTY_GATUS)
    e = st["firing"]["spread"]
    assert e["host"] == ""
    assert len(e["hosts"]) == 12
    assert len(e["instances"]) == 10
    assert e["instance_count"] == 12


def test_key_collision_between_rulers(settings: Settings) -> None:
    vm = ruler_reply(rule("SameName", alerts=[alert("h", summary="metrics")]))
    vml = ruler_reply(rule("SameName", alerts=[alert("h", summary="logs")]))
    st, _ = run(settings, vm, vml, EMPTY_GATUS)
    assert st["firing"]["same_name"]["summary"] == "metrics"
    assert st["firing"]["same_name_vmalert_logs"]["summary"] == "logs"
    assert st["rules"]["same_name_vmalert_logs"]["source"] == "vmalert_logs"


def test_key_collision_holds_while_vmalert_is_down(settings: Settings) -> None:
    vm = ruler_reply(rule("SameName"))
    vml = ruler_reply(rule("SameName"))
    st, _ = run(settings, vm, vml, EMPTY_GATUS)
    st2, _ = run(settings, Reply(None, error="timeout"), vml, EMPTY_GATUS, prev=st)
    assert set(st2["rules"]) == {"same_name", "same_name_vmalert_logs"}


def test_same_name_twice_in_one_ruler_merges(settings: Settings) -> None:
    vm = ruler_reply(
        rule("Twice", alerts=[alert("a", summary="one")]),
        rule("Twice", alerts=[alert("b", summary="two")]),
        groups=2,
    )
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    e = st["firing"]["twice"]
    assert e["summary"] == "one; two"
    assert e["hosts"] == ["a", "b"]
    assert e["instance_count"] == 2


def test_heartbeat_rule_is_never_an_alert(settings: Settings) -> None:
    vm = ruler_reply(rule("Watchdog", alerts=[alert("h")]))
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    assert st["rules"] == {}
    assert st["firing"] == {}


# --- split rules -----------------------------------------------------------------------------


def split_rule(n: int, name: str = "FsLow", **kw: Any) -> dict[str, Any]:
    alerts = [
        alert(f"host-{i}", item=f"/m{i}", summary=f"fs {i}", alert_id=str(i), link=f"/d/fs?i={i}")
        for i in range(n)
    ]
    return rule(name, split=True, alerts=alerts, **kw)


def test_split_instances(settings: Settings) -> None:
    vm = ruler_reply(
        split_rule(2),
        rule("NodeDown", split=True, alerts=[alert("", summary="gone")]),
    )
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    assert "fs_low" not in st["firing"]
    assert st["rules"]["fs_low"]["split"] is True
    e = st["firing"]["fs_low_host_0_m0"]
    assert e["title"] == "Fs low · /m0 (host-0)"
    assert e["rule"] == "fs_low"
    assert e["group"] == "infra-fs-low"
    assert e["item"] == "/m0"
    assert e["url"] == LINK_BASE + "/d/fs?i=0"
    assert st["rules"]["fs_low_host_0_m0"] == {
        "source": "vmalert",
        "title": "Fs low · /m0 (host-0)",
        "remind": "daily",
        "rule": "fs_low",
    }
    assert st["split_seen"]["fs_low_host_0_m0"]["last_seen"] == NOW.isoformat()
    assert "node_down_unknown" in st["firing"]  # no a2_host -> 'unknown'
    idx = alert_index(st)
    assert "fs_low" in idx["storm"]
    assert "fs_low" not in idx["daily"]
    assert "fs_low_host_0_m0" in idx["daily"]


def test_split_duplicate_instance_merges_summary(settings: Settings) -> None:
    alerts = [alert("h", item="i", summary="a", alert_id="1"), alert("h", item="i", summary="b")]
    st, _ = run(settings, ruler_reply(rule("Dup", split=True, alerts=alerts)), ruler_reply(), [])
    assert st["firing"]["dup_h_i"]["summary"] == "a; b"


def test_split_instance_kept_after_clearing_then_pruned(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(split_rule(1)), ruler_reply(), EMPTY_GATUS)
    quiet = ruler_reply(split_rule(0))
    st2, _ = run(settings, quiet, ruler_reply(), EMPTY_GATUS, prev=st, now=NOW + timedelta(days=29))
    assert "fs_low_host_0_m0" in st2["rules"]
    assert "fs_low_host_0_m0" not in st2["firing"]
    st3, _ = run(
        settings, quiet, ruler_reply(), EMPTY_GATUS, prev=st2, now=NOW + timedelta(days=31)
    )
    assert "fs_low_host_0_m0" not in st3["rules"]
    assert "fs_low_host_0_m0" not in alert_index(st3)["daily"]


def test_split_instances_never_pruned_while_source_down(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(split_rule(1)), ruler_reply(), EMPTY_GATUS)
    down = Reply(None, error="connection refused")
    st2, _ = run(settings, down, ruler_reply(), EMPTY_GATUS, prev=st, now=NOW + timedelta(days=60))
    assert "fs_low_host_0_m0" in st2["split_seen"]
    assert "fs_low_host_0_m0" in st2["firing"]  # last good list


# --- storms ----------------------------------------------------------------------------------


def test_storm_quiets_members_and_their_all_clear(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(split_rule(5, severity="critical")), ruler_reply(), [])
    storm = st["storms"]["fs_low"]
    assert storm["count"] == 5
    assert storm["hosts"] == [f"host-{i}" for i in range(5)]
    assert storm["since"] == NOW.isoformat()
    for i in range(5):
        k = f"fs_low_host_{i}_m{i}"
        assert st["firing"][k]["notifier"] == "[]"
        assert st["firing"][k]["quiet"] is True
        assert st["split_seen"][k]["quiet"] is True
    later = NOW + timedelta(minutes=1)
    st2, _ = run(settings, ruler_reply(split_rule(0)), ruler_reply(), [], prev=st, now=later)
    assert st2["storms"] == {}
    assert off_notifier(st2, "fs_low_host_0_m0") == "[]"


def test_storm_keeps_its_start_time(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(split_rule(6)), ruler_reply(), [])
    st2, _ = run(
        settings,
        ruler_reply(split_rule(6)),
        ruler_reply(),
        [],
        prev=st,
        now=NOW + timedelta(minutes=5),
    )
    assert st2["storms"]["fs_low"]["since"] == NOW.isoformat()


def test_below_storm_threshold_notifies_normally(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(split_rule(4)), ruler_reply(), [])
    assert st["storms"] == {}
    assert st["firing"]["fs_low_host_0_m0"]["notifier"] == "sensor.notify_group_infra"
    assert off_notifier(st, "fs_low_host_0_m0") == "sensor.notify_group_infra"


def test_instance_still_firing_after_storm_notifies_again(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(split_rule(5)), ruler_reply(), [])
    st2, _ = run(settings, ruler_reply(split_rule(1)), ruler_reply(), [], prev=st)
    assert st2["firing"]["fs_low_host_0_m0"]["notifier"] == "sensor.notify_group_infra"
    assert off_notifier(st2, "fs_low_host_0_m0") == "sensor.notify_group_infra"
    assert off_notifier(st2, "fs_low_host_3_m3") == "[]"


# --- last good list and validation -----------------------------------------------------------


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        (Reply(None, error="timeout"), "timeout"),
        (Reply(500, "oops"), "HTTP 500"),
        (Reply(200, {"status": "error"}), "unexpected response"),
        (Reply(200, "<html>"), "unexpected response"),
        (Reply(200, ruler_reply()), "only 0 rules, last good reply had 3"),
    ],
)
def test_bad_reply_keeps_last_good_entries(settings: Settings, reply: Reply, problem: str) -> None:
    vm = ruler_reply(rule("A", alerts=[alert("h")]), rule("B"), rule("C"))
    st, _ = run(settings, vm, ruler_reply(), EMPTY_GATUS)
    st2, _ = run(
        settings, reply, ruler_reply(), EMPTY_GATUS, prev=st, now=NOW + timedelta(minutes=1)
    )
    assert st2["firing"]["a"] == st["firing"]["a"]
    assert set(st2["rules"]) == {"a", "b", "c"}
    src = st2["sources"]["vmalert"]
    assert src["ok"] is False
    assert problem in src["problem"]
    assert "rules.example.test:8428" in src["problem"]
    assert src["last_ok"] == NOW.isoformat()
    assert src["count"] == 3
    assert alert_index(st2) == alert_index(st)


def test_partial_reply_rejected_by_ratio(settings: Settings) -> None:
    full = ruler_reply(*[rule(f"R{i}") for i in range(10)])
    st, _ = run(settings, full, ruler_reply(), EMPTY_GATUS)
    partial = ruler_reply(*[rule(f"R{i}") for i in range(4)])
    st2, _ = run(settings, partial, ruler_reply(), EMPTY_GATUS, prev=st)
    assert st2["sources"]["vmalert"]["ok"] is False
    assert len(st2["rules"]) == 10
    half = ruler_reply(*[rule(f"R{i}") for i in range(5)])
    st3, _ = run(settings, half, ruler_reply(), EMPTY_GATUS, prev=st)
    assert st3["sources"]["vmalert"]["ok"] is True
    assert len(st3["rules"]) == 5


def test_required_heartbeat_rule(settings: Settings) -> None:
    s = Settings(**{**settings.__dict__, "require_heartbeat_rule": True})
    st, _ = run(s, ruler_reply(rule("A")), ruler_reply(rule("Watchdog", alerts=[alert("h")])), [])
    assert st["sources"]["vmalert"]["ok"] is False
    assert "Watchdog" in st["sources"]["vmalert"]["problem"]
    assert st["sources"]["vmalert_logs"]["ok"] is True
    pending = ruler_reply(rule("Watchdog", alerts=[alert("h", state="pending")]))
    st2, _ = run(s, pending, ruler_reply(rule("Watchdog", alerts=[alert("h")])), [])
    assert st2["sources"]["vmalert"]["ok"] is False


def test_first_ever_reply_has_no_ratio_check(settings: Settings) -> None:
    st, _ = run(settings, ruler_reply(), ruler_reply(), [])
    assert st["sources"]["vmalert"]["ok"] is True


# --- Gatus -----------------------------------------------------------------------------------


def test_gatus_fires_after_110_seconds(settings: Settings) -> None:
    failing = [endpoint("apps_web", name="Web", errors=["connection refused"])]
    st, _ = run(settings, ruler_reply(), ruler_reply(), failing)
    assert "gatus_apps_web" not in st["firing"]
    assert st["gatus_since"] == {"gatus_apps_web": NOW.isoformat()}
    st2, _ = run(
        settings, ruler_reply(), ruler_reply(), failing, prev=st, now=NOW + timedelta(seconds=60)
    )
    assert "gatus_apps_web" not in st2["firing"]
    st3, _ = run(
        settings, ruler_reply(), ruler_reply(), failing, prev=st2, now=NOW + timedelta(seconds=120)
    )
    e = st3["firing"]["gatus_apps_web"]
    assert e["summary"] == "Web (Apps) is failing: connection refused"
    assert e["url"] == "http://status.example.test:8080/endpoints/apps_web"
    assert e["buttons"][0] == ["Open Gatus", "URI", e["url"]]
    assert (e["severity"], e["remind"], e["notifier"]) == (
        "warning",
        "daily",
        "sensor.notify_group_infra",
    )
    assert e["instances"][0]["since"] == NOW.isoformat()


def test_gatus_summary_joins_errors_and_failed_conditions(settings: Settings) -> None:
    ep = endpoint(
        "apps_api", name="API", errors=["timeout"], failed_conditions=["[STATUS] (503) == 200"]
    )
    prev = {"gatus_since": {"gatus_apps_api": (NOW - timedelta(minutes=5)).isoformat()}}
    st, _ = run(settings, ruler_reply(), ruler_reply(), [ep], prev=prev)
    assert (
        st["firing"]["gatus_apps_api"]["summary"]
        == "API (Apps) is failing: timeout; [STATUS] (503) == 200"
    )


def test_gatus_recovery_clears_first_failure(settings: Settings) -> None:
    prev = {"gatus_since": {"gatus_apps_web": (NOW - timedelta(minutes=5)).isoformat()}}
    st, _ = run(settings, ruler_reply(), ruler_reply(), [endpoint("apps_web")], prev=prev)
    assert st["gatus_since"] == {}
    assert st["firing"] == {}


def test_gatus_skip_and_empty_results(settings: Settings) -> None:
    eps = [
        endpoint("apps_ha-lan", success=False),
        {"key": "apps_new", "name": "New", "group": "Apps", "results": []},
    ]
    st, _ = run(settings, ruler_reply(), ruler_reply(), eps)
    assert st["rules"] == {}


def test_gatus_host_from_labels_and_memory(settings: Settings) -> None:
    eps = [endpoint("apps_web", success=False), endpoint("jobs_push", success=False)]
    prev = {
        "gatus_since": {
            k: (NOW - timedelta(minutes=5)).isoformat()
            for k in ("gatus_apps_web", "gatus_jobs_push")
        }
    }
    st, _ = run(
        settings,
        ruler_reply(),
        ruler_reply(),
        eps,
        labels=labels_reply(apps_web="host-a", jobs_push="host-b"),
        prev=prev,
    )
    assert st["firing"]["gatus_apps_web"]["host"] == "host-a"
    # Gatus reloads: the push endpoint's series is gone until it next pushes.
    st2, _ = run(
        settings, ruler_reply(), ruler_reply(), eps, labels=labels_reply(apps_web="host-a"), prev=st
    )
    assert st2["firing"]["gatus_jobs_push"]["host"] == "host-b"
    st3, _ = run(
        settings, ruler_reply(), ruler_reply(), eps, labels=Reply(None, error="timeout"), prev=st2
    )
    assert st3["firing"]["gatus_jobs_push"]["host"] == "host-b"
    st4, _ = run(
        settings, ruler_reply(), ruler_reply(), eps, prev={"gatus_since": prev["gatus_since"]}
    )
    assert st4["firing"]["gatus_apps_web"]["host"] == "unmapped"


def test_gatus_stale_results(settings: Settings) -> None:
    old = [endpoint("apps_web", ts="2026-01-15T11:50:00Z")]
    st, _ = run(settings, ruler_reply(), ruler_reply(), old)
    assert st["sources"]["gatus"]["ok"] is True
    assert st["sources"]["gatus"]["problem"].startswith(
        "Gatus answers but hasn't checked anything since"
    )
    fresh = [endpoint("apps_web", ts="2026-01-15T11:58:00Z")]
    st2, _ = run(settings, ruler_reply(), ruler_reply(), fresh)
    assert st2["sources"]["gatus"]["problem"] == ""


def test_gatus_empty_list_after_good_one_is_rejected(settings: Settings) -> None:
    eps = [endpoint(f"apps_{i}") for i in range(4)]
    st, _ = run(settings, ruler_reply(), ruler_reply(), eps)
    st2, _ = run(settings, ruler_reply(), ruler_reply(), [], prev=st)
    assert st2["sources"]["gatus"]["ok"] is False
    assert len(st2["rules"]) == 4


def test_gatus_down_keeps_first_failure_times(settings: Settings) -> None:
    prev_since = {"gatus_apps_web": (NOW - timedelta(seconds=30)).isoformat()}
    st, _ = run(
        settings, ruler_reply(), ruler_reply(), Reply(502), prev={"gatus_since": prev_since}
    )
    assert st["gatus_since"] == prev_since


# --- host suppression and events ---------------------------------------------------------------


def test_host_suppression(settings: Settings) -> None:
    s = Settings(
        **{
            **settings.__dict__,
            "host_parents": {"guest-1": "host-a"},
            "host_probes": ("infra_host-c",),
        }
    )
    vm = ruler_reply(
        rule("HostDown", split=True, severity="critical", alerts=[alert("host-a")]),
        rule("DiskLow", alerts=[alert("host-a", summary="disk")]),
        rule("GuestSlow", alerts=[alert("guest-1")]),
        rule("Other", alerts=[alert("host-b")]),
        rule("Mixed", alerts=[alert("host-a"), alert("host-b")]),
        rule("OnC", alerts=[alert("host-c")]),
    )
    since = {"gatus_infra_host_c": (NOW - timedelta(minutes=5)).isoformat()}
    st, _ = run(
        s,
        vm,
        ruler_reply(),
        [endpoint("infra_host-c", success=False)],
        labels=labels_reply(**{"infra_host-c": "host-c"}),
        prev={"gatus_since": since},
    )
    f = st["firing"]
    assert f["disk_low"]["notifier"] == "[]"
    assert f["disk_low"]["suppressed_by"] == "host_down_host_a"
    assert f["guest_slow"]["suppressed_by"] == "host_down_host_a"
    assert f["on_c"]["suppressed_by"] == "gatus_infra_host_c"
    assert f["other"]["notifier"] == "sensor.notify_group_infra"
    assert "suppressed_by" not in f["mixed"]
    assert f["host_down_host_a"]["notifier"] == "sensor.notify_group_infra"
    assert f["host_down_host_a"]["hiding"] == ["Disk low", "Guest slow"]
    assert f["host_down_host_a"]["summary"].endswith("Also hiding: Disk low, Guest slow.")
    assert off_notifier(st, "disk_low") == "[]"


def test_event_rules_report_once_per_instance(settings: Settings) -> None:
    ev = rule(
        "UserLoggedIn", alerts=[alert("host-a", summary="login", alert_id="9")], a2_kind="event"
    )
    known = {"events_seen": {}, "rules": {"user_logged_in": {"source": "vmalert", "kind": "event"}}}
    _, waiting = run(settings, ruler_reply(ev), ruler_reply(), [], prev={"events_seen": {}})
    assert waiting == []  # its Alert2 event alert isn't declared yet
    st, new = run(settings, ruler_reply(ev), ruler_reply(), [], prev=known)
    assert new == [
        {
            "key": "user_logged_in",
            "id": "user_logged_in|9|2026-01-15T11:00:00Z",
            "message": "login",
            "host": "host-a",
            "item": "",
        }
    ]
    assert "user_logged_in" not in st["firing"]
    assert alert_index(st)["event"] == ["user_logged_in"]
    assert "user_logged_in" not in alert_index(st)["daily"]
    _, again = run(settings, ruler_reply(ev), ruler_reply(), [], prev=st)
    assert again == []
    ev2 = rule(
        "UserLoggedIn",
        alerts=[alert("host-a", summary="login", alert_id="9", active_at="2026-01-15T11:30:00Z")],
        a2_kind="event",
    )
    _, third = run(settings, ruler_reply(ev2), ruler_reply(), [], prev=st)
    assert len(third) == 1


def test_first_run_records_events_without_reporting(settings: Settings) -> None:
    ev = rule("UserLoggedIn", alerts=[alert("host-a")], a2_kind="event")
    st, new = run(settings, ruler_reply(ev), ruler_reply(), [])
    assert new == []
    assert len(st["events_seen"]) == 1


def test_old_events_pruned(settings: Settings) -> None:
    prev = {
        "events_seen": {"x|1|t": (NOW - timedelta(days=31)).isoformat(), "y|1|t": NOW.isoformat()}
    }
    st, _ = run(settings, ruler_reply(), ruler_reply(), [], prev=prev)
    assert list(st["events_seen"]) == ["y|1|t"]


def test_off_notifier_defaults(settings: Settings) -> None:
    vm = ruler_reply(rule("Family", audience="parents"))
    st, _ = run(settings, vm, ruler_reply(), [endpoint("apps_web")])
    assert off_notifier(st, "family") == "sensor.notify_group_parents"
    assert off_notifier(st, "gatus_apps_web") == "sensor.notify_group_infra"
