"""Keep explicit HomeKit filters aligned with changing source metadata."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from .const import CONF_CAMERA_ACCESSORIES, EMPTY_FILTER_ENTITY_ID
from .selection import selected_entity_ids

# Value changes do not affect equivalence. Only these metadata fields do.
_SELECTION_ATTRIBUTES = ("device_class", "supported_features", "unit_of_measurement", "entity_id")


@callback
def async_watch_selection(
    hass: HomeAssistant, entry: ConfigEntry, bridge_entity_ids: list[str]
) -> None:
    """Debounce a parent reload when its eligible entity set changes."""
    exported = (
        frozenset(bridge_entity_ids) | frozenset(entry.data.get(CONF_CAMERA_ACCESSORIES, {}))
    ) - {EMPTY_FILTER_ENTITY_ID}
    cancel_reload = None

    @callback
    def _reload(_now) -> None:
        nonlocal cancel_reload
        cancel_reload = None
        hass.async_create_task(hass.config_entries.async_reload(entry.entry_id))

    @callback
    def _check(event: Event | None = None) -> None:
        nonlocal cancel_reload
        if event is not None and event.event_type == "state_changed":
            old = event.data.get("old_state")
            new = event.data.get("new_state")
            if (
                old is not None
                and new is not None
                and all(
                    old.attributes.get(key) == new.attributes.get(key)
                    for key in _SELECTION_ATTRIBUTES
                )
            ):
                return
        current = frozenset(selected_entity_ids(hass, entry.data))
        if current == exported:
            if cancel_reload is not None:
                cancel_reload()
                cancel_reload = None
        elif cancel_reload is None:
            cancel_reload = async_call_later(hass, 1, _reload)

    @callback
    def _cancel() -> None:
        if cancel_reload is not None:
            cancel_reload()

    entry.async_on_unload(hass.bus.async_listen("state_changed", _check))
    entry.async_on_unload(hass.bus.async_listen("entity_registry_updated", _check))
    entry.async_on_unload(_cancel)
    # Imports/reloads above can yield while sources are still creating entities.
    # Compare against the actual filter, not a second snapshot of live states.
    _check()
