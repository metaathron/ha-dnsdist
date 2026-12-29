## v1.4.0

### New

- Sensors of the CPU usage, average latency, cache hit rate, dropped queries, send errors, timeouts and security status.
- The sensor of dropped queries shows in its attributes why they were dropped.
- A button that clears the cache of all pools.
- A sensor with the number of dynamic blocks. The blocked clients and domains are listed in its attribute.
- Sensors with the number of matches of every rule. They are off by default and can be turned on in the options.
- Backends have sensors of outstanding queries, queries per second and failed health checks. They are disabled by default. Failed health checks need dnsdist 1.9 or newer.
- The address of the server is enough for the setup, the path of the API is added automatically.

### Fixed

- Backends that are asked over TLS or HTTPS show their latency instead of zero.
- The API key is no longer sent to another server, or without encryption, when a proxy redirects there. Redirects to HTTPS on the same server still work.

## v1.3.0

### Fixed

- Backends without a name are shown, called by their address.
- All backends that share a name are shown. The first one keeps its entities, the others have their address in the name.
- Removing a backend no longer removes the entities of another one whose name starts the same, such as `dns` and `dns_2`.
- A backend that was removed from dnsdist and returns gets its entities back without a restart.
- Backends that were removed while Home Assistant was off no longer stay forever.
- An address that returns something else than the status of dnsdist is refused, and such an answer no longer removes the devices of all backends.
- An outage is reported after 10 seconds instead of up to 5 minutes.
- The scan interval has a minimum of 5 seconds. Zero made Home Assistant ask without a pause.
- **Reconfigure** keeps the entered values after an error.
- Whitespace around the API key is ignored.

## v1.2.0

### New

- When dnsdist refuses the API key, Home Assistant asks for a new one.
- Diagnostics can be downloaded from the page of the integration. Addresses, names and the API key are hidden.
- Czech translation of the setup, options and entity names. Entity IDs stay in English.

### Fixed

- Icons have the sizes Home Assistant asks for, including a high resolution version.

### Changed

- The API key field hides the key; the eye icon shows it.
- Added the category shown in the Home Assistant Marketplace.
- **Requires Home Assistant 2026.8 or newer.** The integration no longer uses the device registry calls that Home Assistant removes in 2027.8.
- Uptime is shown in hours. Existing installations keep seconds, the unit can be changed in the settings of the entity.
- Releases now include `dnsdist.zip`, which HACS installs.

### Development

- The installation steps in the README are hidden in the Home Assistant Marketplace.
- Tightened the permissions of the GitHub workflows, pinned the actions they use and added a security policy.
- Added tests, linting and Dependabot.

## v1.1.0

Initial release for HACS.
