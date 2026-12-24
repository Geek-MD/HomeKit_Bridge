"""Isolated Home Assistant API doubles for config entries and registries."""

from __future__ import annotations

import asyncio
import sys
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import voluptuous as vol

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "homekit_child_bridge"


@pytest.fixture
def bridge(monkeypatch):
    """Load the integration against only the HA interfaces used by this module."""
    modules = {}
    for name in (
        "homeassistant",
        "homeassistant.config_entries",
        "homeassistant.const",
        "homeassistant.core",
        "homeassistant.helpers",
        "homeassistant.helpers.entity_registry",
        "homeassistant.components",
        "homeassistant.components.sensor",
        "homeassistant.helpers.device_registry",
        "homeassistant.helpers.entity_platform",
        "homeassistant.helpers.event",
    ):
        modules[name] = ModuleType(name)
        monkeypatch.setitem(sys.modules, name, modules[name])
    modules["homeassistant.config_entries"].ConfigEntry = SimpleNamespace
    constants = modules["homeassistant.const"]
    constants.ATTR_ENTITY_ID = "entity_id"
    constants.CONF_NAME = "name"
    constants.CONF_PORT = "port"
    constants.EVENT_HOMEASSISTANT_STARTED = "started"
    constants.Platform = SimpleNamespace(SENSOR="sensor")
    core = modules["homeassistant.core"]
    core.CoreState = SimpleNamespace(running="running")
    core.Event = core.HomeAssistant = SimpleNamespace
    core.callback = lambda function: function
    modules["homeassistant.components.sensor"].SensorEntity = type("SensorEntity", (), {})
    modules["homeassistant.helpers.device_registry"].DeviceInfo = dict
    modules["homeassistant.helpers.entity_platform"].AddConfigEntryEntitiesCallback = object

    entries = {}
    states = {}
    registry = SimpleNamespace(entities={})
    devices = {}
    device_registry = SimpleNamespace(async_get=devices.get)
    modules["homeassistant.helpers.device_registry"].async_get = lambda hass: device_registry
    registry.async_get = registry.entities.get
    modules["homeassistant.helpers.entity_registry"].async_get = lambda hass: registry
    hass = SimpleNamespace(
        state="running",
        states=SimpleNamespace(
            get=states.get,
            async_all=lambda domains=None: [
                state
                for key, state in states.items()
                if domains is None or key.split(".")[0] in domains
            ],
        ),
    )
    imports = []
    listeners = {}
    pending = []
    unload_callbacks = []

    def listen(event_type, handler):
        listeners.setdefault(event_type, []).append(handler)

        def cancel():
            listeners[event_type].remove(handler)

        return cancel

    def call_later(hass, delay, handler):
        pending.append(handler)

        def cancel():
            if handler in pending:
                pending.remove(handler)

        return cancel

    modules["homeassistant.helpers.event"].async_call_later = call_later
    hass.bus = SimpleNamespace(async_listen=listen)
    hass.async_create_task = lambda coro: asyncio.create_task(coro)

    def update(entry, **changes):
        for key, value in changes.items():
            setattr(entry, key, value)

    async def create(domain, context, data):
        imports.append(deepcopy(data))
        child_id = f"native-{len(imports)}"
        options = {
            key: value for key, value in data.items() if key in {"filter", "mode", "entity_config"}
        }
        child = SimpleNamespace(
            entry_id=child_id,
            domain=domain,
            title=data["name"],
            options=options,
            data={key: value for key, value in data.items() if key not in options},
            runtime_data=SimpleNamespace(
                homekit=SimpleNamespace(
                    driver=SimpleNamespace(
                        state=SimpleNamespace(pincode=f"321-54-{len(imports):03d}".encode("ascii"))
                    )
                )
            ),
        )
        entries[child_id] = child
        return {"result": child}

    async def remove(child_id):
        entries.pop(child_id)
        return True

    manager = SimpleNamespace(
        async_get_entry=entries.get,
        async_entries=lambda domain=None: [
            e for e in entries.values() if domain is None or e.domain == domain
        ],
        async_update_entry=update,
        async_reload=AsyncMock(return_value=True),
        async_forward_entry_setups=AsyncMock(),
        async_remove=AsyncMock(side_effect=remove),
        flow=SimpleNamespace(async_init=AsyncMock(side_effect=create)),
    )
    hass.config_entries = manager
    package = "camera_bridge_test"
    spec = spec_from_file_location(
        package, INTEGRATION / "__init__.py", submodule_search_locations=[str(INTEGRATION)]
    )
    module = module_from_spec(spec)
    monkeypatch.setitem(sys.modules, package, module)
    spec.loader.exec_module(module)

    parent = SimpleNamespace(
        entry_id="parent",
        domain="homekit_child_bridge",
        title="HomeKit Camera",
        unique_id="domain:camera",
        async_on_unload=unload_callbacks.append,
        data={"group_type": "domain", "source": "camera", "pairing_code": "321-54-987"},
    )
    entries[parent.entry_id] = parent

    def entity(
        entity_id,
        source="ring",
        disabled=None,
        members=None,
        platform="ring",
        device_id=None,
        attributes=None,
    ):
        registry.entities[entity_id] = SimpleNamespace(
            entity_id=entity_id,
            domain=entity_id.split(".")[0],
            config_entry_id=source,
            disabled_by=disabled,
            platform=platform,
            device_id=device_id,
            capabilities=None,
            device_class=None,
            original_device_class=(attributes or {}).get("device_class"),
            supported_features=(attributes or {}).get("supported_features", 0),
            unit_of_measurement=(attributes or {}).get("unit_of_measurement"),
        )
        if disabled is None:
            states[entity_id] = SimpleNamespace(
                entity_id=entity_id,
                attributes={**({"entity_id": members} if members else {}), **(attributes or {})},
            )

    yield SimpleNamespace(
        module=module,
        hass=hass,
        parent=parent,
        entries=entries,
        states=states,
        registry=registry,
        devices=devices,
        entity=entity,
        imports=imports,
        listeners=listeners,
        pending=pending,
        unload_callbacks=unload_callbacks,
    )
    sys.modules.pop(f"{package}.const", None)
    sys.modules.pop(f"{package}.selection", None)
    sys.modules.pop(f"{package}.compatibility", None)
    sys.modules.pop(f"{package}.refresh", None)


@pytest.fixture
def flow(bridge, monkeypatch):
    """Supply HA form/result boundaries while exercising the real flow and schemas."""

    class ConfigFlow:
        def __init_subclass__(cls, domain=None):
            pass

        def __init__(self):
            self.hass = bridge.hass
            self.context = {}

        def async_show_form(self, **kwargs):
            return {"type": "form", **kwargs}

        def async_abort(self, **kwargs):
            return {"type": "abort", **kwargs}

        def async_create_entry(self, **kwargs):
            return {"type": "create_entry", **kwargs}

        async def async_set_unique_id(self, unique_id):
            self.unique_id = unique_id

        def _abort_if_unique_id_configured(self):
            assert not any(e.unique_id == self.unique_id for e in bridge.entries.values())

        def _get_reconfigure_entry(self):
            return bridge.parent

        def async_update_reload_and_abort(self, entry, data_updates):
            entry.data = {**entry.data, **data_updates}
            return {"type": "abort", "reason": "reconfigure_successful"}

    class SelectSelector:
        def __init__(self, config):
            self.config = config

        def __call__(self, value):
            values = [option["value"] for option in self.config["options"]]
            return (
                vol.Schema([vol.In(values)])(value)
                if self.config.get("multiple")
                else vol.In(values)(value)
            )

    class EntitySelector:
        def __init__(self, config):
            self.config = config

        def __call__(self, value):
            return vol.Schema([vol.In(self.config["include_entities"])])(value)

    config_entries = sys.modules["homeassistant.config_entries"]
    monkeypatch.setattr(config_entries, "ConfigFlow", ConfigFlow, raising=False)
    selector = ModuleType("homeassistant.helpers.selector")
    selector.SelectSelector = SelectSelector
    selector.EntitySelector = EntitySelector
    selector.SelectOptionDict = selector.SelectSelectorConfig = selector.EntitySelectorConfig = dict
    monkeypatch.setitem(sys.modules, selector.__name__, selector)
    spec = spec_from_file_location("camera_bridge_test.config_flow", INTEGRATION / "config_flow.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.HomeKitChildBridgeConfigFlow()
