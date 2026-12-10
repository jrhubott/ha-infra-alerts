import pytest

from custom_components.infra_alerts.logic import policy


@pytest.mark.parametrize(
    ("severity", "label", "cadence"),
    [
        ("critical", "", "4h"),
        ("warning", "", "daily"),
        ("info", "", "never"),
        ("bogus", "", "daily"),
        ("info", "4h", "4h"),
        ("critical", "weekly", "4h"),  # no generator for weekly: severity default
    ],
)
def test_remind(severity: str, label: str, cadence: str) -> None:
    assert policy.remind(severity, label) == cadence


def test_derived_values_match_alert_policy() -> None:
    assert [policy.priority(s) for s in ("critical", "warning", "info", "")] == [
        "high",
        "medium",
        "low",
        "medium",
    ]
    assert [policy.push_level(s) for s in ("critical", "warning", "info")] == [
        "critical-first",
        "",
        "passive",
    ]
    assert policy.notifier("jason") == "sensor.notify_group_jason"
    assert policy.notifier("parents") == "sensor.notify_group_parents"
    assert policy.notifier("someone") == "sensor.notify_group_infra"
    assert policy.notifier("") == "sensor.notify_group_infra"
