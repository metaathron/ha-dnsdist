"""API client for dnsdist."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout
from yarl import URL

from .const import REQUEST_TIMEOUT, STATUS_PATH

MAX_REDIRECTS = 3
REDIRECTS = (301, 302, 303, 307, 308)


class DnsdistApiError(Exception):
    """Base exception for dnsdist API errors."""


class DnsdistApiAuthError(DnsdistApiError):
    """Authentication error from dnsdist API."""


def _redirect(source: URL, location: str) -> URL:
    """Return where to go next, unless it would give the API key away.

    dnsdist itself never redirects, but a proxy can, for example to HTTPS or to
    a login page of another server.
    """
    target = source.join(URL(location))
    if target.host != source.host or (
        source.scheme == "https" and target.scheme != "https"
    ):
        raise DnsdistApiError(f"dnsdist API redirects to {target.origin()}")
    return target


@dataclass(slots=True)
class DnsdistApiClient:
    """Small async client for dnsdist API."""

    session: ClientSession
    endpoint: str
    api_key: str
    verify_ssl: bool = True

    @property
    def root(self) -> str | None:
        """Return the address the other parts of the API are under, if known."""
        root = self.endpoint.removesuffix(STATUS_PATH)
        return root if root != self.endpoint else None

    async def async_get_status(self) -> dict[str, Any]:
        """Fetch status from dnsdist."""
        payload = await self._async_request("GET", self.endpoint)

        # Without this check, JSON from something else, such as a proxy, would
        # look like a dnsdist with no backends and their devices would be removed.
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("statistics"), dict)
            or not isinstance(payload.get("servers"), list)
        ):
            raise DnsdistApiError("dnsdist API returned unexpected payload")

        return payload

    async def async_get_dynamic_blocks(self) -> dict[str, dict[str, Any]]:
        """Fetch the clients and domains that are blocked at the moment."""
        payload = await self._async_request(
            "GET", f"{self.root}/jsonstat", {"command": "dynblocklist"}
        )
        if not isinstance(payload, dict) or not all(
            isinstance(block, dict) for block in payload.values()
        ):
            raise DnsdistApiError("dnsdist API returned unexpected payload")
        return payload

    async def async_clear_cache(self, pool: str) -> None:
        """Remove everything from the cache of a pool."""
        await self._async_request(
            "DELETE",
            f"{self.root}/api/v1/cache",
            # The root and everything below it.
            {"pool": pool, "name": ".", "suffix": ""},
        )

    async def _async_request(
        self, method: str, url: str, params: dict[str, str] | None = None
    ) -> Any:
        """Send a request and return the decoded answer."""
        # Encoded here, because dnsdist does not take a plus for a space.
        query = f"?{urlencode(params, quote_via=quote)}" if params else ""
        target = URL(f"{url}{query}", encoded=True)
        try:
            for _ in range(MAX_REDIRECTS + 1):
                async with self.session.request(
                    method,
                    target,
                    headers={"X-API-Key": self.api_key},
                    ssl=self.verify_ssl,
                    timeout=ClientTimeout(total=REQUEST_TIMEOUT),
                    allow_redirects=False,
                ) as response:
                    if response.status in (401, 403):
                        raise DnsdistApiAuthError("Invalid API key")
                    if response.status not in REDIRECTS:
                        response.raise_for_status()
                        return await response.json()
                    target = _redirect(target, response.headers.get("Location", ""))
            raise DnsdistApiError("dnsdist API redirects too many times")
        except ClientResponseError as err:
            raise DnsdistApiError(
                f"dnsdist API returned HTTP {err.status}: {err.message}"
            ) from err
        except TimeoutError as err:
            raise DnsdistApiError("dnsdist did not answer in time") from err
        except (ClientError, ValueError) as err:
            raise DnsdistApiError(f"dnsdist API request failed: {err}") from err
