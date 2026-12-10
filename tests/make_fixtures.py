"""Writes tests/fixtures/*.json from tests/factories.py (run: uv run python -m tests.make_fixtures).

All synthetic: example hostnames, made-up rule names and text."""

from __future__ import annotations

import json

from tests.factories import FIXTURES, alert, endpoint, labels_reply, rule, ruler_reply


def vmalert_good() -> dict:
    return ruler_reply(
        rule(
            "DiskFillingUp",
            alerts=[
                alert(
                    "host-a", summary="Disk on host-a is 91% full", link="/d/disk?var-node=host-a"
                )
            ],
        ),
        rule(
            "ServiceDown",
            severity="critical",
            host="host-b",
            alerts=[alert("host-b", summary="svc down")],
        ),
        rule(
            "NoisyPort",
            severity="info",
            host="switch-1",
            alerts=[alert("switch-1", item="port 3", summary="flapping")],
        ),
        rule(
            "FsLow",
            split=True,
            alerts=[
                alert("host-a", item="/var", summary="/var 95%", alert_id="11", link="/d/fs?m=var"),
                alert(
                    "host-b", item="/data", summary="/data 97%", alert_id="12", link="/d/fs?m=data"
                ),
            ],
        ),
        rule("HostDown", split=True, severity="critical"),
        rule("BackupStale", split=True),
        rule("QuietRule"),
        rule("SharedName"),
        rule("PendingRule", alerts=[alert("host-a", state="pending")]),
        groups=3,
    )


def vmalert_logs_good() -> dict:
    return ruler_reply(
        rule(
            "ErrorBurst",
            severity="info",
            host="{{ $labels.hostname }}",
            alerts=[alert("host-c", item="app", summary="300 errors")],
        ),
        rule("SharedName", alerts=[alert("host-c", summary="from logs")]),
        rule("KernelWarning"),
    )


def gatus_good() -> list:
    return [
        endpoint("apps_web-ui", name="Web UI", group="Apps"),
        endpoint("apps_api", name="API", group="Apps", errors=["connection refused"]),
        endpoint(
            "apps_heater-(patio)",
            name="Heater (patio)",
            group="Home",
            failed_conditions=["[STATUS] (503) == 200", "[BODY].ok (false) == true"],
        ),
        endpoint("jobs_nightly", name="Nightly job", group="Jobs", errors=["job failed"]),
        endpoint("apps_ha-lan", name="HA (LAN)", group="Home", errors=["down"]),
    ]


FILES = {
    "vmalert_good.json": vmalert_good(),
    "vmalert_logs_good.json": vmalert_logs_good(),
    "vmalert_empty.json": ruler_reply(),
    "vmalert_partial.json": ruler_reply(rule("DiskFillingUp")),
    "gatus_good.json": gatus_good(),
    "gatus_labels.json": labels_reply(
        **{"apps_web-ui": "host-a", "apps_api": "host-b", "jobs_nightly": "host-c"}
    ),
}


def main() -> None:
    FIXTURES.mkdir(exist_ok=True)
    for name, content in FILES.items():
        (FIXTURES / name).write_text(json.dumps(content, indent=1) + "\n")
    (FIXTURES / "malformed.json").write_text('{"status": "success", "data": {"groups": [\n')


if __name__ == "__main__":
    main()
