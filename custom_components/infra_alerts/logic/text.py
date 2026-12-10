"""Keys, titles and summaries, ported from infra_alerts.jinja and alert_logic.jinja.

Keys become Alert2 entity ids (alert2.infra_<key>), so these derivations are a contract.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import quote

from slugify import slugify as _unicode_slugify

_ACRONYM_RUN = re.compile(r"([A-Z]+)([A-Z][a-z])")
_CASE_CHANGE = re.compile(r"([a-z0-9])([A-Z])")

# a2_rule_label() fix-ups for words the rules spell in mixed case.
_TITLE_FIXES = {"zfs": "ZFS", "mqtt": "MQTT", "kuma": "Kuma", "vmalert": "vmalert"}

SUMMARY_MAX = 1000
INSTANCE_SUMMARY_MAX = 300


def slugify(text: str | None) -> str:
    """Same result as Home Assistant's slugify filter (homeassistant.util.slugify)."""
    if text == "" or text is None:
        return ""
    slug = _unicode_slugify(text, separator="_")
    return "unknown" if slug == "" else slug


def rule_key(name: str) -> str:
    """'PbsVerifyFailed' -> 'pbs_verify_failed'; the two regexes run in this order."""
    return slugify(_CASE_CHANGE.sub(r"\1_\2", _ACRONYM_RUN.sub(r"\1_\2", name)))


def split_key(key: str, host: str, item: str) -> str:
    return slugify(f"{key} {host} {item}")


def gatus_key(endpoint_key: str) -> str:
    return "gatus_" + slugify(endpoint_key)


def rule_title(name: str) -> str:
    """a2_rule_label(): 'HANotWriting' -> 'HA not writing'. The regexes run in the other order."""
    spaced = _ACRONYM_RUN.sub(r"\1 \2", _CASE_CHANGE.sub(r"\1 \2", name))
    words = []
    for i, word in enumerate(spaced.split(" ")):
        fixed = _TITLE_FIXES.get(word.lower())
        if fixed:
            words.append(fixed)
        elif (word.upper() == word and len(word) > 1) or i == 0:
            words.append(word)
        else:
            words.append(word.lower())
    return " ".join(words)


def split_title(title: str, host: str, item: str) -> str:
    return f"{title} · {f'{item} ({host})' if item else host}"


def unique(values: Iterable[str]) -> list[str]:
    """Jinja's unique filter: first occurrence wins, order kept."""
    return list(dict.fromkeys(values))


def join_summaries(values: Iterable[str]) -> str:
    return "; ".join(unique(values))[:SUMMARY_MAX]


def url_path_quote(value: str) -> str:
    """Jinja's urlencode filter on a string."""
    return quote(value, safe="/")
