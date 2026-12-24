"""Resolve source entities and the optional export selection."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .compatibility import has_homekit_equivalent
from .const import (
    CONF_EXPORT_ALL,
    CONF_GROUP_TYPE,
    CONF_INCLUDE_ENTITY_GROUPS,
    CONF_SELECTED_DEVICES,
    CONF_SELECTED_ENTITIES,
    CONF_SOURCE,
    GROUP_DOMAIN,
    is_entity_group,
    without_entity_groups,
)


def selected_entity_ids(hass: HomeAssistant, data: Mapping[str, Any]) -> list[str]:
    """Resolve the selection using both registered entities and live states."""
    source = data[CONF_SOURCE]
    registry = er.async_get(hass)
    include_entity_groups = data.get(CONF_INCLUDE_ENTITY_GROUPS, True)
    if data[CONF_GROUP_TYPE] == GROUP_DOMAIN:
        candidate_entity_ids = sorted(domain_entity_ids(hass, registry, source))
    else:
        source_entity_ids = [
            entity.entity_id
            for entity in registry.entities.values()
            if entity.config_entry_id == source and entity.disabled_by is None
        ]
        candidate_entity_ids = sorted(
            set(source_entity_ids)
            | {
                member_entity_id
                for entity_id in source_entity_ids
                for member_entity_id in _entity_group_members(hass, registry, entity_id)
            }
        )

    candidate_entity_ids = [
        entity_id
        for entity_id in candidate_entity_ids
        if ((entity := registry.async_get(entity_id)) is None or entity.disabled_by is None)
        and has_homekit_equivalent(entity_id, entity_attributes(hass, registry, entity_id))
    ]
    if not include_entity_groups:
        group_entity_ids = sorted(
            entity_id
            for entity_id in candidate_entity_ids
            if is_group_entity(hass, registry, entity_id)
        )
        candidate_entity_ids = without_entity_groups(candidate_entity_ids, group_entity_ids)
    if not data.get(CONF_EXPORT_ALL, True):
        explicit = set(data.get(CONF_SELECTED_ENTITIES, []))
        devices = set(data.get(CONF_SELECTED_DEVICES, []))
        candidate_entity_ids = [
            entity_id
            for entity_id in candidate_entity_ids
            if entity_id in explicit
            or (
                (entity := registry.async_get(entity_id)) is not None
                and entity.device_id in devices
            )
        ]
    return candidate_entity_ids


def domain_entity_ids(hass: HomeAssistant, registry: er.EntityRegistry, source: str) -> set[str]:
    """Return enabled registry entities and unregistered states in a domain."""
    return {state.entity_id for state in hass.states.async_all({source})} | {
        entity.entity_id
        for entity in registry.entities.values()
        if entity.domain == source and entity.disabled_by is None
    }


def is_group_entity(hass: HomeAssistant, registry: er.EntityRegistry, entity_id: str) -> bool:
    """Detect group helpers and unregistered YAML group entities."""
    registry_entry = registry.async_get(entity_id)
    state = hass.states.get(entity_id)
    return is_entity_group(
        registry_entry.platform if registry_entry else None,
        state.attributes.get(ATTR_ENTITY_ID) if state else None,
    )


def _entity_group_members(
    hass: HomeAssistant, registry: er.EntityRegistry, entity_id: str
) -> tuple[str, ...]:
    """Return members of an aggregate entity while rejecting unrelated attributes."""
    state = hass.states.get(entity_id)
    members = state.attributes.get(ATTR_ENTITY_ID) if state else None
    if not is_group_entity(hass, registry, entity_id) or not isinstance(members, (list, tuple)):
        return ()
    return tuple(member for member in members if isinstance(member, str))


def entity_attributes(
    hass: HomeAssistant, registry: er.EntityRegistry, entity_id: str
) -> dict[str, Any]:
    """Use live metadata, falling back to registry metadata while sources load."""
    attributes: dict[str, Any] = {}
    if entity := registry.async_get(entity_id):
        attributes.update(entity.capabilities or {})
        device_class = entity.device_class or entity.original_device_class
        if device_class is not None:
            attributes["device_class"] = device_class
        if entity.supported_features:
            attributes["supported_features"] = entity.supported_features
        if entity.unit_of_measurement is not None:
            attributes["unit_of_measurement"] = entity.unit_of_measurement
    if state := hass.states.get(entity_id):
        attributes.update(state.attributes)
    return attributes
