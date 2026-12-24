"""Conservative HomeKit equivalence policy, independent of private core APIs.

Match the native adapters available since HA 2025.1, without generic-switch,
occupancy, or entity-name fallbacks. These rules concern accessory semantics;
unknown/unavailable readings do not change an entity's compatibility.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DIRECT_DOMAINS = frozenset(
    {
        "alarm_control_panel",
        "camera",
        "climate",
        "fan",
        "humidifier",
        "input_boolean",
        "light",
        "lock",
        "switch",
        "valve",
        "water_heater",
    }
)
CONDITIONAL_DOMAINS = frozenset(
    {
        "binary_sensor",
        "cover",
        "device_tracker",
        "media_player",
        "person",
        "sensor",
    }
)
SUPPORTED_DOMAINS = DIRECT_DOMAINS | CONDITIONAL_DOMAINS

# Generic gas detection is deliberately absent: the native adapter turns it into
# carbon-monoxide detection, which does not preserve its meaning.
BINARY_SENSOR_CLASSES = frozenset(
    {
        "carbon_monoxide",
        "door",
        "garage_door",
        "moisture",
        "motion",
        "occupancy",
        "opening",
        "smoke",
        "window",
    }
)
DENSITY_SENSOR_CLASSES = frozenset(
    {
        "pm10",
        "pm25",
        "nitrogen_dioxide",
        "volatile_organic_compounds",
    }
)
MEDIA_PLAYER_CLASSES = frozenset({"tv", "receiver"})

# Public CoverEntityFeature bits, stable since the minimum supported HA release.
# OPEN | CLOSE | SET_POSITION | SET_TILT_POSITION (STOP alone is not sufficient).
COVER_POSITION_FEATURES = 1 | 2 | 4 | 128


def has_homekit_equivalent(entity_id: str, attributes: Mapping[str, Any]) -> bool:
    """Require a native accessory with the same meaning as the source entity."""
    domain = entity_id.split(".", 1)[0]
    device_class = attributes.get("device_class")
    if domain in DIRECT_DOMAINS:
        return True
    if domain in {"person", "device_tracker"}:
        # Presence at home is occupancy, but a custom class must not make core
        # choose a contact/motion service for the presence entity instead.
        return device_class in {None, "presence", "occupancy"}
    if domain == "binary_sensor":
        return device_class in BINARY_SENSOR_CLASSES
    if domain == "media_player":
        return device_class in MEDIA_PLAYER_CLASSES
    if domain == "cover":
        features = attributes.get("supported_features", 0)
        return isinstance(features, int) and bool(features & COVER_POSITION_FEATURES)
    if domain != "sensor":
        return False
    unit = attributes.get("unit_of_measurement")
    expected = None
    if device_class in {None, "temperature"} and unit in {"°C", "°F"}:
        expected = "temperature"
    elif device_class == "temperature" and unit is None:
        expected = "temperature"  # Native core defaults to Celsius.
    elif unit in {"°C", "°F"}:
        return False  # Conflicting units take precedence in native core.
    elif device_class == "humidity" and unit == "%":
        expected = "humidity"
    elif device_class == "illuminance" and unit in {None, "lx"}:
        expected = "illuminance"
    elif device_class in {"carbon_monoxide", "carbon_dioxide"} and unit in {None, "ppm"}:
        expected = device_class
    elif device_class in DENSITY_SENSOR_CLASSES and unit in {None, "µg/m³", "μg/m³"}:
        expected = device_class
    return expected is not None and expected == _native_sensor_type(entity_id, device_class, unit)


def _native_sensor_type(entity_id: str, device_class: str | None, unit: str | None) -> str | None:
    """Guard against misleading names in the minimum supported core adapters.

    Older core releases evaluate some name fallbacks before the declared class.
    Requiring the result to match prevents e.g. a CO sensor named ``gas_level``
    from being published as an air-quality density sensor.
    """
    if device_class == "temperature" or unit in {"°C", "°F"}:
        return "temperature"
    if device_class == "humidity" and unit == "%":
        return "humidity"
    if device_class == "pm10" or "pm10" in entity_id:
        return "pm10"
    if device_class == "pm25" or "pm25" in entity_id:
        return "pm25"
    if device_class in {"nitrogen_dioxide", "volatile_organic_compounds"}:
        return device_class
    if device_class == "gas" or "gas" in entity_id:
        return "gas"
    if device_class == "carbon_monoxide":
        return device_class
    if device_class == "carbon_dioxide" or "co2" in entity_id:
        return "carbon_dioxide"
    if device_class == "illuminance" or unit == "lx":
        return "illuminance"
    return None


def needs_accessory_mode(entity_id: str) -> bool:
    """Supported cameras, locks, and TV/receiver players need standalone entries."""
    return entity_id.split(".", 1)[0] in {"camera", "lock", "media_player"}
