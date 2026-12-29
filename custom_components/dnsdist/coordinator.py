"""Coordinator for dnsdist."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DnsdistApiAuthError, DnsdistApiClient, DnsdistApiError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, MIN_SCAN_INTERVAL

type DnsdistConfigEntry = ConfigEntry[DnsdistDataUpdateCoordinator]

_LOGGER = logging.getLogger(__name__)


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
            return await self.client.async_get_status()
        except DnsdistApiAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except DnsdistApiError as err:
            raise UpdateFailed(str(err)) from err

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
    def server_names(self) -> set[str]:
        """Return current backend names."""
        return set(self.servers)

    def get_server(self, name: str) -> dict[str, Any] | None:
        """Return backend data by name."""
        return self.servers.get(name)
