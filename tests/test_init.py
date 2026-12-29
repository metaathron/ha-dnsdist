"""Tests for setting up an entry and for its entities."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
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
    await entry.runtime_data.async_refresh()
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


async def test_unreachable_at_startup_retries_setup(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Setup is retried when dnsdist does not answer properly."""
    aioclient_mock.get(ENDPOINT, status=500)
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
        "sensor.dnsdist_server_uptime": "1.0",
        "sensor.dnsdist_server_fd_usage": "42",
        "sensor.dnsdist_server_memory_usage": "100.0",
        "sensor.dnsdist_server_queries": "1000",
        "sensor.dnsdist_server_responses": "950",
        "sensor.dnsdist_server_self_answered": "10",
        "sensor.dnsdist_server_cache_hits": "600",
        "sensor.dnsdist_server_cache_misses": "400",
        "sensor.dnsdist_server_cache_hit_rate": "60.0",
        "sensor.dnsdist_server_dropped": "15",
        "sensor.dnsdist_server_latency": "12.5",
        "sensor.dnsdist_server_security_status": "ok",
        "sensor.dnsdist_server_send_errors": "7",
        "sensor.dnsdist_server_timeouts": "8",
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
    assert hass.states.get(entity_id).state == "1.0"


def _devices(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    """Return the names of all devices."""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return {device.name for device in devices}


async def test_backend_without_a_name(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """newServer("192.0.2.1") is identified by its address."""
    aioclient_mock.get(ENDPOINT, json=status(backend("")))
    await setup_entry(hass, entry)
    assert _devices(hass, entry) == {"DNSdist Server", "DNSdist 192.0.2.1:53"}
    assert hass.states.get("sensor.dnsdist_192_0_2_1_53_queries").state == "100"


async def test_backends_with_the_same_name(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """A backend that is down does not hide behind another one."""
    aioclient_mock.get(
        ENDPOINT,
        json=status(
            backend("dns"),
            backend("dns", id=1, address="192.0.2.2:53", state="down"),
            backend("dns", id=2, address="192.0.2.2:53"),
        ),
    )
    await setup_entry(hass, entry)
    assert _devices(hass, entry) == {
        "DNSdist Server",
        "DNSdist dns",
        "DNSdist dns (192.0.2.2:53)",
        "DNSdist dns (192.0.2.2:53) #2",
    }
    assert hass.states.get("binary_sensor.dnsdist_dns_state").state == STATE_ON
    entity_id = "binary_sensor.dnsdist_dns_192_0_2_2_53_state"
    assert hass.states.get(entity_id).state == STATE_OFF


async def test_removed_backend_with_a_similar_name(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Removing dns does not touch dns_2."""
    aioclient_mock.get(ENDPOINT, json=status(backend("dns"), backend("dns_2")))
    await setup_entry(hass, entry)
    await _refresh(hass, entry, aioclient_mock, json=status(backend("dns_2")))
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    backends = [entity for entity in entities if "_server_" in entity.unique_id]
    assert len(backends) == 8
    assert all("_server_dns_2_" in entity.unique_id for entity in backends)


async def test_backend_that_returns(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """A backend can be taken out of dnsdist and put back."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    await setup_entry(hass, entry)
    await _refresh(hass, entry, aioclient_mock, json=status())
    assert _devices(hass, entry) == {"DNSdist Server"}
    await _refresh(hass, entry, aioclient_mock, json=status(backend("quad9")))
    assert hass.states.get("binary_sensor.dnsdist_quad9_state").state == STATE_ON
    assert hass.states.get("sensor.dnsdist_quad9_queries").state == "100"


async def test_backend_removed_while_home_assistant_was_off(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Its device does not stay forever."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9"), backend("google")))
    await setup_entry(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)

    aioclient_mock.clear_requests()
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _devices(hass, entry) == {"DNSdist Server", "DNSdist quad9"}


async def test_cpu_usage(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The usage is worked out from two polls and survives a restart of dnsdist."""
    entity_id = "sensor.dnsdist_server_cpu_usage"

    def cpu(user: int, system: int) -> dict:
        data = status()
        data["statistics"] |= {"cpu-user-msec": user, "cpu-sys-msec": system}
        return data

    with patch("custom_components.dnsdist.coordinator.monotonic") as clock:
        clock.return_value = 100
        aioclient_mock.get(ENDPOINT, json=cpu(5000, 1000))
        await setup_entry(hass, entry)
        assert hass.states.get(entity_id).state == STATE_UNKNOWN

        for seconds, response, expected in (
            (110, cpu(9000, 2000), 50),
            (120, cpu(27000, 4000), 200),
            (130, cpu(10, 10), None),
            (140, cpu(510, 510), 10),
        ):
            clock.return_value = seconds
            await _refresh(hass, entry, aioclient_mock, json=response)
            state = hass.states.get(entity_id).state
            assert (
                state == STATE_UNKNOWN if expected is None else float(state) == expected
            )


async def test_cache_hit_rate_without_a_cache(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """There is no sensor until the cache is used."""
    data = status()
    data["statistics"] |= {"cache-hits": 0, "cache-misses": 0}
    aioclient_mock.get(ENDPOINT, json=data)
    await setup_entry(hass, entry)
    entity_id = "sensor.dnsdist_server_cache_hit_rate"
    assert hass.states.get(entity_id) is None

    await _refresh(hass, entry, aioclient_mock, json=status())
    assert hass.states.get(entity_id).state == "60.0"


@pytest.mark.parametrize(
    ("number", "expected"),
    [(0, None), (2, "upgrade_recommended"), (3, "upgrade_required")],
)
async def test_security_status(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    number: int,
    expected: str | None,
) -> None:
    """The numbers of dnsdist are shown as words."""
    data = status()
    data["statistics"]["security-status"] = number
    aioclient_mock.get(ENDPOINT, json=data)
    await setup_entry(hass, entry)
    state = hass.states.get("sensor.dnsdist_server_security_status")
    assert (state.state if state else None) == expected


async def test_optional_sensors_of_a_backend(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """They exist, but the user has to enable them."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9")))
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default", True
    ):
        await setup_entry(hass, entry)
    expected = {"outstanding": "3", "qps": "4.5", "health_check_failures": "6"}
    for key, value in expected.items():
        assert hass.states.get(f"sensor.dnsdist_quad9_{key}").state == value


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({"latency": 20.5, "tcpLatency": 93.5}, "20.5"),
        ({"latency": 0, "tcpLatency": 24.5}, "24.5"),
        ({"latency": 0}, "0"),
        ({"latency": None, "tcpLatency": None}, STATE_UNKNOWN),
    ],
)
async def test_latency_of_a_backend(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    values: dict,
    expected: str,
) -> None:
    """dnsdist measures UDP and the rest apart."""
    aioclient_mock.get(ENDPOINT, json=status(backend("quad9", **values)))
    await setup_entry(hass, entry)
    assert hass.states.get("sensor.dnsdist_quad9_latency").state == expected


async def test_drop_reasons(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The attributes tell what the total is made of."""
    aioclient_mock.get(ENDPOINT, json=status())
    await setup_entry(hass, entry)
    state = hass.states.get("sensor.dnsdist_server_dropped")
    reasons = {
        "acl": 1,
        "rules": 5,
        "dynamic_blocks": 2,
        "invalid": 4,
        "no_backend": 3,
    }
    assert {key: state.attributes.get(key) for key in reasons} == reasons
    assert int(state.state) == sum(reasons.values())
