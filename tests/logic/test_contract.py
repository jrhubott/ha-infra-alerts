from custom_components.infra_alerts.logic.contract import check_gatus, check_ruler
from tests.factories import alert, endpoint, rule, ruler_reply

CANON = ("host-a", "host-b")


def kinds(found):
    return sorted((v["kind"], v["rule"], v["detail"]) for v in found)


def test_missing_labels() -> None:
    r = rule("NoLabels", severity="", host="", link="")
    assert kinds(check_ruler("vmalert", ruler_reply(r), CANON)) == [
        ("missing_label", "NoLabels", "severity, link, a2_host")
    ]


def test_unknown_hosts_literal_and_rendered() -> None:
    literal = rule("Literal", host="mystery")
    templated = rule(
        "Templated",
        host="{{ $labels.instance }}",
        alerts=[alert("host-a"), alert("ghost", state="pending")],
    )
    assert kinds(check_ruler("vmalert", ruler_reply(literal, templated), CANON)) == [
        ("unknown_host", "Literal", "mystery"),
        ("unknown_host", "Templated", "ghost"),
    ]


def test_no_canonical_list_skips_host_check() -> None:
    assert check_ruler("vmalert", ruler_reply(rule("Literal", host="mystery")), ()) == []


def test_split_pairs_must_be_unique() -> None:
    r = rule(
        "Split",
        split=True,
        alerts=[alert("host-a", item="x"), alert("host-a", item="x"), alert("host-a", item="y")],
    )
    assert kinds(check_ruler("vmalert", ruler_reply(r), CANON)) == [
        ("split_not_unique", "Split", "2 alerts share a2_host='host-a' a2_item='x'")
    ]
    plain = rule("Plain", alerts=[alert("host-a", item="x"), alert("host-a", item="x")])
    assert check_ruler("vmalert", ruler_reply(plain), CANON) == []


def test_heartbeat_rule_exempt() -> None:
    assert (
        check_ruler("vmalert", ruler_reply(rule("Watchdog", severity="", host="", link="")), CANON)
        == []
    )


def test_gatus_unmapped_and_unknown() -> None:
    eps = [endpoint("apps_a"), endpoint("apps_b"), endpoint("apps_c"), endpoint("apps_skip")]
    labels = {"apps_a": {"a2_host": "host-a"}, "apps_b": {"a2_host": "nowhere"}}
    assert kinds(check_gatus(eps, labels, ("apps_skip",), CANON)) == [
        ("unknown_host", "apps_b", "nowhere"),
        ("unmapped_endpoint", "apps_c", "no a2_host label"),
    ]
