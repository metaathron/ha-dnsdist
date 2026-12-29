# dnsdist – Home Assistant Integration

Custom integration for Home Assistant that connects to the dnsdist API and exposes server statistics and upstream DNS servers as devices with sensors and binary sensors.

## Source project
https://dnsdist.org

---

<!-- ha-marketplace:exclude-start -->
## Installation

Requires Home Assistant 2026.8 or newer.

### Installation via the Home Assistant Marketplace / HACS

1. Open this repository in your Home Assistant. It is added as a custom repository if it is not in the catalog yet:

[![Open this repository in the Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=metaathron&repository=ha-dnsdist&category=integration)

2. Install the integration and restart Home Assistant.
3. Set up the integration using the UI:

[![Add Integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=dnsdist)

### Manual Installation

1. Download `dnsdist.zip` from the [latest release](https://github.com/metaathron/ha-dnsdist/releases/latest).
2. Extract it to `custom_components/dnsdist` in the configuration directory of Home Assistant.
3. Restart Home Assistant.
4. Set up the integration using the button above.
<!-- ha-marketplace:exclude-end -->

---

## Setup

1. Go to **Settings → Devices & Services**  
2. Click **Add Integration**  
3. Select **dnsdist**  
4. Enter:
   - Address (e.g. `http://<host>:8083`). The path `/api/v1/servers/localhost` is added automatically. Without `http://` or `https://`, HTTPS is tried first.
   - API key  

---

## Devices & Entities

### dnsdist Server (main device)

Represents the dnsdist instance.

**Sensors:**
- `dnsdist_uptime`
- `dnsdist_fd_usage`
- `dnsdist_memory_usage`
- `dnsdist_queries`
- `dnsdist_responses`
- `dnsdist_self_answered`
- `dnsdist_cache_hits`
- `dnsdist_cache_misses`
- `dnsdist_cache_hit_rate` – share of queries answered from the cache since dnsdist started; missing without a cache
- `dnsdist_cpu_usage` – 100 % is one core, so dnsdist with more threads can go above it
- `dnsdist_dropped` – queries stopped by the ACL, rules or dynamic blocks, invalid ones and those with no backend available; the attributes show the number for every reason
- `dnsdist_send_errors` and `dnsdist_timeouts` – queries that could not be sent to a backend or were not answered in time
- `dnsdist_latency` – average of the last 1000 queries over UDP
- `dnsdist_security_status` – whether dnsdist recommends or requires an upgrade; missing if dnsdist does not know, for example in builds that are not official releases
- `dnsdist_dynamic_blocks` – number of clients and domains blocked at the moment, up to 50 of them are listed in the `blocks` attribute
- `dnsdist_rule_<name>` – number of matches of every rule, only if **Sensors of rules** is turned on in the options

**Button:**
- `dnsdist_clear_cache` – clears the cache of all pools; missing without a cache

The button and dynamic blocks need an endpoint that ends with `/api/v1/servers/localhost`. The sensor of dynamic blocks is missing if dnsdist does not report them, for example in the smaller of the two OpenWrt packages (`dnsdist`, not `dnsdist-full`).

---

### Backend Servers (one device per upstream)

Each upstream server from dnsdist (`servers[]`) is represented as its own device.

**Sensors:**
- `dnsdist_<name>_queries`
- `dnsdist_<name>_responses`
- `dnsdist_<name>_latency`
- `dnsdist_<name>_drop_rate`
- `dnsdist_<name>_outstanding` – queries waiting for an answer (disabled by default)
- `dnsdist_<name>_qps` – queries per second (disabled by default)
- `dnsdist_<name>_health_check_failures` – needs dnsdist 1.9 or newer (disabled by default)

**Binary sensor:**
- `dnsdist_<name>_state`

**Attributes (on state entity):**
- `address`
- `protocol`
- `id`
- `name`

**Behavior:**
- A backend without a name is called by its address; if several backends share a name, the address is added to the others
- Devices are created automatically when a new backend appears
- Devices are removed automatically when a backend disappears

---

## Features

- Server-level monitoring (dnsdist instance)
- Upstream server monitoring as separate devices
- Automatic backend discovery
- Dynamic device creation and removal
- Query and response statistics
- Self-answered queries tracking
- Cache statistics (hits/misses, hit rate) and a button that clears the cache
- CPU usage, latency, dropped and failed queries, security status
- Dynamic blocks and, optionally, matches of rules
- Backend health monitoring (state, latency, drop rate)
- Configurable polling interval

---

## Support

If you find this integration useful, you can support the development:

[![Buy Me a Coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://buymeacoffee.com/metaathron)

---

## License

This project is licensed under the MIT License.

Copyright (c) 2026 [metaathron](https://github.com/metaathron/)

You are free to use, modify, and distribute this software in accordance with the MIT License.

If you find this project useful, attribution and a link back to the original repository are appreciated:
<https://github.com/metaathron/ha-dnsdist>
