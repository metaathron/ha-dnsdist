"""Coordinator for dnsdist."""

from __future__ import annotations

from datetime import timedelta
import logging
from time import monotonic
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DnsdistApiAuthError, DnsdistApiClient, DnsdistApiError
from .const import (
    CONF_RULE_SENSORS,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_RULE_NAME,
    MIN_SCAN_INTERVAL,
)

type DnsdistConfigEntry = ConfigEntry[DnsdistDataUpdateCoordinator]

_LOGGER = logging.getLogger(__name__)

# Added to the data that comes from dnsdist.
KEY_CPU_USAGE = "cpu_usage"
KEY_DYNAMIC_BLOCKS = "dynamic_blocks"


class DnsdistDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch dnsdist data periodically."""

    config_entry: DnsdistConfigEntry
    # Registry ID of the main device, which the backend devices are linked to.
    main_device_id: str

    def __init__(
        self,
        hass: HomeAssistant,
        client: DnsdistApiClient,
        config_entry: DnsdistConfigEntry,
    ) -> None:
        """Initialize coordinator."""
        self.client = client

        # Older versions accepted any number, even zero.
        scan_interval = max(
            MIN_SCAN_INTERVAL,
            config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )

        # Time and CPU milliseconds of the previous poll.
        self._last_cpu: tuple[float, float] | None = None

        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data from API."""
        try:
            data = await self.client.async_get_status()
        except DnsdistApiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except DnsdistApiError as err:
            raise UpdateFailed(str(err)) from err

        data[KEY_CPU_USAGE] = self._cpu_usage(data["statistics"])
        data[KEY_DYNAMIC_BLOCKS] = await self._async_get_dynamic_blocks()
        return data

    async def _async_get_dynamic_blocks(self) -> dict[str, dict[str, Any]] | None:
        """Return the dynamic blocks, or None if dnsdist does not tell."""
        if self.client.root is None:
            return None
        try:
            return await self.client.async_get_dynamic_blocks()
        except DnsdistApiError as err:
            # Can be left out of dnsdist or hidden by a proxy. The rest works.
            _LOGGER.debug("Dynamic blocks are not available: %s", err)
            return None

    def _cpu_usage(self, statistics: dict[str, Any]) -> float | None:
        """Work out the CPU usage since the previous poll in percent.

        Like in top, 100 % is one core, so several threads can take more.
        """
        try:
            used = statistics["cpu-user-msec"] + statistics["cpu-sys-msec"]
        except KeyError:
            return None
        now = monotonic()
        previous, self._last_cpu = self._last_cpu, (now, used)
        # The counters start from zero when dnsdist restarts.
        if previous is None or now <= previous[0] or used < previous[1]:
            return None
        return (used - previous[1]) / 10 / (now - previous[0])

    @property
    def servers(self) -> dict[str, dict[str, Any]]:
        """Return the backends by the name they are shown and identified by."""
        servers: dict[str, dict[str, Any]] = {}
        for server in (self.data or {}).get("servers", []):
            # The name is optional in dnsdist, the address is not.
            name = str(server.get("name") or "").strip() or server.get("address")
            if name in servers:
                # Names do not have to be unique either. The first backend keeps
                # the plain name, and with it the entities it always had.
                name = f"{name} ({server.get('address')})"
            if name in servers:
                name = f"{name} #{server.get('id')}"
            if name:
                servers[name] = server
        return servers

    @property
    def cached_pools(self) -> list[str]:
        """Return the names of pools that have a cache."""
        return [
            pool["name"]
            for pool in (self.data or {}).get("pools", [])
            if pool.get("cacheSize")
        ]

    @property
    def rules(self) -> dict[str, dict[str, Any]]:
        """Return the rules by the name they are shown and identified by.

        Empty, unless the user wants sensors of them. The ID that dnsdist gives
        them is no use, because it is new after every start.
        """
        rules: dict[str, dict[str, Any]] = {}
        if not self.config_entry.options.get(CONF_RULE_SENSORS):
            return rules
        for rule in (self.data or {}).get("rules", []):
            # The name is optional and dnsdist older than 1.9 does not report it.
            # What a rule matches can be a very long text.
            text = (rule.get("name") or rule.get("rule") or "")[:MAX_RULE_NAME]
            name, number = text, 1
            while name in rules:
                number += 1
                name = f"{text} ({number})"
            rules[name] = rule
        return rules

    @property
    def server_names(self) -> set[str]:
        """Return current backend names."""
        return set(self.servers)

    def get_server(self, name: str) -> dict[str, Any] | None:
        """Return backend data by name."""
        return self.servers.get(name)
