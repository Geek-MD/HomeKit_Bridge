# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [0.7.0] - 2026-12-24

### Added

- A shared, conservative HomeKit-equivalence policy for source selectors, device
  and entity choices, and final exports, including entire-integration exports.
- Validation of binary-sensor classes, numerical sensor measurements/units,
  cover capabilities, and TV/receiver media-player classes. Unsupported generic
  switches, occupancy defaults, and entity-name guesses are excluded.
- Automatic, debounced filter refresh when entity registrations, relevant
  metadata, or group membership change the eligible selection. Ordinary value
  changes do not reload bridges, and pending refreshes are cancelled on unload.
- Standalone accessory entries and translated pairing-code sensors for locks
  and TV/receiver media players, reusing the existing camera lifecycle.

### Changed

- Hide unsupported domains and integrations without compatible entities. Offer
  only devices and entities that satisfy the same export policy.
- Always use explicit validated native HomeKit filters, including full-domain
  selections; unsupported or empty legacy sources cannot publish generic devices.
- Retain registry metadata during temporary source unavailability, preserve
  existing bridge identities and camera ownership, and guide reconfiguration of
  sources that no longer qualify.
- Updated the manifest, project version, README, and all six UI languages.

### Migration

- Previously published entities without an equivalent are removed from HomeKit.
  Existing entries with unsupported sources remain as empty bridges until changed
  or deleted. Existing camera pairings are retained.
- Previously bridged locks and TVs/receivers move to independent accessory entries
  and require pairing again in Apple Home. Review affected rooms and automations.

## [0.6.0] - 2026-12-23

### Added

- A second setup and reconfiguration step for exporting the entire source or a
  subset of devices, individual entities, or both. This works with domain and
  integration sources and is translated into all six supported languages.
- Source-scoped device selection: selecting a device in the `light` domain
  exports only its eligible lights, without exporting its sensors or switches.
- Individual selection of entities without devices, including unregistered YAML
  entities. Disabled entities are excluded from the available subset choices.
- Validation for empty subsets and selections that no longer belong to the
  source, with existing choices restored during reconfiguration.

### Changed

- Existing configurations keep exporting the entire source until explicitly
  reconfigured. Source and export choices are saved together after both steps.
- Subsets use explicit HomeKit entity filters. Missing selections cannot become
  unrestricted bridges, and camera accessories follow the same export choices.
- Added shared selection resolution for the config flow, bridge filters, and
  camera accessories, while preserving bridge identity, port, and camera behavior.

## [0.5.0] - 2026-12-23

### Added

- A separate native HomeKit accessory instance for each selected camera, with
  persistent ownership tracking and a translated pairing-code sensor.
- Synchronization of camera accessories on startup, reload, and reconfiguration,
  including cleanup when cameras leave the selection or their parent is deleted.

### Fixed

- Stop exporting cameras through bridges, preventing Home Assistant's warning
  about using camera entities outside accessory mode.
- Update native HomeKit options as well as entry data during reconfiguration.
- Read pairing-code sensors from the native HomeKit driver. Native HomeKit
  generates its own code rather than using the imported `pin_code` field.

### Migration

- Existing bridges retain their identity and port. Camera settings are copied
  to new accessories, but cameras must be paired again in Apple Home. Review
  camera room assignments and automations after pairing.
- Camera-only selections retain an empty compatibility bridge, which does not
  need pairing. Other entities keep their existing bridge pairing.

## [0.4.2] - 2026-11-09

### Changed
- Added the other-ecosystems category used by the Home Assistant 2026.11 Marketplace.
- Removed obsolete HACS metadata.

## [0.4.1] - 2026-11-04

### Fixed

- Combine the domain/integration selector and the **Include entity groups or
  helpers** choice into one dialog for both initial configuration and
  reconfiguration. Individual entities remain included regardless of this
  choice.
- Include the individual members of a selected group-helper entry even when
  those members belong to other integrations, and prevent an empty selection
  from becoming an unfiltered HomeKit bridge.
- Rebuild entity-group exclusions after Home Assistant finishes starting so
  registered groups cannot slip through because their states loaded later.

## [0.4.0] - 2026-11-03

### Added

- An **Include entity groups** option in both initial configuration and
  reconfiguration. It is disabled for new bridges so the individual members of
  groups, such as the three lights in a dining-room light group, are exported
  without also exporting the aggregate group entity.

### Changed

- Existing entries continue to include entity groups until they are explicitly
  reconfigured, preserving backward compatibility during upgrade.

## [0.3.2] - 2026-09-22

### Fixed

- Avoid importing the native HomeKit integration's private constants module
  during config-flow discovery. This prevents Home Assistant from rejecting the
  flow with `Invalid handler specified` when that private module's exports differ
  between Home Assistant releases.

## [0.3.1] - 2026-09-20

### Fixed

- Import the HomeKit-specific `CONF_PIN_CODE` constant from the native HomeKit
  integration instead of the Home Assistant global constants module, restoring
  compatibility with Home Assistant versions where that constant is no longer
  globally exported.

## [0.3.0] - 2026-09-20

### Added

- Reconfiguration flows for changing the domain or integration exported by an
  existing child bridge.
- One pairing-code sensor per integration instance, backed by the same setup code
  supplied to Home Assistant's native HomeKit bridge.
- Automatic generation of valid, random HomeKit setup codes for both new and
  upgraded entries.

### Changed

- Reconfiguring an instance now synchronizes and reloads its managed native
  HomeKit entry while preserving its assigned port and entry identity.

## [0.2.0] - 2026-09-20

### Fixed

- Include a unique port when importing each managed bridge into Home Assistant's
  native HomeKit integration. This prevents setup from failing with
  `KeyError: 'port'` on Home Assistant versions that require the port in import
  data.

## [0.1.0] - 2026-09-20

### Added

- A configuration flow for creating groups by domain or integration.
- A separate native HomeKit bridge for every group.
- Independent QR codes and pairing provided by Home Assistant.
- Automatic removal of a managed HomeKit bridge when its group is deleted.
- English, Spanish, German, Italian, French, and Portuguese configuration UI
  strings.
- HACS installation metadata.
- A manifest issue tracker for HACS validation.
- Hassfest-compatible manifest key ordering.
- Correct space-delimited HACS exclusions for GitHub-managed repository metadata
  and external brand assets.
- Battery Devices Monitor-style `ci.yaml` and `validate.yaml` GitHub Actions for
  tests, linting, Home Assistant validation, and HACS validation.
- Management of grouped bridges in place of direct group configuration through
  the base `homekit` integration.
- English base documentation for installation, configuration, and development.

[0.1.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.1.0
[0.2.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.2.0
[0.3.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.3.0
[0.3.1]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.3.1
[0.3.2]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.3.2
[0.4.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.4.0
[0.4.1]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.4.1

[0.4.2]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.4.2
[0.5.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.5.0
[0.6.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.6.0
[0.7.0]: https://github.com/Geek-MD/HomeKit_Bridge/releases/tag/v0.7.0
