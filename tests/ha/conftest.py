from __future__ import annotations

import pytest

from custom_components.infra_alerts.const import (
    CONF_GATUS_URL,
    CONF_HEARTBEAT_TOKEN,
    CONF_HEARTBEAT_URL,
    CONF_LINK_BASE,
    CONF_VM_QUERY_URL,
    CONF_VMALERT_LOGS_URL,
    CONF_VMALERT_URL,
)
from tests.factories import LINK_BASE

VM = "http://rules.example.test:8428/vmalert/api/v1/rules"
VML = "http://logs.example.test:8881/api/v1/rules"
GATUS = "http://status.example.test:8080/api/v1/endpoints/statuses?page=1&pageSize=1"
QUERY = "http://rules.example.test:8428/api/v1/query"
HEARTBEAT = "http://status.example.test:8080/api/v1/endpoints/ha_infra-alerts/external"

DATA = {
    CONF_VMALERT_URL: VM,
    CONF_VMALERT_LOGS_URL: VML,
    CONF_GATUS_URL: GATUS,
    CONF_VM_QUERY_URL: QUERY,
    CONF_LINK_BASE: LINK_BASE,
    CONF_HEARTBEAT_URL: "",
    CONF_HEARTBEAT_TOKEN: "",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    return
