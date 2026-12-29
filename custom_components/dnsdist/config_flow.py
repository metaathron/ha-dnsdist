"""Config flow for dnsdist."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

from aiohttp import ClientConnectorCertificateError
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import DnsdistApiAuthError, DnsdistApiClient, DnsdistApiError
from .const import (
    CONF_API_KEY,
    CONF_ENDPOINT,
    CONF_RULE_SENSORS,
    CONF_SCAN_INTERVAL,
    CONF_VERIFY_SSL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
    STATUS_PATH,
)

# Hidden while typing; the eye icon in the field shows the value.
SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _normalize_endpoint(endpoint: str) -> str:
    """Add the path of the API, unless there is another one."""
    endpoint = endpoint.strip().rstrip("/")
    if "/" not in endpoint.partition("://")[2]:
        endpoint += STATUS_PATH
    return endpoint


def _possible_endpoints(address: str) -> list[str]:
    """Return what the entered address can mean, the safest first."""
    address = address.strip()
    if "://" in address:
        return [_normalize_endpoint(address)]
    return [
        _normalize_endpoint(f"{scheme}://{address}") for scheme in ("https", "http")
    ]


def _entry_matches_endpoint(entry: ConfigEntry, address: str) -> bool:
    """Check if another entry already uses the address."""
    return _normalize_endpoint(entry.data[CONF_ENDPOINT]) in _possible_endpoints(
        address
    )


async def _validate_input(hass, data: dict[str, Any]) -> None:
    """Validate user input by calling dnsdist."""
    client = DnsdistApiClient(
        async_get_clientsession(hass),
        _normalize_endpoint(data[CONF_ENDPOINT]),
        data[CONF_API_KEY],
        data[CONF_VERIFY_SSL],
    )
    await client.async_get_status()


async def _async_find_endpoint(hass, data: dict[str, Any]) -> dict[str, Any]:
    """Return the data with the endpoint that works."""
    *others, last = _possible_endpoints(data[CONF_ENDPOINT])
    for endpoint in others:
        found = {**data, CONF_ENDPOINT: endpoint}
        try:
            await _validate_input(hass, found)
        except DnsdistApiAuthError:
            raise
        except DnsdistApiError as err:
            # The key must not go out unencrypted just because of a certificate.
            if isinstance(err.__cause__, ClientConnectorCertificateError):
                raise
        else:
            return found
    found = {**data, CONF_ENDPOINT: last}
    await _validate_input(hass, found)
    return found


class DnsdistConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for dnsdist."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry):
        """Return options flow handler."""
        return DnsdistOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            normalized = {
                CONF_ENDPOINT: user_input[CONF_ENDPOINT],
                CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                CONF_VERIFY_SSL: user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            }

            if any(
                _entry_matches_endpoint(entry, normalized[CONF_ENDPOINT])
                for entry in self._async_current_entries()
            ):
                return self.async_abort(reason="already_configured")

            try:
                normalized = await _async_find_endpoint(self.hass, normalized)
            except DnsdistApiAuthError:
                errors["base"] = "invalid_auth"
            except DnsdistApiError:
                errors["base"] = "cannot_connect"
            else:
                parsed = urlparse(normalized[CONF_ENDPOINT])
                title = parsed.hostname or "dnsdist"
                return self.async_create_entry(title=title, data=normalized)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_config_schema(user_input),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Ask for new credentials after the server refused the stored ones."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Check and store the new credentials."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            data = {**entry.data, CONF_API_KEY: user_input[CONF_API_KEY].strip()}
            try:
                await _validate_input(self.hass, data)
            except DnsdistApiAuthError:
                errors["base"] = "invalid_auth"
            except DnsdistApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(entry, data=data)

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): SECRET}),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle reconfigure flow."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            normalized = {
                CONF_ENDPOINT: user_input[CONF_ENDPOINT],
                CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                CONF_VERIFY_SSL: user_input.get(
                    CONF_VERIFY_SSL,
                    entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
                ),
            }

            if any(
                other.entry_id != entry.entry_id
                and _entry_matches_endpoint(other, normalized[CONF_ENDPOINT])
                for other in self._async_current_entries()
            ):
                return self.async_abort(reason="already_configured")

            try:
                normalized = await _async_find_endpoint(self.hass, normalized)
            except DnsdistApiAuthError:
                errors["base"] = "invalid_auth"
            except DnsdistApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=normalized,
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_build_config_schema(user_input or entry.data),
            errors=errors,
        )


class DnsdistOptionsFlow(OptionsFlowWithReload):
    """dnsdist options flow."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=self.config_entry.options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL)),
                    vol.Required(
                        CONF_RULE_SENSORS,
                        default=self.config_entry.options.get(CONF_RULE_SENSORS, False),
                    ): bool,
                }
            ),
        )


def _build_config_schema(defaults: dict[str, Any] | None) -> vol.Schema:
    """Build config schema."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_ENDPOINT, default=defaults.get(CONF_ENDPOINT, "")): str,
            vol.Required(CONF_API_KEY, default=defaults.get(CONF_API_KEY, "")): SECRET,
            vol.Required(
                CONF_VERIFY_SSL,
                default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            ): bool,
        }
    )
