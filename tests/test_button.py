"""Tests of the button that clears the cache."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.dnsdist.const import CONF_ENDPOINT, DOMAIN

from .conftest import ENDPOINT, ENTRY_DATA, setup_entry, status

BUTTON = "button.dnsdist_server_clear_cache"
CACHE = "http://dnsdist.local:8083/api/v1/cache"
POOLS = [
    {"name": "", "cacheSize": 10000},
    {"name": "without cache", "cacheSize": 0},
    {"name": "kids & guests", "cacheSize": 500},
]


async def _press(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": BUTTON}, blocking=True
    )


async def test_clears_every_cache(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Every pool has a cache of its own, or none."""
    aioclient_mock.get(ENDPOINT, json={**status(), "pools": POOLS})
    await setup_entry(hass, entry)
    aioclient_mock.clear_requests()
    aioclient_mock.delete(CACHE, json={"status": "purged", "count": "5"})
    await _press(hass)

    calls = aioclient_mock.mock_calls
    assert [(call[0], dict(call[1].query)) for call in calls] == [
        ("DELETE", {"pool": "", "name": ".", "suffix": ""}),
        ("DELETE", {"pool": "kids & guests", "name": ".", "suffix": ""}),
    ]
    assert "+" not in calls[1][1].raw_query_string
    assert all(call[3] == {"X-API-Key": "secret"} for call in calls)


async def test_errors_are_shown(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The user learns that nothing was cleared."""
    aioclient_mock.get(ENDPOINT, json={**status(), "pools": POOLS})
    await setup_entry(hass, entry)
    aioclient_mock.delete(CACHE, status=404)
    with pytest.raises(HomeAssistantError) as err:
        await _press(hass)
    assert err.value.translation_key == "clear_cache_failed"
    assert "404" in err.value.translation_placeholders["error"]

    entry.runtime_data.async_set_updated_data(status())
    with pytest.raises(HomeAssistantError) as err:
        await _press(hass)
    assert err.value.translation_key == "no_cache"


async def test_no_button_without_a_cache(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """It appears once dnsdist has something to clear."""
    aioclient_mock.get(ENDPOINT, json={**status(), "pools": POOLS[1:2]})
    await setup_entry(hass, entry)
    assert hass.states.get(BUTTON) is None

    entry.runtime_data.async_set_updated_data({**status(), "pools": POOLS})
    await hass.async_block_till_done()
    assert hass.states.get(BUTTON)


async def test_no_button_without_the_address(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Behind some proxies there is no telling where the cache is managed."""
    endpoint = "http://proxy.local/dnsdist-status"
    aioclient_mock.get(endpoint, json={**status(), "pools": POOLS})
    entry = MockConfigEntry(domain=DOMAIN, data={**ENTRY_DATA, CONF_ENDPOINT: endpoint})
    await setup_entry(hass, entry)
    assert hass.states.get("sensor.dnsdist_server_uptime")
    assert hass.states.get(BUTTON) is None
