"""Tests for the config and options flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import ClientConnectorCertificateError
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.dnsdist.api import DnsdistApiAuthError, DnsdistApiError
from custom_components.dnsdist.const import (
    CONF_API_KEY,
    CONF_ENDPOINT,
    CONF_RULE_SENSORS,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)
from custom_components.dnsdist.coordinator import DnsdistDataUpdateCoordinator

from .conftest import ENDPOINT, ENTRY_DATA

VALIDATE = "custom_components.dnsdist.config_flow._validate_input"
SETUP = "custom_components.dnsdist.async_setup_entry"

# Values pasted from a terminal often come with stray whitespace.
USER_INPUT = {
    **ENTRY_DATA,
    CONF_ENDPOINT: f" {ENDPOINT}/ ",
    CONF_API_KEY: "secret\n",
}


async def _start_flow(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result["flow_id"]


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    """A reachable server creates an entry with a normalised endpoint."""
    flow_id = await _start_flow(hass)
    with patch(VALIDATE, new=AsyncMock()), patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "dnsdist.local"
    assert result["data"] == ENTRY_DATA


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (DnsdistApiAuthError("no"), "invalid_auth"),
        (DnsdistApiError("boom"), "cannot_connect"),
    ],
)
async def test_user_flow_errors_and_recovery(
    hass: HomeAssistant, error: Exception, expected: str
) -> None:
    """Problems are shown on the form and can be retried."""
    flow_id = await _start_flow(hass)
    with patch(VALIDATE, new=AsyncMock(side_effect=error)):
        result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    with patch(VALIDATE, new=AsyncMock()), patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_rejects_duplicate(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The same endpoint cannot be added twice."""
    entry.add_to_hass(hass)
    flow_id = await _start_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The connection can be changed without removing the entry."""
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"

    with patch(VALIDATE, new=AsyncMock()), patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**USER_INPUT, CONF_API_KEY: "new"}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {**ENTRY_DATA, CONF_API_KEY: "new"}


async def test_options_flow(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The options are stored and sensors of rules are off by default."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 60}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_SCAN_INTERVAL: 60, CONF_RULE_SENSORS: False}


@pytest.mark.parametrize("interval", [-10, 0, 1])
async def test_scan_interval_has_a_minimum(
    hass: HomeAssistant, entry: MockConfigEntry, interval: int
) -> None:
    """dnsdist must not be asked without a pause."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL: interval}
        )

    # Stored by an older version.
    hass.config_entries.async_update_entry(
        entry, options={CONF_SCAN_INTERVAL: interval}
    )
    coordinator = DnsdistDataUpdateCoordinator(hass, AsyncMock(), entry)
    assert coordinator.update_interval.total_seconds() == 5


async def test_reconfigure_keeps_the_input_after_an_error(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The user corrects the mistake instead of typing everything again."""
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    values = {
        **ENTRY_DATA,
        CONF_ENDPOINT: "http://new.local:8083/api",
        CONF_API_KEY: "x",
    }
    with patch(VALIDATE, new=AsyncMock(side_effect=DnsdistApiError("boom"))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], values
        )
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["data_schema"]({}) == values


def _certificate_error() -> DnsdistApiError:
    err = DnsdistApiError("boom")
    err.__cause__ = ClientConnectorCertificateError(MagicMock(), ValueError("expired"))
    return err


PATH = "/api/v1/servers/localhost"
HTTP = f"http://dns.local:8083{PATH}"
HTTPS = f"https://dns.local:8083{PATH}"


@pytest.mark.parametrize(
    ("address", "results", "tried", "stored"),
    [
        ("http://dns.local:8083", [None], [HTTP], HTTP),
        (" https://dns.local:8083/ ", [None], [HTTPS], HTTPS),
        (HTTP, [None], [HTTP], HTTP),
        ("http://proxy/dns", [None], ["http://proxy/dns"], "http://proxy/dns"),
        ("dns.local:8083", [None], [HTTPS], HTTPS),
        ("dns.local:8083", [DnsdistApiError("boom"), None], [HTTPS, HTTP], HTTP),
        # The key must not go out unencrypted.
        ("dns.local:8083", [_certificate_error()], [HTTPS], None),
        ("dns.local:8083", [DnsdistApiAuthError("no")], [HTTPS], None),
    ],
)
async def test_address_is_completed(
    hass: HomeAssistant,
    address: str,
    results: list[Exception | None],
    tried: list[str],
    stored: str | None,
) -> None:
    """The server is enough; the rest is worked out."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    validate = AsyncMock(side_effect=results)
    with (
        patch(VALIDATE, new=validate),
        patch("custom_components.dnsdist.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**ENTRY_DATA, CONF_ENDPOINT: address}
        )
    assert [call.args[1][CONF_ENDPOINT] for call in validate.await_args_list] == tried
    if stored is None:
        assert result["type"] is FlowResultType.FORM
    else:
        assert result["data"][CONF_ENDPOINT] == stored


@pytest.mark.parametrize(
    "address", ["dnsdist.local:8083", "http://dnsdist.local:8083/"]
)
async def test_short_address_of_a_configured_server(
    hass: HomeAssistant, entry: MockConfigEntry, address: str
) -> None:
    """The same server is recognized however its address is written."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**ENTRY_DATA, CONF_ENDPOINT: address}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
