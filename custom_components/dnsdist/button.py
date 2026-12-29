"""Button platform for dnsdist."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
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
    added = False

    @callback
    def _async_add_button() -> None:
        """Add the button once there is a cache to clear."""
        nonlocal added
        if (
            not added
            and coordinator.client.root is not None
            and coordinator.cached_pools
        ):
            added = True
            async_add_entities([DnsdistClearCacheButton(coordinator)])

    _async_add_button()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_button))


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
        pools = self.coordinator.cached_pools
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
