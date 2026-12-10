"""HTTP clients: one per source, plus the Gatus heartbeat. LAN only, no auth (but the heartbeat)."""

from __future__ import annotations

from typing import Any, ClassVar

import aiohttp

from .const import GATUS_LABELS_QUERY
from .logic.state import Reply


class JsonSource:
    """GET one JSON document; never raises, the failure is in the Reply."""

    params: ClassVar[dict[str, str] | None] = None

    def __init__(self, session: aiohttp.ClientSession, url: str, timeout: float) -> None:
        self._session = session
        self.url = url
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def fetch(self) -> Reply:
        try:
            async with self._session.get(
                self.url, params=self.params, timeout=self._timeout
            ) as resp:
                if resp.status != 200:
                    return Reply(resp.status)
                try:
                    content: Any = await resp.json(content_type=None)
                except ValueError:
                    return Reply(200, None, "invalid JSON")
                return Reply(200, content)
        except TimeoutError:
            return Reply(None, error="timeout")
        except aiohttp.ClientError as err:
            return Reply(None, error=str(err) or type(err).__name__)


class VmalertClient(JsonSource):
    """vmalert or vmalert-logs: /api/v1/rules."""


class GatusClient(JsonSource):
    """Gatus: /api/v1/endpoints/statuses (a top-level list)."""


class GatusLabelsClient(JsonSource):
    """VictoriaMetrics instant query for the a2_host labels of Gatus endpoints."""

    params: ClassVar[dict[str, str]] = {"query": GATUS_LABELS_QUERY}


class HeartbeatClient:
    """Push to a Gatus external endpoint, so Gatus alerts if this integration stops."""

    def __init__(
        self, session: aiohttp.ClientSession, url: str, token: str, timeout: float
    ) -> None:
        self._session = session
        self._url = url
        self._token = token
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def push(self, success: bool = True, error: str = "") -> str:
        """'' on success, else what went wrong (never the token)."""
        params = {"success": "true" if success else "false"}
        if error:
            params["error"] = error[:200]
        try:
            async with self._session.post(
                self._url,
                params=params,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=self._timeout,
            ) as resp:
                return "" if resp.status < 300 else f"HTTP {resp.status}"
        except TimeoutError:
            return "timeout"
        except aiohttp.ClientError as err:
            return str(err) or type(err).__name__
