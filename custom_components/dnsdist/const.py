"""Constants for the dnsdist integration."""

from __future__ import annotations

DOMAIN = "dnsdist"

CONF_API_KEY = "api_key"
CONF_ENDPOINT = "endpoint"
CONF_RULE_SENSORS = "rule_sensors"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_VERIFY_SSL = "verify_ssl"

DEFAULT_SCAN_INTERVAL = 30
MIN_SCAN_INTERVAL = 5
REQUEST_TIMEOUT = 10
MAX_RULE_NAME = 100
# There can be thousands of dynamic blocks during an attack.
MAX_LISTED_BLOCKS = 50
# What the endpoint ends with, unless a proxy changes it.
STATUS_PATH = "/api/v1/servers/localhost"
DEFAULT_VERIFY_SSL = True

PLATFORMS = ["binary_sensor", "button", "sensor"]

MAIN_DEVICE_ID = "instance"

ATTR_ACTION = "action"
ATTR_ADDRESS = "address"
ATTR_BLOCKS = "blocks"
ATTR_PROTOCOL = "protocol"
ATTR_RULE = "rule"
ATTR_SERVER_ID = "id"
ATTR_SERVER_NAME = "name"
