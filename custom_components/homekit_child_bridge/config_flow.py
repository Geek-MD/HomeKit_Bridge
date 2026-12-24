"""Config flow for HomeKit Child Bridge."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)

from .compatibility import SUPPORTED_DOMAINS
from .const import (
    CONF_EXPORT_ALL,
    CONF_GROUP_TYPE,
    CONF_INCLUDE_ENTITY_GROUPS,
    CONF_PAIRING_CODE,
    CONF_SELECTED_DEVICES,
    CONF_SELECTED_ENTITIES,
    CONF_SOURCE,
    DOMAIN,
    GROUP_DOMAIN,
    GROUP_INTEGRATION,
    generate_pairing_code,
)
from .selection import selected_entity_ids


class HomeKitChildBridgeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one independently paired HomeKit bridge."""

    VERSION = 1
    _pending_data: dict[str, Any] | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Choose the source and entity-group policy."""
        if user_input is not None:
            return await self._async_prepare_selection(user_input)

        return self._show_bridge_form("user")

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Reconfigure an existing child bridge."""
        entry = self._get_reconfigure_entry()
        self.context["reconfigure_entry_id"] = entry.entry_id
        if user_input is not None:
            return await self._async_prepare_selection(user_input)

        return self._show_bridge_form("reconfigure", entry)

    def _show_bridge_form(
        self, step_id: str, entry: config_entries.ConfigEntry | None = None
    ) -> config_entries.ConfigFlowResult:
        """Show source selection and group policy together."""
        options = self._source_options()
        if not options:
            return self.async_abort(reason="no_compatible_entities")
        selection_field = (
            vol.Required(
                CONF_SOURCE,
                default=f"{entry.data[CONF_GROUP_TYPE]}:{entry.data[CONF_SOURCE]}",
            )
            if entry and f"{entry.data[CONF_GROUP_TYPE]}:{entry.data[CONF_SOURCE]}" in dict(options)
            else vol.Required(CONF_SOURCE)
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {
                    selection_field: SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=value, label=label)
                                for value, label in options
                            ],
                            mode="dropdown",
                        )
                    ),
                    vol.Required(
                        CONF_INCLUDE_ENTITY_GROUPS,
                        default=(
                            entry.data.get(CONF_INCLUDE_ENTITY_GROUPS, True) if entry else False
                        ),
                    ): bool,
                }
            ),
        )

    async def _async_prepare_selection(
        self, user_input: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Validate the source before showing its available entities and devices."""
        selection = user_input[CONF_SOURCE]
        if selection not in dict(self._source_options()):
            return self.async_abort(reason="invalid_source")
        entry_id = self.context.get("reconfigure_entry_id")
        if any(
            candidate.entry_id != entry_id and candidate.unique_id == selection
            for candidate in self.hass.config_entries.async_entries(DOMAIN)
        ):
            return self.async_abort(reason="already_configured")
        group_type, source = selection.split(":", 1)
        self._pending_data = {
            CONF_GROUP_TYPE: group_type,
            CONF_SOURCE: source,
            CONF_INCLUDE_ENTITY_GROUPS: user_input[CONF_INCLUDE_ENTITY_GROUPS],
        }
        return await self.async_step_export()

    async def async_step_export(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Choose all source entities or the union of selected devices and entities."""
        assert self._pending_data is not None
        candidates = selected_entity_ids(self.hass, self._pending_data)
        if not candidates:
            return self.async_abort(reason="no_compatible_entities")
        registry = er.async_get(self.hass)
        device_registry = dr.async_get(self.hass)
        device_ids = {
            entity.device_id
            for entity_id in candidates
            if (entity := registry.async_get(entity_id)) is not None
            and entity.device_id is not None
        }
        device_options = []
        for device_id in sorted(device_ids):
            device = device_registry.async_get(device_id)
            name = (device.name_by_user or device.name) if device else None
            device_options.append(SelectOptionDict(value=device_id, label=name or device_id))
        device_options.sort(key=lambda option: option["label"].casefold())
        defaults = {}
        if entry_id := self.context.get("reconfigure_entry_id"):
            entry = self.hass.config_entries.async_get_entry(entry_id)
            if entry and all(
                entry.data.get(key) == self._pending_data[key]
                for key in (CONF_GROUP_TYPE, CONF_SOURCE)
            ):
                defaults = entry.data
        errors = {}
        if user_input is not None:
            defaults = user_input
            entities = set(user_input.get(CONF_SELECTED_ENTITIES, []))
            devices = set(user_input.get(CONF_SELECTED_DEVICES, []))
            if not entities.issubset(candidates) or not devices.issubset(device_ids):
                errors["base"] = "invalid_selection"
            elif not user_input[CONF_EXPORT_ALL] and not (entities or devices):
                errors["base"] = "empty_selection"
            else:
                return await self._async_finish(
                    {
                        **self._pending_data,
                        CONF_EXPORT_ALL: user_input[CONF_EXPORT_ALL],
                        CONF_SELECTED_ENTITIES: sorted(entities),
                        CONF_SELECTED_DEVICES: sorted(devices),
                    }
                )
        return self.async_show_form(
            step_id="export",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EXPORT_ALL, default=defaults.get(CONF_EXPORT_ALL, True)
                    ): bool,
                    vol.Optional(
                        CONF_SELECTED_DEVICES,
                        default=sorted(set(defaults.get(CONF_SELECTED_DEVICES, [])) & device_ids),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=device_options,
                            multiple=True,
                            mode="dropdown",
                        )
                    ),
                    vol.Optional(
                        CONF_SELECTED_ENTITIES,
                        default=sorted(
                            set(defaults.get(CONF_SELECTED_ENTITIES, [])) & set(candidates)
                        ),
                    ): EntitySelector(
                        EntitySelectorConfig(include_entities=candidates, multiple=True)
                    ),
                }
            ),
        )

    async def _async_finish(self, data: dict[str, Any]) -> config_entries.ConfigFlowResult:
        """Commit both steps only after the export selection has been validated."""
        unique_id = f"{data[CONF_GROUP_TYPE]}:{data[CONF_SOURCE]}"
        label = dict(self._source_options()).get(unique_id, data[CONF_SOURCE])
        if entry_id := self.context.get("reconfigure_entry_id"):
            entry = self.hass.config_entries.async_get_entry(entry_id)
            assert entry is not None
            if any(
                candidate.entry_id != entry.entry_id and candidate.unique_id == unique_id
                for candidate in self.hass.config_entries.async_entries(DOMAIN)
            ):
                return self.async_abort(reason="already_configured")
            self.hass.config_entries.async_update_entry(
                entry, unique_id=unique_id, title=f"HomeKit · {label}"
            )
            return self.async_update_reload_and_abort(entry, data_updates=data)

        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"HomeKit · {label}",
            data={**data, CONF_PAIRING_CODE: generate_pairing_code()},
        )

    def _source_options(self) -> list[tuple[str, str]]:
        """Return domains and integrations in one source selector."""
        registry = er.async_get(self.hass)
        domains = sorted(
            {entry.domain for entry in registry.entities.values()}
            | {state.entity_id.split(".", 1)[0] for state in self.hass.states.async_all()}
        )
        domain_options = [
            (
                f"{GROUP_DOMAIN}:{domain}",
                f"Domain · {domain.replace('_', ' ').title()}",
            )
            for domain in domains
            if domain in SUPPORTED_DOMAINS
            and selected_entity_ids(
                self.hass,
                {
                    CONF_GROUP_TYPE: GROUP_DOMAIN,
                    CONF_SOURCE: domain,
                },
            )
        ]

        used_entry_ids = {
            entry.config_entry_id
            for entry in registry.entities.values()
            if entry.config_entry_id is not None
        }
        entries = [
            entry
            for entry in self.hass.config_entries.async_entries()
            if entry.entry_id in used_entry_ids
            and entry.domain not in {DOMAIN, "homekit"}
            and selected_entity_ids(
                self.hass,
                {
                    CONF_GROUP_TYPE: GROUP_INTEGRATION,
                    CONF_SOURCE: entry.entry_id,
                },
            )
        ]
        integration_options = sorted(
            (
                (f"{GROUP_INTEGRATION}:{entry.entry_id}", f"Integration · {entry.title}")
                for entry in entries
            ),
            key=lambda item: item[1].casefold(),
        )
        return domain_options + integration_options
