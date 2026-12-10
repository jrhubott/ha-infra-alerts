from datetime import timedelta

from custom_components.infra_alerts.logic.health import source_health
from custom_components.infra_alerts.logic.settings import Settings
from tests.factories import NOW

S = Settings()
STARTED = NOW - timedelta(hours=1)


def test_healthy_recent_good_reply() -> None:
    src = {"ok": True, "problem": "", "last_ok": (NOW - timedelta(seconds=60)).isoformat()}
    assert source_health("vmalert", src, STARTED, NOW, S) == (False, "")


def test_failing_source_alerts_after_five_minutes_with_its_error() -> None:
    last = NOW - timedelta(seconds=200)
    src = {
        "ok": False,
        "problem": "Home Assistant can't read vmalert (timeout).",
        "last_ok": last.isoformat(),
    }
    assert source_health("vmalert", src, STARTED, NOW, S) == (False, "")
    later = NOW + timedelta(seconds=120)
    assert source_health("vmalert", src, STARTED, later, S) == (True, src["problem"])


def test_frozen_poll_is_unhealthy_even_if_last_reply_was_good() -> None:
    src = {"ok": True, "problem": "", "last_ok": (NOW - timedelta(minutes=10)).isoformat()}
    unhealthy, problem = source_health("gatus", src, STARTED, NOW, S)
    assert unhealthy
    assert "No good reply from Gatus since" in problem
    assert "may be stuck" in problem


def test_never_polled_counts_from_start() -> None:
    assert source_health("vmalert", None, NOW - timedelta(seconds=30), NOW, S) == (False, "")
    unhealthy, problem = source_health("vmalert", None, NOW - timedelta(minutes=6), NOW, S)
    assert unhealthy
    assert "since never" in problem


def test_restart_after_long_downtime_waits_for_a_poll() -> None:
    src = {"ok": True, "problem": "", "last_ok": (NOW - timedelta(hours=3)).isoformat()}
    assert source_health("vmalert", src, NOW - timedelta(seconds=10), NOW, S) == (False, "")


def test_gatus_answering_but_stale_is_unhealthy_at_once() -> None:
    src = {
        "ok": True,
        "problem": "Gatus answers but hasn't checked anything since 3:00 AM.",
        "last_ok": NOW.isoformat(),
    }
    assert source_health("gatus", src, STARTED, NOW, S) == (True, src["problem"])
