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

## Version 0.7.0

This README documents **HomeKit Child Bridge 0.7.0**. Only domains, devices, and
entities with a supported HomeKit equivalent are offered and exported. Generic
switch, occupancy, and entity-name guesses are excluded. Cameras, locks, and
TV/receiver media players use separate native HomeKit accessory entries.

## 📋 Requirements

- Home Assistant 2025.1.0 or newer.
- The built-in HomeKit integration.
- An Apple Home hub is recommended for remote access and automations.

## ✨ Features

- Export all compatible entities from a domain (`light`, `cover`, and so on), or select a subset.
- Export all or selected compatible entities from a configured integration.
- Select devices to include their entities within the chosen source.
- Create an independent HomeKit bridge for every selection and separate accessories for cameras, locks, and TVs/receivers.
- Configure multiple instances, each with its own bridge, port, and pairing code.
- Reconfigure an existing instance without replacing its managed bridge.
- Include entity groups, or ignore them while still exporting their individual
  members.
- Read the native Apple Home setup code from the bridge or accessory pairing-code sensor.
- Automatically remove the managed bridge when its group is deleted.
- Reuse Home Assistant's built-in HomeKit implementation instead of running an
  alternative HAP server.
- Configuration UI translations for English, Spanish, German, Italian, French,
  and Portuguese.

This integration replaces the need to configure groups directly through the base
`homekit` integration. Its manifest declares `homekit` as a dependency, and the
integration uses Home Assistant's native HAP implementation internally to retain
compatibility with Home Assistant and Apple Home.

See the [0.7.0 changelog](CHANGELOG.md#070---2026-12-24) for the complete release
notes.

## 🛠 Installation

### Option 1: Marketplace (Home Assistant 2026.11 or newer)

1. Go to **Settings → Marketplace**.
2. Search for **HomeKit Child Bridge**, select **Install**, and confirm version **0.7.0**.
3. Complete setup when Home Assistant opens the integration page.

### Option 2: HACS (Home Assistant 2026.10 or older)

1. Add this repository to HACS as a custom integration repository.
2. Search for **HomeKit Child Bridge** and install version **0.7.0**.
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
3. In **Choose what to export**, leave **Export all compatible entities** enabled to export
   everything. To export a subset, disable it and select **Devices to export**,
   **Entities to export**, or both.
4. Open each new native **HomeKit Bridge** entry created by Home Assistant and
   scan its QR code. Cameras, locks, and TVs/receivers each have a separate accessory entry to pair.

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

## Selecting devices and entities

The export-selection step is available during both setup and reconfiguration,
for domain and integration sources. Its device and entity lists contain only
enabled entities from the selected source that pass both the HomeKit-equivalence
validation and the entity-group policy.

Selecting devices and individual entities together exports their union, without
duplicates. For example, choosing the `light` domain and one device exports only
that device's lights; its battery sensor and switches are not included. Entities
without a device can be selected individually. A device's entities outside the
selected source are not exported. **Export all compatible entities** takes precedence over
any individual choices while enabled.

Devices remain selected by their device ID, so new eligible entities belonging
to those devices are included when the parent filter refreshes. Individually
selected entities remain an explicit list. If selected entities disappear, the
selection exports nothing rather than falling back to an unrestricted bridge.

Existing configurations default to exporting all compatible entities in their source. Reconfigure an
entry to narrow its selection; completing only the first step does not change
its configuration. Changing the source resets the second-step defaults, and an
empty subset cannot be saved. There is still only one instance per source.

The native bridge retains its entry ID and port when the selection changes.
Cameras, locks, and TV/receiver players follow the same selection rules and use
standalone accessories. Removing one from the selection removes its managed
accessory; selecting it again creates a new accessory that must be paired in
Apple Home.

## HomeKit equivalence policy in 0.7.0

Compatibility is checked for each entity, including when **Export all compatible
entities** is enabled or the source is an entire integration. The following
accessory meanings are admitted using the native adapters available since the
minimum supported Home Assistant version (2025.1):

| Domain | HomeKit equivalent / requirements |
| --- | --- |
| `light` | Light |
| `switch`, `input_boolean` | On/off switch or outlet |
| `cover` | Cover, window, door, or garage with native open, close, position, or tilt-position support |
| `fan` | Fan |
| `climate` | Thermostat / heater-cooler |
| `water_heater` | Water temperature control |
| `humidifier` | Humidifier / dehumidifier |
| `lock` | Lock, exported as a standalone accessory |
| `camera` | Camera, exported as a standalone accessory |
| `alarm_control_panel` | Security system |
| `valve` | Valve |
| `media_player` | Only `tv` and `receiver` classes, exported as standalone accessories |
| `person`, `device_tracker` | Occupancy representing presence at home |
| `binary_sensor` | Only CO, door, garage-door, opening, window, moisture, motion, occupancy, or smoke classes |
| `sensor` | Only supported temperature, humidity, illuminance, CO, CO2, PM10, PM2.5, NO2, and VOC measurements |

Sensor classes and units must agree with the native adapter. Temperature uses
Celsius/Fahrenheit (or the native Celsius default), humidity requires `%`, light
uses lux, CO/CO2 use ppm, and particulate/NO2/VOC density uses micrograms per cubic
metre. Entity names alone never establish compatibility. Conservative checks also
exclude misleading names that make older core adapters choose the wrong sensor.
Binary sensors without a supported class are not converted to occupancy, and
generic gas detectors are not converted to carbon-monoxide detectors.

Unsupported domains include `event`, `timer`, `calendar`, `schedule`, `counter`,
`number`, `input_number`, `text`, `input_text`, `input_datetime`, `weather`,
`update`, `automation`, `button`, `input_button`, `scene`, `script`, `select`,
`input_select`, `remote`, `vacuum`, and `lawn_mower`. Standalone event-to-button
conversion is not implemented. Events already linked to a compatible camera as
motion or doorbell signals can continue serving that accessory.

Sources without compatible entities are omitted. A device is offered only when
it has eligible entities in the chosen source. Registered metadata is used when
live source states are temporarily absent; an entity with insufficient metadata
is omitted until compatibility can be established.

Every managed bridge uses an explicit validated entity list, including full-domain
exports. Changes to entity registrations, relevant metadata, or group membership
automatically refresh the parent entry when its eligible set changes. Refreshes
are debounced; ordinary reading changes do not reload the bridge. Empty lists use
a sentinel and never turn into unrestricted exports.

### Upgrading to 0.7.0

Existing native bridge IDs and ports are retained. Previously exported entities
without a genuine equivalent are removed on setup/refresh, even if they were
explicitly selected in an earlier version. An existing unsupported source is
retained as an empty bridge so you can reconfigure or delete it. Reconfiguration
offers only compatible replacement sources and does not preselect an invalid one.

Existing camera accessory IDs and pairing states are retained. Previously bridged
locks and TV/receiver media players move to their own accessory entries and must
be paired again in Apple Home. Review rooms, scenes, and automations that reference
removed or migrated accessories. Each standalone accessory has its own pairing-code
sensor; the existing camera sensor IDs and translations are retained.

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
They are synchronized on startup, reconfiguration, reload, and changes to the
eligible entity set. Removing a camera from the selection removes its managed accessory; deleting the parent removes all its
managed HomeKit entries. A camera that is temporarily unavailable keeps its entry
as long as it remains registered and enabled.

## 🌐 Supported languages

Version 0.7.0 includes configuration UI translations for:

- English
- French
- German
- Italian
- Portuguese
- Spanish

## Development for 0.7.0

```bash
python -m pip install -e '.[test]'
pytest
ruff check .
```

The integration version is defined in
`custom_components/homekit_child_bridge/manifest.json`. Any behavior added after
Changes for 0.7.0 must be documented in the changelog for its corresponding release.

Pull requests and pushes are checked by the same `ci.yaml` and `validate.yaml`
workflows used by Battery Devices Monitor. They run Ruff, pytest, hassfest, and
HACS validation; validation is also scheduled daily.

## 📜 License

MIT
