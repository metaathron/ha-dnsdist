"""Sensor platform for dnsdist."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfInformation,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTR_ACTION, ATTR_BLOCKS, ATTR_RULE, MAX_LISTED_BLOCKS
from .coordinator import (
    KEY_CPU_USAGE,
    KEY_DYNAMIC_BLOCKS,
    DnsdistConfigEntry,
    DnsdistDataUpdateCoordinator,
)
from .entity import DnsdistMainEntity, DnsdistServerEntity


@dataclass(frozen=True, kw_only=True)
class DnsdistMainSensorDescription(SensorEntityDescription):
    """Description of a main dnsdist sensor."""

    value_fn: Callable[[dict[str, Any]], Any]
    # Added once there is a value, as some installations never have one.
    optional: bool = False
    attributes_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


@dataclass(frozen=True, kw_only=True)
class DnsdistServerSensorDescription(SensorEntityDescription):
    """Description of a backend dnsdist sensor."""

    value_fn: Callable[[dict[str, Any]], Any]


def _backend_latency(server: dict[str, Any]) -> float | None:
    """Return the latency over UDP, or over TCP, TLS and HTTPS if UDP is not used."""
    latency = server.get("latency")
    return latency or server.get("tcpLatency", latency)


# Between the entry ID and the name of a rule in unique IDs.
RULE_PREFIX = "_rule_"

# The reasons for which dnsdist drops a query. It has no total of its own.
DROP_REASONS = {
    "acl": "acl-drops",
    "rules": "rule-drop",
    "dynamic_blocks": "dyn-blocked",
    "invalid": "noncompliant-queries",
    "no_backend": "no-policy",
}


def _drop_reasons(data: dict[str, Any]) -> dict[str, float]:
    """Return the number of dropped queries for every reason."""
    statistics = data.get("statistics", {})
    return {
        reason: statistics[key]
        for reason, key in DROP_REASONS.items()
        if key in statistics
    }


# As dnsdist numbers them; zero is an unknown status or an unreleased version.
SECURITY_STATUSES = {
    1: "ok",
    2: "upgrade_recommended",
    3: "upgrade_required",
}


def _cache_hit_rate(data: dict[str, Any]) -> float | None:
    """Return the share of queries answered from the cache since the start."""
    statistics = data.get("statistics", {})
    hits, misses = statistics.get("cache-hits", 0), statistics.get("cache-misses", 0)
    return hits / (hits + misses) * 100 if hits + misses else None


def _latency(data: dict[str, Any]) -> float | None:
    """Return the average latency of the last 1000 queries over UDP."""
    microseconds = data.get("statistics", {}).get("latency-avg1000")
    return None if microseconds is None else microseconds / 1000


def _dropped(data: dict[str, Any]) -> float | None:
    """Return the number of queries dropped for any reason."""
    drops = _drop_reasons(data)
    return sum(drops.values()) if drops else None


MAIN_SENSORS: tuple[DnsdistMainSensorDescription, ...] = (
    DnsdistMainSensorDescription(
        key="dropped",
        translation_key="dropped",
        icon="mdi:cancel",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=_dropped,
        attributes_fn=_drop_reasons,
    ),
    DnsdistMainSensorDescription(
        key="latency",
        translation_key="latency",
        icon="mdi:timer",
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_latency,
    ),
    DnsdistMainSensorDescription(
        key="security_status",
        optional=True,
        translation_key="security_status",
        icon="mdi:shield-check-outline",
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=list(SECURITY_STATUSES.values()),
        value_fn=lambda data: SECURITY_STATUSES.get(
            data.get("statistics", {}).get("security-status")
        ),
    ),
    DnsdistMainSensorDescription(
        key="cache_hit_rate",
        optional=True,
        translation_key="cache_hit_rate",
        icon="mdi:database-check-outline",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_cache_hit_rate,
    ),
    DnsdistMainSensorDescription(
        key="send_errors",
        translation_key="send_errors",
        icon="mdi:upload-off",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("downstream-send-errors"),
    ),
    DnsdistMainSensorDescription(
        key="timeouts",
        translation_key="timeouts",
        icon="mdi:timer-alert-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("downstream-timeouts"),
    ),
    DnsdistMainSensorDescription(
        key="cpu_usage",
        translation_key="cpu_usage",
        icon="mdi:cpu-64-bit",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get(KEY_CPU_USAGE),
    ),
    DnsdistMainSensorDescription(
        key="uptime",
        translation_key="uptime",
        icon="mdi:clock",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get("statistics", {}).get("uptime"),
    ),
    DnsdistMainSensorDescription(
        key="fd_usage",
        translation_key="fd_usage",
        icon="mdi:file-cabinet",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get("statistics", {}).get("fd-usage"),
    ),
    DnsdistMainSensorDescription(
        key="memory_usage",
        translation_key="memory_usage",
        native_unit_of_measurement=UnitOfInformation.BYTES,
        device_class="data_size",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_unit_of_measurement=UnitOfInformation.MEBIBYTES,
        value_fn=lambda data: data.get("statistics", {}).get("real-memory-usage"),
    ),
    DnsdistMainSensorDescription(
        key="queries",
        translation_key="queries",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("queries"),
    ),
    DnsdistMainSensorDescription(
        key="responses",
        translation_key="responses",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("responses"),
    ),
    DnsdistMainSensorDescription(
        key="self_answered",
        translation_key="self_answered",
        icon="mdi:reply",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("self-answered"),
    ),
    DnsdistMainSensorDescription(
        key="cache_hits",
        translation_key="cache_hits",
        icon="mdi:database-check-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("cache-hits"),
    ),
    DnsdistMainSensorDescription(
        key="cache_misses",
        translation_key="cache_misses",
        icon="mdi:database-remove-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.get("statistics", {}).get("cache-misses"),
    ),
)

SERVER_SENSORS: tuple[DnsdistServerSensorDescription, ...] = (
    DnsdistServerSensorDescription(
        key="queries",
        translation_key="queries",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda server: server.get("queries"),
    ),
    DnsdistServerSensorDescription(
        key="responses",
        translation_key="responses",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda server: server.get("responses"),
    ),
    DnsdistServerSensorDescription(
        key="latency",
        translation_key="latency",
        icon="mdi:timer",
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_backend_latency,
    ),
    DnsdistServerSensorDescription(
        key="drop_rate",
        translation_key="drop_rate",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda server: server.get("dropRate"),
    ),
    DnsdistServerSensorDescription(
        key="outstanding",
        translation_key="outstanding",
        icon="mdi:tray-full",
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda server: server.get("outstanding"),
    ),
    DnsdistServerSensorDescription(
        key="qps",
        translation_key="qps",
        icon="mdi:speedometer",
        native_unit_of_measurement="q/s",
        entity_registry_enabled_default=False,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda server: server.get("qps"),
    ),
    # Not reported by dnsdist older than 1.9.
    DnsdistServerSensorDescription(
        key="health_check_failures",
        translation_key="health_check_failures",
        icon="mdi:heart-broken",
        entity_registry_enabled_default=False,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda server: server.get("healthCheckFailures"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DnsdistConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up dnsdist sensors from a config entry."""
    coordinator = entry.runtime_data

    known_servers: set[str] = set()

    entities: list[CoordinatorEntity] = [
        DnsdistMainSensor(coordinator, description)
        for description in MAIN_SENSORS
        if not description.optional
    ]

    for server_name in sorted(coordinator.server_names):
        known_servers.add(server_name)
        entities.extend(
            DnsdistServerSensor(coordinator, server_name, description)
            for description in SERVER_SENSORS
        )

    async_add_entities(entities)

    @callback
    def _async_add_new_server_entities() -> None:
        nonlocal known_servers
        current = coordinator.server_names
        # Forget the removed ones, so that they are added again if they return.
        known_servers &= current
        new_servers = sorted(current - known_servers)
        if not new_servers:
            return

        new_entities: list[DnsdistServerSensor] = []
        for server_name in new_servers:
            new_entities.extend(
                DnsdistServerSensor(coordinator, server_name, description)
                for description in SERVER_SENSORS
            )
        known_servers |= set(new_servers)
        async_add_entities(new_entities)

    entry.async_on_unload(
        coordinator.async_add_listener(_async_add_new_server_entities)
    )

    optional: list[DnsdistMainSensor | DnsdistDynamicBlocksSensor] = [
        DnsdistMainSensor(coordinator, description)
        for description in MAIN_SENSORS
        if description.optional
    ]
    optional.append(DnsdistDynamicBlocksSensor(coordinator))

    @callback
    def _async_add_optional_sensors() -> None:
        """Add the sensors that have got their first value."""
        ready = [sensor for sensor in optional if sensor.native_value is not None]
        for sensor in ready:
            optional.remove(sensor)
        if ready:
            async_add_entities(ready)

    _async_add_optional_sensors()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_optional_sensors))

    known_rules: set[str] = set()

    @callback
    def _async_update_rule_entities() -> None:
        """Add new rules and remove those that are gone or not wanted any more."""
        nonlocal known_rules
        current = set(coordinator.rules)
        prefix = f"{entry.entry_id}{RULE_PREFIX}"
        registry = er.async_get(hass)
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if (
                entity.unique_id.startswith(prefix)
                and entity.unique_id.removeprefix(prefix) not in current
            ):
                registry.async_remove(entity.entity_id)
        if new_rules := sorted(current - known_rules):
            async_add_entities(
                DnsdistRuleSensor(coordinator, name) for name in new_rules
            )
        known_rules = current

    _async_update_rule_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_update_rule_entities))


class DnsdistMainSensor(DnsdistMainEntity, SensorEntity):
    """Main dnsdist sensor."""

    entity_description: DnsdistMainSensorDescription

    def __init__(
        self,
        coordinator: DnsdistDataUpdateCoordinator,
        description: DnsdistMainSensorDescription,
    ) -> None:
        """Initialize sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{self._entry_id}_main_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return sensor value."""
        return self.entity_description.value_fn(self.coordinator.data or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the details of the value, if there are any."""
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data or {})


class DnsdistDynamicBlocksSensor(DnsdistMainEntity, SensorEntity):
    """The number and list of clients and domains blocked at the moment."""

    _attr_icon = "mdi:shield-off-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "dynamic_blocks"
    # Changes on every update and would only fill the database.
    _unrecorded_attributes = frozenset({ATTR_BLOCKS})

    def __init__(self, coordinator: DnsdistDataUpdateCoordinator) -> None:
        """Initialize sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._entry_id}_main_dynamic_blocks"

    @property
    def _blocks(self) -> dict[str, dict[str, Any]] | None:
        """Return the blocks without those that only warn."""
        blocks = self.coordinator.data.get(KEY_DYNAMIC_BLOCKS)
        if blocks is None:
            return None
        return {
            target: block
            for target, block in blocks.items()
            if not block.get("warning")
        }

    @property
    def native_value(self) -> int | None:
        """Return the number of blocks."""
        blocks = self._blocks
        return None if blocks is None else len(blocks)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """List the blocks, those that stopped the most queries first."""
        blocks = sorted(
            (self._blocks or {}).items(),
            key=lambda item: item[1].get("blocks", 0),
            reverse=True,
        )
        return {
            ATTR_BLOCKS: [
                {
                    "target": target,
                    "reason": block.get("reason"),
                    "action": block.get("action"),
                    "queries": block.get("blocks"),
                    "seconds_left": block.get("seconds"),
                }
                for target, block in blocks[:MAX_LISTED_BLOCKS]
            ]
        }


class DnsdistRuleSensor(DnsdistMainEntity, SensorEntity):
    """The number of queries that matched a rule."""

    _attr_icon = "mdi:filter-outline"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_translation_key = "rule_matches"
    _unrecorded_attributes = frozenset({ATTR_ACTION, ATTR_RULE})

    def __init__(self, coordinator: DnsdistDataUpdateCoordinator, name: str) -> None:
        """Initialize sensor."""
        super().__init__(coordinator)
        self._rule_name = name
        self._attr_translation_placeholders = {"rule": name}
        self._attr_unique_id = f"{self._entry_id}{RULE_PREFIX}{name}"

    @property
    def suggested_object_id(self) -> str:
        """Tell the rules apart in entity IDs."""
        return f"rule_{self._rule_name}"

    @property
    def _rule(self) -> dict[str, Any]:
        """Return the rule as dnsdist reports it."""
        return self.coordinator.rules.get(self._rule_name, {})

    @property
    def native_value(self) -> float | None:
        """Return the number of matches."""
        return self._rule.get("matches")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what the rule matches and what it does."""
        return {
            ATTR_RULE: self._rule.get("rule"),
            ATTR_ACTION: self._rule.get("action"),
        }


class DnsdistServerSensor(DnsdistServerEntity, SensorEntity):
    """Backend dnsdist sensor."""

    entity_description: DnsdistServerSensorDescription

    def __init__(
        self,
        coordinator: DnsdistDataUpdateCoordinator,
        server_name: str,
        description: DnsdistServerSensorDescription,
    ) -> None:
        """Initialize backend sensor."""
        super().__init__(coordinator, server_name)
        self.entity_description = description
        self._attr_unique_id = (
            f"{self._entry_id}_server_{server_name}_{description.key}"
        )

    @property
    def native_value(self) -> Any:
        """Return sensor value."""
        server = self.server
        if server is None:
            return None
        return self.entity_description.value_fn(server)
