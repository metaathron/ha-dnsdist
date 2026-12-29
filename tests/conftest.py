"""Shared fixtures for the dnsdist tests."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import patch

from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.dnsdist.const import (
    CONF_API_KEY,
    CONF_ENDPOINT,
    CONF_VERIFY_SSL,
    DOMAIN,
)

ENDPOINT = "http://dnsdist.local:8083/api/v1/servers/localhost"
ENTRY_DATA = {
    CONF_ENDPOINT: ENDPOINT,
    CONF_API_KEY: "secret",
    CONF_VERIFY_SSL: True,
}


def backend(name: str, **values: Any) -> dict[str, Any]:
    """Return one upstream server as dnsdist reports it."""
    return {
        "id": 0,
        "name": name,
        "address": "192.0.2.1:53",
        "protocol": "Do53",
        "state": "up",
        "queries": 100,
        "responses": 90,
        "latency": 12.5,
        "dropRate": 0.0,
        "outstanding": 3,
        "qps": 4.5,
        "healthCheckFailures": 6,
        **values,
    }


def status(*backends: dict[str, Any]) -> dict[str, Any]:
    """Return a status response with the given backends."""
    return {
        "version": "2.0.1",
        "statistics": {
            "uptime": 3600,
            "fd-usage": 42,
            "real-memory-usage": 104857600,
            "queries": 1000,
            "responses": 950,
            "self-answered": 10,
            "cache-hits": 600,
            "cache-misses": 400,
            "downstream-send-errors": 7,
            "downstream-timeouts": 8,
            "security-status": 1,
            "latency-avg1000": 12500.0,
            "acl-drops": 1,
            "dyn-blocked": 2,
            "no-policy": 3,
            "noncompliant-queries": 4,
            "rule-drop": 5,
        },
        "servers": list(backends),
    }


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Add the entry to Home Assistant and set it up."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
def entry() -> MockConfigEntry:
    """A configured entry (not yet added to hass)."""
    return MockConfigEntry(domain=DOMAIN, title="dnsdist.local", data=ENTRY_DATA)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow Home Assistant to load custom_components in every test."""


@pytest.fixture(autouse=True)
def no_dynamic_blocks() -> Generator[None]:
    """Answer the second request of every update."""
    with patch(
        "custom_components.dnsdist.api.DnsdistApiClient.async_get_dynamic_blocks",
        create=True,
        return_value={},
    ):
        yield
