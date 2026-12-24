"""Isolated Home Assistant API doubles for config entries and registries."""

from __future__ import annotations

import sys
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock

import pytest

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
        data={"group_type": "domain", "source": "camera", "pairing_code": "321-54-987"},
    )
    entries[parent.entry_id] = parent

    def entity(
        entity_id, source="ring", disabled=None, members=None, platform="ring", device_id=None
    ):
        registry.entities[entity_id] = SimpleNamespace(
            entity_id=entity_id,
            domain=entity_id.split(".")[0],
            config_entry_id=source,
            disabled_by=disabled,
            platform=platform,
            device_id=device_id,
        )
        if disabled is None:
            states[entity_id] = SimpleNamespace(
                entity_id=entity_id,
                attributes={"entity_id": members} if members else {},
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
    )
    sys.modules.pop(f"{package}.const", None)
    sys.modules.pop(f"{package}.selection", None)
