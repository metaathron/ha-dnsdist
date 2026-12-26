"""Tests of the diagnostics."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.dnsdist.diagnostics import async_get_config_entry_diagnostics

from .conftest import ENDPOINT, backend, setup_entry, status

PRIVATE = ("secret", "dnsdist.local", "192.0.2.1", "home-dns")


async def test_diagnostics(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Diagnostics are attached to public issues, so nothing private may leak."""
    aioclient_mock.get(ENDPOINT, json=status(backend("home-dns")))
    await setup_entry(hass, entry)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(diagnostics)
    for private in PRIVATE:
        assert private not in text
    assert diagnostics["version"] == "2.0.1"
    assert diagnostics["statistics"]["queries"] == 1000
    assert diagnostics["servers"][0]["state"] == "up"
