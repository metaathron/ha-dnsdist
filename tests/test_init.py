"""Tests for setting up an entry and for its entities."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from .conftest import ENDPOINT, backend, setup_entry, status


async def _refresh(
    hass: HomeAssistant, entry: MockConfigEntry, mock: AiohttpClientMocker, **response
) -> None:
    """Poll dnsdist again with a new response."""
    mock.clear_requests()
    mock.get(ENDPOINT, **response)
    await hass.data["dnsdist"][entry.entry_id].async_refresh()
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """An entry can be set up and unloaded."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    await setup_entry(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert "dnsdist" not in hass.data


@pytest.mark.parametrize("code", [401, 500])
async def test_unreachable_at_startup_retries_setup(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    code: int,
) -> None:
    """Setup is retried when dnsdist does not answer properly."""
    aioclient_mock.get(ENDPOINT, status=code)
    await setup_entry(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_entities(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Statistics and backends are exposed as entities."""
    aioclient_mock.get(
        ENDPOINT, json=status(backend("quad9"), backend("google", state="down"))
    )
    await setup_entry(hass, entry)

    expected = {
        "sensor.dnsdist_server_uptime": "3600",
        "sensor.dnsdist_server_fd_usage": "42",
        "sensor.dnsdist_server_memory_usage": "100.0",
        "sensor.dnsdist_server_queries": "1000",
        "sensor.dnsdist_server_responses": "950",
        "sensor.dnsdist_server_self_answered": "10",
        "sensor.dnsdist_server_cache_hits": "600",
        "sensor.dnsdist_server_cache_misses": "400",
        "sensor.dnsdist_quad9_queries": "100",
        "sensor.dnsdist_quad9_responses": "90",
        "sensor.dnsdist_quad9_latency": "12.5",
        "sensor.dnsdist_quad9_drop_rate": "0.0",
        "binary_sensor.dnsdist_quad9_state": STATE_ON,
        "binary_sensor.dnsdist_google_state": STATE_OFF,
    }
    assert {key: hass.states.get(key).state for key in expected} == expected


@pytest.mark.parametrize(
    ("language", "name"),
    [("en", "DNSdist quad9 Queries"), ("cs", "DNSdist quad9 Dotazy")],
)
async def test_names_are_translated_but_ids_are_not(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    language: str,
    name: str,
) -> None:
    """Names follow the language, entity IDs are the same everywhere."""
    hass.config.language = language
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    await setup_entry(hass, entry)
    assert hass.states.get("sensor.dnsdist_quad9_queries").name == name


async def test_backends_are_added_and_removed(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Devices follow the backends configured in dnsdist."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    await setup_entry(hass, entry)

    await _refresh(hass, entry, aioclient_mock, json=status(backend("google")))

    assert hass.states.get("binary_sensor.dnsdist_google_state").state == STATE_ON
    assert hass.states.get("binary_sensor.dnsdist_quad9_state") is None
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert not [entity for entity in entities if "quad9" in entity.unique_id]
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    by_name = {device.name: device for device in devices}
    assert by_name.keys() == {"DNSdist Server", "DNSdist google"}
    assert by_name["DNSdist google"].via_device_id == by_name["DNSdist Server"].id


async def test_outage_makes_entities_unavailable(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Entities do not keep old values while dnsdist is down."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    await setup_entry(hass, entry)

    await _refresh(hass, entry, aioclient_mock, status=500)
    entity_id = "sensor.dnsdist_server_uptime"
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    await _refresh(hass, entry, aioclient_mock, json=status(backend("quad9")))
    assert hass.states.get(entity_id).state == "3600"
