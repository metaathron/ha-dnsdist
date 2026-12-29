"""Button platform for dnsdist."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import DnsdistApiError
from .const import DOMAIN
from .coordinator import DnsdistConfigEntry, DnsdistDataUpdateCoordinator
from .entity import DnsdistMainEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DnsdistConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the dnsdist button from a config entry."""
    coordinator = entry.runtime_data
    if coordinator.client.root is not None:
        async_add_entities([DnsdistClearCacheButton(coordinator)])


class DnsdistClearCacheButton(DnsdistMainEntity, ButtonEntity):
    """Clear the cache of every pool."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:database-remove-outline"
    _attr_translation_key = "clear_cache"

    def __init__(self, coordinator: DnsdistDataUpdateCoordinator) -> None:
        """Initialize button."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._entry_id}_main_clear_cache"

    async def async_press(self) -> None:
        """Clear the caches."""
        pools = [
            pool["name"]
            for pool in self.coordinator.data.get("pools", [])
            if pool.get("cacheSize")
        ]
        if not pools:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="no_cache"
            )
        try:
            for pool in pools:
                await self.coordinator.client.async_clear_cache(pool)
        except DnsdistApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="clear_cache_failed",
                translation_placeholders={"error": str(err)},
            ) from err
