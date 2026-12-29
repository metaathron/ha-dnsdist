"""Tests of the sensor of dynamic blocks."""

from __future__ import annotations

from typing import Any

from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.dnsdist.const import CONF_ENDPOINT, DOMAIN

from .conftest import ENDPOINT, ENTRY_DATA, setup_entry, status

SENSOR = "sensor.dnsdist_server_dynamic_blocks"
BLOCKS = "http://dnsdist.local:8083/jsonstat?command=dynblocklist"


def _block(queries: int, **values: Any) -> dict[str, Any]:
    return {
        "reason": "Exceeded query rate",
        "seconds": 55,
        "blocks": queries,
        "action": "Drop",
        "warning": False,
        "ebpf": False,
        **values,
    }


@pytest.fixture(autouse=True)
def no_dynamic_blocks() -> None:
    """Undo the shared fixture; here the requests are the point."""


async def test_blocks_are_counted_and_listed(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """A warning does not block anything; domains do not report one."""
    domain = _block(9)
    del domain["warning"]
    aioclient_mock.get(ENDPOINT, json=status())
    aioclient_mock.get(
        BLOCKS,
        json={
            "192.0.2.7/32": _block(3),
            "192.0.2.8/32": _block(0, warning=True),
            "bad.example.": domain,
        },
    )
    await setup_entry(hass, entry)
    state = hass.states.get(SENSOR)
    assert state.state == "2"
    common = {"reason": "Exceeded query rate", "action": "Drop", "seconds_left": 55}
    assert state.attributes["blocks"] == [
        {"target": "bad.example.", "queries": 9, **common},
        {"target": "192.0.2.7/32", "queries": 3, **common},
    ]


async def test_list_is_limited(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """An attack must not make the state enormous. The number is still right."""
    aioclient_mock.get(ENDPOINT, json=status())
    aioclient_mock.get(BLOCKS, json={f"192.0.2.{n}/32": _block(n) for n in range(200)})
    await setup_entry(hass, entry)
    state = hass.states.get(SENSOR)
    assert state.state == "200"
    assert len(state.attributes["blocks"]) == 50
    assert state.attributes["blocks"][0]["target"] == "192.0.2.199/32"


@pytest.mark.parametrize(
    "response",
    [{"status": 404}, {"status": 401}, {"exc": TimeoutError()}, {"json": ["x"]}],
)
async def test_unavailable_list_breaks_nothing(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    response: dict[str, Any],
) -> None:
    """The sensor waits for the first list and is unknown without the next ones."""
    aioclient_mock.get(ENDPOINT, json=status())
    aioclient_mock.get(BLOCKS, **response)
    await setup_entry(hass, entry)
    assert hass.states.get(SENSOR) is None
    assert hass.states.get("sensor.dnsdist_server_queries").state == "1000"
    assert not hass.config_entries.flow.async_progress()

    for answer, expected in (({"json": {}}, "0"), (response, STATE_UNKNOWN)):
        aioclient_mock.clear_requests()
        aioclient_mock.get(ENDPOINT, json=status())
        aioclient_mock.get(BLOCKS, **answer)
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(SENSOR).state == expected


async def test_no_sensor_without_the_address(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Behind some proxies there is no telling where the list is."""
    endpoint = "http://proxy.local/dnsdist-status"
    aioclient_mock.get(endpoint, json=status())
    entry = MockConfigEntry(domain=DOMAIN, data={**ENTRY_DATA, CONF_ENDPOINT: endpoint})
    await setup_entry(hass, entry)
    assert hass.states.get(SENSOR) is None
    assert aioclient_mock.call_count == 1
