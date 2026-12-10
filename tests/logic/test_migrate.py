from datetime import timedelta

from custom_components.infra_alerts.logic.migrate import seed_from_jinja
from custom_components.infra_alerts.logic.settings import Settings
from custom_components.infra_alerts.logic.state import Reply, alert_index, build_state, off_notifier
from tests.factories import NOW, endpoint, rule, ruler_reply

JINJA_ATTRS = {
    "rules": {
        "fs_low": {"source": "vmalert", "title": "Fs low", "remind": "daily", "split": True},
        "fs_low_host_a_var": {
            "source": "vmalert",
            "title": "Fs low · /var (host-a)",
            "remind": "daily",
            "rule": "fs_low",
        },
        "gatus_apps_web": {"source": "gatus", "title": "Web", "remind": "daily"},
    },
    "firing": {
        "gatus_apps_web": {
            "source": "gatus",
            "title": "Web",
            "notifier": "sensor.notify_group_infra",
            "summary": "x",
        },
    },
    "sources": {"vmalert": {"ok": True, "problem": "", "last_ok": NOW.isoformat()}},
    "gatus_since": {"gatus_apps_web": (NOW - timedelta(minutes=10)).isoformat()},
    "storms": {},
    "split_seen": {
        "fs_low_host_a_var": {
            "source": "vmalert",
            "rule": "fs_low",
            "title": "Fs low · /var (host-a)",
            "remind": "daily",
            "host": "host-a",
            "item": "/var",
            "notifier": "sensor.notify_group_infra",
            "quiet": True,
            "last_seen": (NOW - timedelta(days=2)).isoformat(),
        }
    },
    "gatus_hosts": {"apps_web": "host-a"},
}


def test_seed_keeps_quiet_instances_and_gatus_timers() -> None:
    seed = seed_from_jinja(JINJA_ATTRS)
    s = Settings(gatus_ui="http://status.example.test")
    st, _ = build_state(
        {
            "vmalert": Reply(200, ruler_reply(rule("FsLow", split=True))),
            "vmalert_logs": Reply(200, ruler_reply()),
            "gatus": Reply(200, [endpoint("apps_web", success=False)]),
        },
        None,
        seed,
        NOW,
        s,
    )
    assert "fs_low_host_a_var" in alert_index(st)["daily"]
    assert off_notifier(st, "fs_low_host_a_var") == "[]"
    assert "gatus_apps_web" in st["firing"]  # no second 110 s wait, so no repeat notification
    assert st["firing"]["gatus_apps_web"]["host"] == "host-a"


def test_seed_ignores_missing_or_odd_attributes() -> None:
    assert seed_from_jinja(None) == {}
    assert seed_from_jinja({"rules": "nope"}) == {}
