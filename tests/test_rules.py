"""Tests of the optional sensors of rules."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.dnsdist.const import CONF_RULE_SENSORS

from .conftest import ENDPOINT, setup_entry, status

LONG = "qname in " + ", ".join(f"ads{n}.example." for n in range(500))


def _rule(name: str | None, rule: str, matches: int) -> dict[str, Any]:
    data = {"rule": rule, "action": "drop", "matches": matches, "uuid": "random"}
    return data if name is None else {**data, "name": name}


def _with_rules(*rules: dict[str, Any]) -> dict[str, Any]:
    return {**status(), "rules": list(rules)}


def _rule_states(hass: HomeAssistant) -> dict[str, str]:
    return {
        state.entity_id: state.state
        for state in hass.states.async_all("sensor")
        if "_rule_" in state.entity_id
    }


async def test_rules(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Rules without a name, with the same name and with a long text all work."""
    aioclient_mock.get(
        ENDPOINT,
        json=_with_rules(
            _rule("Block ads", "qtype==ANY", 1),
            _rule("", "All", 2),
            _rule(None, "All", 3),
            _rule("", LONG, 4),
            _rule("", LONG, 5),
        ),
    )
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_RULE_SENSORS: True})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    states = _rule_states(hass)
    assert states["sensor.dnsdist_server_rule_block_ads"] == "1"
    assert states["sensor.dnsdist_server_rule_all"] == "2"
    assert states["sensor.dnsdist_server_rule_all_2"] == "3"
    assert sorted(states.values()) == ["1", "2", "3", "4", "5"]
    state = hass.states.get("sensor.dnsdist_server_rule_block_ads")
    assert state.name == "DNSdist Server Rule Block ads"
    assert state.attributes["rule"] == "qtype==ANY"
    assert state.attributes["action"] == "drop"

    # Rules come and go with the configuration of dnsdist.
    entry.runtime_data.async_set_updated_data(
        _with_rules(_rule("", "All", 9), _rule("New", "qtype==A", 1))
    )
    await hass.async_block_till_done()
    assert _rule_states(hass) == {
        "sensor.dnsdist_server_rule_all": "9",
        "sensor.dnsdist_server_rule_new": "1",
    }

    # Turning the option off cleans up.
    hass.config_entries.async_update_entry(entry, options={CONF_RULE_SENSORS: False})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert not _rule_states(hass)
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert not [entity for entity in entities if "_rule_" in entity.unique_id]


async def test_rules_are_off_by_default(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """There can be a lot of them."""
    aioclient_mock.get(ENDPOINT, json=_with_rules(_rule("Block ads", "All", 1)))
    await setup_entry(hass, entry)
    assert not _rule_states(hass)
