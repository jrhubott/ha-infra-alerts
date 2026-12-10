"""Keys and titles. Expected values were rendered by HA's own Jinja (infra_alerts.jinja,
alert_logic.jinja) for the same names."""

import pytest

from custom_components.infra_alerts.logic.text import (
    gatus_key,
    join_summaries,
    rule_key,
    rule_title,
    slugify,
    split_key,
    split_title,
    url_path_quote,
)


@pytest.mark.parametrize(
    ("name", "key", "title"),
    [
        ("PbsVerifyFailed", "pbs_verify_failed", "Pbs verify failed"),
        ("HANotWriting", "ha_not_writing", "HA not writing"),
        ("LXCDiskLow", "lxc_disk_low", "LXC disk low"),
        ("VMDiskFillPredicted", "vm_disk_fill_predicted", "VM disk fill predicted"),
        ("ZfsPoolDegraded", "zfs_pool_degraded", "ZFS pool degraded"),
        ("MqttMetricsMissing", "mqtt_metrics_missing", "MQTT metrics missing"),
        ("VmalertLogsDown", "vmalert_logs_down", "vmalert logs down"),
        ("ReaRProblem", "rea_r_problem", "Rea r problem"),
        ("NFSErrorsOnPve01", "nfs_errors_on_pve01", "NFS errors on pve01"),
        ("HostOOMKill", "host_oom_kill", "Host OOM kill"),
        ("SwitchCoreBPDUGuard", "switch_core_bpdu_guard", "Switch core BPDU guard"),
        ("UnraidDiskIOErrors", "unraid_disk_io_errors", "Unraid disk IO errors"),
        ("SDRSamplesDropped", "sdr_samples_dropped", "SDR samples dropped"),
        ("HostSSHLogin", "host_ssh_login", "Host SSH login"),
    ],
)
def test_rule_key_and_title(name: str, key: str, title: str) -> None:
    assert rule_key(name) == key
    assert rule_title(name) == title


@pytest.mark.parametrize(
    ("endpoint", "key", "quoted"),
    [
        ("apps_web-ui", "gatus_apps_web_ui", "apps_web-ui"),
        ("edge---network_dns", "gatus_edge_network_dns", "edge---network_dns"),
        ("apps_heater-(patio)", "gatus_apps_heater_patio", "apps_heater-%28patio%29"),
    ],
)
def test_gatus_key(endpoint: str, key: str, quoted: str) -> None:
    assert gatus_key(endpoint) == key
    assert url_path_quote(endpoint) == quoted


def test_split_key_and_title() -> None:
    assert split_key("pbs_job_failed", "nas-1", "sync a/b (c)") == "pbs_job_failed_nas_1_sync_a_b_c"
    assert split_key("host_down", "host-a", "") == "host_down_host_a"
    assert split_title("Host down", "host-a", "") == "Host down · host-a"
    assert split_title("Disk low", "host-a", "/var") == "Disk low · /var (host-a)"


def test_slugify_matches_ha() -> None:
    assert slugify("") == ""
    assert slugify(None) == ""
    assert slugify("---") == "unknown"


def test_join_summaries_unique_and_capped() -> None:
    assert join_summaries(["a", "b", "a"]) == "a; b"
    assert len(join_summaries(["x" * 800, "y" * 800])) == 1000
