[![Geek-MD - HomeKit Child Bridge](https://img.shields.io/static/v1?label=Geek-MD&message=HomeKit%20Child%20Bridge&color=blue&logo=github)](https://github.com/Geek-MD/HomeKit_Bridge)
[![Stars](https://img.shields.io/github/stars/Geek-MD/HomeKit_Bridge?style=social)](https://github.com/Geek-MD/HomeKit_Bridge)
[![Forks](https://img.shields.io/github/forks/Geek-MD/HomeKit_Bridge?style=social)](https://github.com/Geek-MD/HomeKit_Bridge)

[![GitHub Release](https://img.shields.io/github/release/Geek-MD/HomeKit_Bridge?include_prereleases&sort=semver&color=blue)](https://github.com/Geek-MD/HomeKit_Bridge/releases)
[![License](https://img.shields.io/badge/License-MIT-blue)](https://github.com/Geek-MD/HomeKit_Bridge/blob/main/LICENSE)
[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)

[![CI](https://github.com/Geek-MD/HomeKit_Bridge/actions/workflows/ci.yaml/badge.svg)](https://github.com/Geek-MD/HomeKit_Bridge/actions/workflows/ci.yaml)
[![Validate](https://github.com/Geek-MD/HomeKit_Bridge/actions/workflows/validate.yaml/badge.svg)](https://github.com/Geek-MD/HomeKit_Bridge/actions/workflows/validate.yaml)

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open HomeKit Child Bridge in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Geek-MD&repository=HomeKit_Bridge&category=integration)
<!-- ha-marketplace:exclude-end -->

<img width="200" height="200" alt="HomeKit Child Bridge logo" src="https://github.com/Geek-MD/HomeKit_Bridge/blob/main/custom_components/homekit_child_bridge/brand/logo.png?raw=true" />

# HomeKit Child Bridge

A custom Home Assistant integration that publishes groups of entities as separate
Apple Home bridges. Each entry creates a native `homekit` entry, so Home Assistant
provides an independent QR code and pairing code for every group.

## Version 0.6.0

This README documents **HomeKit Child Bridge 0.6.0**. A second setup step lets
you export every entity from a source or select specific devices and entities.
Cameras continue to use separate native HomeKit instances in accessory mode.

## 📋 Requirements

- Home Assistant 2025.1.0 or newer.
- The built-in HomeKit integration.
- An Apple Home hub is recommended for remote access and automations.

## ✨ Features

- Export all entities from a domain (`light`, `cover`, and so on), or select a subset.
- Export all or selected entities from a configured integration.
- Select devices to include their entities within the chosen source.
- Create an independent HomeKit bridge for every selection and a separate accessory for each camera.
- Configure multiple instances, each with its own bridge, port, and pairing code.
- Reconfigure an existing instance without replacing its managed bridge.
- Include entity groups, or ignore them while still exporting their individual
  members.
- Read the native Apple Home setup code from the bridge or camera pairing-code sensor.
- Automatically remove the managed bridge when its group is deleted.
- Reuse Home Assistant's built-in HomeKit implementation instead of running an
  alternative HAP server.
- Configuration UI translations for English, Spanish, German, Italian, French,
  and Portuguese.

This integration replaces the need to configure groups directly through the base
`homekit` integration. Its manifest declares `homekit` as a dependency, and the
integration uses Home Assistant's native HAP implementation internally to retain
compatibility with Home Assistant and Apple Home.

See the [0.6.0 changelog](CHANGELOG.md#060---2026-12-23) for the complete release
notes.

## 🛠 Installation

### Option 1: Marketplace (Home Assistant 2026.11 or newer)

1. Go to **Settings → Marketplace**.
2. Search for **HomeKit Child Bridge**, select **Install**, and confirm version **0.6.0**.
3. Complete setup when Home Assistant opens the integration page.

### Option 2: HACS (Home Assistant 2026.10 or older)

1. Add this repository to HACS as a custom integration repository.
2. Search for **HomeKit Child Bridge** and install version **0.6.0**.
3. Restart Home Assistant.

### Option 3: Manual installation

1. Copy `custom_components/homekit_child_bridge` into Home Assistant's
   `custom_components` directory.
2. Restart Home Assistant.

## ⚙️ Configuration

1. Go to **Settings → Devices & services → Add integration** and search for
   **HomeKit Child Bridge**.
2. Select a domain or configured integration and decide whether aggregate entity
   groups or helpers should also be included in the same dialog.
3. In **Choose what to export**, leave **Export all entities** enabled to export
   everything. To export a subset, disable it and select **Devices to export**,
   **Entities to export**, or both.
4. Open each new native **HomeKit Bridge** entry created by Home Assistant and
   scan its QR code. Each camera has a separate accessory entry to pair.

Home Assistant's native HomeKit integration presents the QR code while an
unpaired bridge is ready for pairing. The same numeric setup code remains
available in the **Pairing code** sensor created under the HomeKit Child Bridge
device.

For example, if `light.dining_room` groups three individual lights, disabling
**Include entity groups** keeps the three member lights in the bridge and omits
only `light.dining_room`. This option is disabled by default for new bridges.
Existing bridges retain their previous behavior until they are reconfigured.
The group policy also applies when selecting specific devices and entities.

To change an instance later, open **Settings → Devices & services**, select its
HomeKit Child Bridge entry, open the overflow menu, and choose **Reconfigure**.
You can add further instances from **Add integration**; an exported group can only
belong to one instance.

> Do not configure the same entities in multiple HomeKit bridges. Apple Home will
> display them as duplicates.

## Selecting devices and entities in 0.6.0

The export-selection step is available during both setup and reconfiguration,
for domain and integration sources. Its device and entity lists contain only
entities from the selected source that pass the entity-group policy.

Selecting devices and individual entities together exports their union, without
duplicates. For example, choosing the `light` domain and one device exports only
that device's lights; its battery sensor and switches are not included. Entities
without a device can be selected individually. A device's entities outside the
selected source are not exported. **Export all entities** takes precedence over
any individual choices while enabled.

Devices remain selected by their device ID, so new eligible entities belonging
to those devices are included after reloading the parent entry. Individually
selected entities remain an explicit list. If selected entities disappear, the
selection exports nothing rather than falling back to an unrestricted bridge.

Existing configurations default to exporting their entire source. Reconfigure an
entry to narrow its selection; completing only the first step does not change
its configuration. Changing the source resets the second-step defaults, and an
empty subset cannot be saved. There is still only one instance per source.

The native bridge retains its entry ID and port when the selection changes.
Cameras use the same selection rules and remain separate accessories. Removing
a camera from the selection removes its managed accessory; selecting it again
creates a new accessory that must be paired in Apple Home.

## Camera migration from versions before 0.5.0

After Home Assistant finishes starting, each selected `camera.*` entity receives
its own native HomeKit entry with `mode: accessory` and a filter containing only
that camera. This works for both camera-domain selections and integrations such
as Ring that contain cameras alongside other entity types.

The existing bridge keeps its entry ID and port, while its filter stops exporting
cameras. Camera codec settings and linked sensors are copied to the new accessory.
Other entities on that bridge keep their existing pairing. A camera-only selection
retains an empty bridge for compatibility; you do not need to pair that empty bridge.

Pair each new camera accessory in Apple Home using its native HomeKit QR code.
Previously bridged cameras must be paired again; check their room assignments,
scenes, and automations after migration. Each camera also has a separate pairing-code
sensor on the HomeKit Child Bridge device. These sensors read the code from the
native HomeKit driver and remain unavailable until that driver is ready.

Accessories retain their native entry IDs, ports, and pairing state across reloads.
They are synchronized on startup and when their parent entry is reconfigured or
reloaded. Reload the parent entry after adding cameras. Removing a camera from the
selection removes its managed accessory; deleting the parent removes all its
managed HomeKit entries. A camera that is temporarily unavailable keeps its entry
as long as it remains registered and enabled.

## 🌐 Supported languages

Version 0.6.0 includes configuration UI translations for:

- English
- French
- German
- Italian
- Portuguese
- Spanish

## Development for 0.6.0

```bash
python -m pip install -e '.[test]'
pytest
ruff check .
```

The integration version is defined in
`custom_components/homekit_child_bridge/manifest.json`. Any behavior added after
Changes for 0.6.0 must be documented in the changelog for its corresponding release.

Pull requests and pushes are checked by the same `ci.yaml` and `validate.yaml`
workflows used by Battery Devices Monitor. They run Ruff, pytest, hassfest, and
HACS validation; validation is also scheduled daily.

## 📜 License

MIT
