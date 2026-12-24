"""Pairing-code sensor for HomeKit Child Bridge."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_CAMERA_ACCESSORIES, CONF_CHILD_ENTRY_ID, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the pairing-code sensor."""
    async_add_entities(
        [HomeKitPairingCodeSensor(entry)]
        + [
            HomeKitPairingCodeSensor(entry, entity_id, accessory[CONF_CHILD_ENTRY_ID])
            for entity_id, accessory in sorted(entry.data.get(CONF_CAMERA_ACCESSORIES, {}).items())
        ]
    )


class HomeKitPairingCodeSensor(SensorEntity):
    """Expose the setup code for one managed HomeKit bridge."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:shield-key"
    _attr_translation_key = "pairing_code"

    def __init__(
        self,
        entry: ConfigEntry,
        accessory_entity_id: str | None = None,
        child_entry_id: str | None = None,
    ) -> None:
        """Initialize the sensor."""
        suffix = f"_{accessory_entity_id}" if accessory_entity_id else ""
        self._attr_unique_id = f"{entry.entry_id}{suffix}_pairing_code"
        self._child_entry_id = (
            child_entry_id if accessory_entity_id else entry.data.get(CONF_CHILD_ENTRY_ID)
        )
        if accessory_entity_id:
            self._attr_translation_key = (
                "camera_pairing_code"
                if accessory_entity_id.startswith("camera.")
                else "accessory_pairing_code"
            )
            key = "camera" if accessory_entity_id.startswith("camera.") else "accessory"
            self._attr_translation_placeholders = {key: accessory_entity_id}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Home Assistant",
            model="HomeKit Child Bridge",
        )

    @property
    def native_value(self) -> str | None:
        """Read the actual code generated and persisted by native HomeKit."""
        child = self.hass.config_entries.async_get_entry(self._child_entry_id)
        runtime_data = getattr(child, "runtime_data", None)
        homekit = getattr(runtime_data, "homekit", None)
        driver = getattr(homekit, "driver", None)
        state = getattr(driver, "state", None)
        code = getattr(state, "pincode", None)
        if isinstance(code, bytes):
            return code.decode("ascii")
        return code if isinstance(code, str) else None

    @property
    def available(self) -> bool:
        """Wait for the native driver instead of displaying an unrelated code."""
        return self.native_value is not None
