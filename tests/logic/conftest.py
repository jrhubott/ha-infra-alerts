from __future__ import annotations

import pytest

from custom_components.infra_alerts.logic.settings import Settings
from tests.factories import LINK_BASE


@pytest.fixture
def settings() -> Settings:
    return Settings(
        link_base=LINK_BASE,
        ui_urls={
            "vmalert": "http://rules.example.test:8428/vmalert/",
            "vmalert_logs": "http://logs.example.test:8881/",
            "gatus": "http://status.example.test:8080/",
        },
        gatus_ui="http://status.example.test:8080",
        gatus_skip=("apps_ha-lan",),
    )
