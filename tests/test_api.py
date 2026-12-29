"""Tests for the dnsdist API client."""

from __future__ import annotations

from unittest.mock import MagicMock

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.dnsdist.api import (
    DnsdistApiAuthError,
    DnsdistApiClient,
    DnsdistApiError,
)

from .conftest import ENDPOINT, status


def _client(hass: HomeAssistant) -> DnsdistApiClient:
    return DnsdistApiClient(async_get_clientsession(hass), ENDPOINT, "secret")


async def test_status_sends_api_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The API key is sent in the header dnsdist expects."""
    aioclient_mock.get(ENDPOINT, json=status())
    assert await _client(hass).async_get_status() == status()
    assert aioclient_mock.mock_calls[0][3] == {"X-API-Key": "secret"}


@pytest.mark.parametrize("code", [401, 403])
async def test_rejected_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, code: int
) -> None:
    """A rejected key is told apart from other errors."""
    aioclient_mock.get(ENDPOINT, status=code)
    with pytest.raises(DnsdistApiAuthError):
        await _client(hass).async_get_status()


@pytest.mark.parametrize(
    "response",
    [
        {"status": 500},
        {"exc": aiohttp.ClientError("boom")},
        {"exc": TimeoutError()},
        {"text": "not json"},
        {"json": ["unexpected"]},
        {"json": {"error": "bad gateway"}},
        {"json": {"queries": 5, "uptime": 10}},
        {"json": {"statistics": {}, "servers": None}},
    ],
)
async def test_other_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, response: dict
) -> None:
    """Every other failure is a plain API error."""
    aioclient_mock.get(ENDPOINT, **response)
    with pytest.raises(DnsdistApiError) as err:
        await _client(hass).async_get_status()
    assert not isinstance(err.value, DnsdistApiAuthError)


async def test_timeout() -> None:
    """The limit is well below the five minutes of the shared session."""
    session = MagicMock()
    session.request.side_effect = TimeoutError
    with pytest.raises(DnsdistApiError, match="did not answer in time"):
        await DnsdistApiClient(session, ENDPOINT, "secret").async_get_status()
    assert session.request.call_args.kwargs["timeout"].total == 10
