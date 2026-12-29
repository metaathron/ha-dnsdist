"""The dnsdist integration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DnsdistApiClient
from .const import CONF_API_KEY, CONF_ENDPOINT, CONF_VERIFY_SSL, DOMAIN, PLATFORMS
from .coordinator import DnsdistConfigEntry, DnsdistDataUpdateCoordinator
from .entity import main_device_fields


async def async_setup_entry(hass: HomeAssistant, entry: DnsdistConfigEntry) -> bool:
    """Set up dnsdist from a config entry."""
    client = DnsdistApiClient(
        async_get_clientsession(hass),
        entry.data[CONF_ENDPOINT],
        entry.data[CONF_API_KEY],
        entry.data.get(CONF_VERIFY_SSL, True),
    )
    coordinator = DnsdistDataUpdateCoordinator(hass, client, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator

    # Registered up front, so that the backend devices can be linked to it.
    coordinator.main_device_id = (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id,
            **main_device_fields(entry.entry_id, coordinator.data),
        )
        .id
    )

    @callback
    def _remove_missing_servers() -> None:
        """Remove the devices, and so the entities, of backends that are gone."""
        prefix = f"{entry.entry_id}_server_"
        current = {f"{prefix}{name}" for name in coordinator.server_names}
        device_registry = dr.async_get(hass)
        for device in list(
            dr.async_entries_for_config_entry(device_registry, entry.entry_id)
        ):
            if any(
                domain == DOMAIN
                and identifier.startswith(prefix)
                and identifier not in current
                for domain, identifier in device.identifiers
            ):
                device_registry.async_remove_device(device.id)

    # Right away too, for those that went while Home Assistant was off.
    _remove_missing_servers()
    entry.async_on_unload(coordinator.async_add_listener(_remove_missing_servers))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DnsdistConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_reload_entry(hass: HomeAssistant, entry: DnsdistConfigEntry) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)
