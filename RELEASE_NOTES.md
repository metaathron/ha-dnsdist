## v1.2.0

### New

- Czech translation of the setup, options and entity names. Entity IDs stay in English.

### Fixed

- Icons have the sizes Home Assistant asks for, including a high resolution version.

### Changed

- Added the category shown in the Home Assistant Marketplace.
- **Requires Home Assistant 2026.8 or newer.** The integration no longer uses the device registry calls that Home Assistant removes in 2027.8.
- Uptime is shown in hours. Existing installations keep seconds, the unit can be changed in the settings of the entity.
- Releases now include `dnsdist.zip`, which HACS installs.

### Development

- Added tests, linting and Dependabot.

## v1.1.0

Initial release for HACS.
