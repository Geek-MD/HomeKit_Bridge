"""Create independently paired HomeKit bridges from entity groups."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_NAME,
    CONF_PORT,
    EVENT_HOMEASSISTANT_STARTED,
    Platform,
)
from homeassistant.core import CoreState, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_CAMERA_ACCESSORIES,
    CONF_CHILD_ENTRY_ID,
    CONF_EXPORT_ALL,
    CONF_GROUP_TYPE,
    CONF_HOMEKIT_PIN_CODE,
    CONF_INCLUDE_ENTITY_GROUPS,
    CONF_PAIRING_CODE,
    CONF_SOURCE,
    EMPTY_FILTER_ENTITY_ID,
    GROUP_DOMAIN,
    HOMEKIT_DOMAIN,
    generate_pairing_code,
    next_homekit_port,
)
from .selection import domain_entity_ids, is_group_entity, selected_entity_ids

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Ensure the native HomeKit child bridge exists."""
    if hass.state is not CoreState.running:

        @callback
        def _reload_after_start(_event: Event) -> None:
            """Rebuild filters after every source integration has loaded."""
            hass.async_create_task(hass.config_entries.async_reload(entry.entry_id))

        entry.async_on_unload(
            hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _reload_after_start)
        )

    if CONF_PAIRING_CODE not in entry.data:
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_PAIRING_CODE: generate_pairing_code()},
        )

    # Source states and registries are complete only after startup. In particular,
    # do not delete accessories just because their integration has not loaded yet.
    if hass.state is CoreState.running:
        if not await _async_sync_camera_accessories(hass, entry):
            return False

    child_id = entry.data.get(CONF_CHILD_ENTRY_ID)
    if child_id and (child := hass.config_entries.async_get_entry(child_id)):
        homekit_data = _homekit_config(hass, entry, child.data.get(CONF_PORT))
        await _async_update_homekit_entry(hass, child, homekit_data, entry.title)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True

    homekit_data = _homekit_config(hass, entry)
    result = await hass.config_entries.flow.async_init(
        HOMEKIT_DOMAIN,
        context={"source": "import"},
        data=homekit_data,
    )
    child = result.get("result")
    if child is None:
        _LOGGER.error("HomeKit did not create a bridge for %s: %s", entry.title, result)
        return False

    hass.config_entries.async_update_entry(
        entry,
        data={**entry.data, CONF_CHILD_ENTRY_ID: child.entry_id},
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload entities while the native HomeKit entry keeps running."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove every native HomeKit entry owned by a deleted group."""
    child_ids = {
        accessory[CONF_CHILD_ENTRY_ID]
        for accessory in entry.data.get(CONF_CAMERA_ACCESSORIES, {}).values()
    }
    if child_id := entry.data.get(CONF_CHILD_ENTRY_ID):
        child_ids.add(child_id)
    for child_id in child_ids:
        if hass.config_entries.async_get_entry(child_id):
            await hass.config_entries.async_remove(child_id)


def _homekit_config(
    hass: HomeAssistant, entry: ConfigEntry, port: int | None = None
) -> dict[str, Any]:
    """Build a bridge filter that never exports cameras."""
    selected = selected_entity_ids(hass, entry.data)
    source = entry.data[CONF_SOURCE]
    if (
        entry.data[CONF_GROUP_TYPE] == GROUP_DOMAIN
        and source != "camera"
        and entry.data.get(CONF_EXPORT_ALL, True)
    ):
        entity_filter = {"include_domains": [source]}
        if not entry.data.get(CONF_INCLUDE_ENTITY_GROUPS, True):
            registry = er.async_get(hass)
            group_entity_ids = sorted(
                entity_id
                for entity_id in domain_entity_ids(hass, registry, source)
                if is_group_entity(hass, registry, entity_id)
            )
            entity_filter["exclude_entities"] = group_entity_ids
    else:
        entity_filter = {
            "include_entities": [
                entity_id for entity_id in selected if not entity_id.startswith("camera.")
            ]
            or [EMPTY_FILTER_ENTITY_ID]
        }

    return {
        CONF_NAME: entry.title,
        CONF_PORT: port if isinstance(port, int) else _available_homekit_port(hass),
        CONF_HOMEKIT_PIN_CODE: entry.data[CONF_PAIRING_CODE],
        "filter": entity_filter,
        "entity_config": {},
        "mode": "bridge",
    }


async def _async_update_homekit_entry(
    hass: HomeAssistant, child: ConfigEntry, config: dict[str, Any], title: str
) -> None:
    """Update options as well as data: native HomeKit moves filters to options."""
    data = {**child.data, **config}
    options = dict(child.options)
    for key in ("filter", "mode", "entity_config"):
        value = data.pop(key)
        # Preserve user tuning such as camera codecs and linked doorbell sensors.
        options[key] = (
            child.options.get(key, child.data.get(key, value)) if key == "entity_config" else value
        )
    if child.data != data or child.options != options or child.title != title:
        hass.config_entries.async_update_entry(child, data=data, options=options, title=title)
        await hass.config_entries.async_reload(child.entry_id)


async def _async_sync_camera_accessories(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Create one persistent native accessory for each selected camera."""
    cameras = {
        entity_id
        for entity_id in selected_entity_ids(hass, entry.data)
        if entity_id.startswith("camera.")
    }
    accessories = dict(entry.data.get(CONF_CAMERA_ACCESSORIES, {}))
    for entity_id in sorted(cameras):
        accessory = accessories.get(entity_id, {})
        child = hass.config_entries.async_get_entry(accessory.get(CONF_CHILD_ENTRY_ID, ""))
        # Entity IDs are unique and stable even when friendly names collide.
        title = f"{entry.title} · {entity_id}"
        config = {
            CONF_NAME: title,
            CONF_PORT: child.data[CONF_PORT] if child else _available_homekit_port(hass),
            "filter": {"include_entities": [entity_id]},
            "entity_config": {},
            "mode": "accessory",
        }
        if child:
            await _async_update_homekit_entry(hass, child, config, title)
        else:
            # Carry camera settings over from a pre-0.5 bridge during migration.
            if bridge_id := entry.data.get(CONF_CHILD_ENTRY_ID):
                if bridge := hass.config_entries.async_get_entry(bridge_id):
                    entity_config = bridge.options.get(
                        "entity_config", bridge.data.get("entity_config", {})
                    )
                    if entity_id in entity_config:
                        config["entity_config"] = {entity_id: entity_config[entity_id]}
            result = await hass.config_entries.flow.async_init(
                HOMEKIT_DOMAIN, context={"source": "import"}, data=config
            )
            child = result.get("result")
            if child is None:
                _LOGGER.error("HomeKit did not create an accessory for %s: %s", entity_id, result)
                return False
        accessories[entity_id] = {
            CONF_CHILD_ENTRY_ID: child.entry_id,
        }
        # Save each successful import immediately so a later failure is retryable.
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_CAMERA_ACCESSORIES: dict(accessories)}
        )

    for entity_id in sorted(set(accessories) - cameras):
        child_id = accessories[entity_id][CONF_CHILD_ENTRY_ID]
        if hass.config_entries.async_get_entry(child_id):
            if not await hass.config_entries.async_remove(child_id):
                return False
        del accessories[entity_id]
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_CAMERA_ACCESSORIES: dict(accessories)}
        )
    return True


def _available_homekit_port(hass: HomeAssistant) -> int:
    """Choose a port that is not assigned to another native HomeKit entry."""
    used_ports = {
        port
        for homekit_entry in hass.config_entries.async_entries(HOMEKIT_DOMAIN)
        if isinstance((port := homekit_entry.data.get(CONF_PORT)), int)
    }
    return next_homekit_port(used_ports)
