"""Exercise managed entries with isolated HA API doubles, without a HAP server.

Native imports move filter/mode to options, matching Home Assistant's contract.
"""

from __future__ import annotations

import asyncio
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
        async_entries=lambda domain: [e for e in entries.values() if e.domain == domain],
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
        data={"group_type": "domain", "source": "camera", "pairing_code": "321-54-987"},
    )
    entries[parent.entry_id] = parent

    def entity(entity_id, source="ring", disabled=None, members=None, platform="ring"):
        registry.entities[entity_id] = SimpleNamespace(
            entity_id=entity_id,
            domain=entity_id.split(".")[0],
            config_entry_id=source,
            disabled_by=disabled,
            platform=platform,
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
        entity=entity,
        imports=imports,
    )
    sys.modules.pop(f"{package}.const", None)


def setup(bridge):
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))


def test_two_cameras_have_single_entity_accessories_and_empty_bridge(bridge):
    bridge.entity("camera.one")
    bridge.entity("camera.two")
    setup(bridge)
    accessories = bridge.parent.data["camera_accessories"]
    assert set(accessories) == {"camera.one", "camera.two"}
    for entity_id, metadata in accessories.items():
        child = bridge.entries[metadata["child_entry_id"]]
        assert child.options["mode"] == "accessory"
        assert child.options["filter"] == {"include_entities": [entity_id]}
        assert "pin_code" not in child.data
    configs = bridge.imports
    assert len({c["port"] for c in configs}) == 3
    assert configs[-1]["filter"] == {"include_entities": ["homekit_child_bridge.no_entities"]}


def test_reload_preserves_native_entries_ports_codes_and_camera_settings(bridge):
    bridge.entity("camera.one")
    setup(bridge)
    original = deepcopy(bridge.parent.data)
    camera = bridge.entries[original["camera_accessories"]["camera.one"]["child_entry_id"]]
    camera.options["entity_config"] = {"camera.one": {"video_codec": "copy"}}
    port = camera.data["port"]
    code = camera.runtime_data.homekit.driver.state.pincode
    setup(bridge)
    assert bridge.parent.data == original
    assert camera.data["port"] == port
    assert camera.runtime_data.homekit.driver.state.pincode == code
    assert camera.options["entity_config"] == {"camera.one": {"video_codec": "copy"}}
    assert len(bridge.imports) == 2
    bridge.hass.config_entries.async_reload.assert_not_awaited()


def test_migration_updates_options_preserves_bridge_and_copies_camera_tuning(bridge):
    bridge.entity("camera.ring_live_view")
    legacy = SimpleNamespace(
        entry_id="legacy",
        domain="homekit",
        title=bridge.parent.title,
        data={"name": bridge.parent.title, "port": 21063},
        options={
            "mode": "bridge",
            "filter": {"include_domains": ["camera"]},
            "entity_config": {
                "camera.ring_live_view": {"linked_doorbell_sensor": "binary_sensor.door"}
            },
        },
    )
    bridge.entries[legacy.entry_id] = legacy
    bridge.parent.data["child_entry_id"] = legacy.entry_id
    setup(bridge)
    assert bridge.parent.data["child_entry_id"] == "legacy"
    assert legacy.data["port"] == 21063
    assert legacy.options["filter"] == {"include_entities": ["homekit_child_bridge.no_entities"]}
    assert "filter" not in legacy.data
    assert bridge.imports[0]["entity_config"] == legacy.options["entity_config"]
    bridge.hass.config_entries.async_reload.assert_awaited_once_with("legacy")


def test_mixed_integration_keeps_other_entities_and_excludes_disabled_camera(bridge):
    bridge.parent.data.update(group_type="integration", source="ring")
    bridge.entity("camera.one")
    bridge.entity("camera.disabled", disabled="user")
    bridge.entity("light.door")
    bridge.entity("sensor.motion")
    bridge.entity("camera.unrelated", source="other")
    setup(bridge)
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.one"}
    child = bridge.entries[bridge.parent.data["child_entry_id"]]
    assert child.options["filter"] == {"include_entities": ["light.door", "sensor.motion"]}


def test_group_policy_applies_to_camera_accessories_and_other_domains(bridge):
    bridge.parent.data.update(group_type="integration", source="group", include_entity_groups=False)
    bridge.entity("camera.all", source="group", platform="group", members=["camera.one"])
    bridge.entity("camera.one", source="ring")
    setup(bridge)
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.one"}
    bridge.parent.data.update(group_type="domain", source="light")
    bridge.entity("light.all", platform="group", members=["light.one"])
    bridge.entity("light.one")
    config = bridge.module._homekit_config(bridge.hass, bridge.parent)
    assert config["filter"] == {"include_domains": ["light"], "exclude_entities": ["light.all"]}


def test_reconfigure_and_delete_remove_all_owned_entries(bridge):
    bridge.entity("camera.one")
    bridge.entity("camera.two")
    setup(bridge)
    stale = bridge.parent.data["camera_accessories"]["camera.two"]["child_entry_id"]
    bridge.registry.entities.pop("camera.two")
    bridge.states.pop("camera.two")
    setup(bridge)
    assert stale not in bridge.entries
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.one"}
    asyncio.run(bridge.module.async_remove_entry(bridge.hass, bridge.parent))
    assert set(bridge.entries) == {"parent"}


def test_temporarily_unavailable_camera_keeps_its_accessory(bridge):
    bridge.entity("camera.one")
    setup(bridge)
    original = deepcopy(bridge.parent.data)
    bridge.states.clear()
    setup(bridge)
    assert bridge.parent.data == original
    assert len(bridge.imports) == 2


def test_failed_import_retains_successes_for_retry(bridge):
    bridge.entity("camera.one")
    bridge.entity("camera.two")
    flow = bridge.hass.config_entries.flow.async_init
    create = flow.side_effect
    calls = 0

    async def fail_second(*args, **kwargs):
        nonlocal calls
        calls += 1
        return {"type": "abort"} if calls == 2 else await create(*args, **kwargs)

    flow.side_effect = fail_second
    assert not asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.one"}
    flow.side_effect = create
    setup(bridge)
    assert len(bridge.imports) == 3


def test_startup_does_not_prune_accessories_before_source_integrations_load(bridge):
    bridge.entity("camera.one")
    setup(bridge)
    bridge.hass.state = "starting"
    bridge.hass.bus = SimpleNamespace(async_listen_once=lambda *args: lambda: None)
    bridge.parent.async_on_unload = lambda callback: None
    bridge.registry.entities.clear()
    bridge.states.clear()
    setup(bridge)
    assert "camera.one" in bridge.parent.data["camera_accessories"]
    bridge.hass.config_entries.async_remove.assert_not_awaited()


def test_camera_pairing_sensors_match_native_codes_and_keep_stable_ids(bridge):
    bridge.entity("camera.one")
    setup(bridge)
    spec = spec_from_file_location("camera_bridge_test.sensor", INTEGRATION / "sensor.py")
    sensor = module_from_spec(spec)
    spec.loader.exec_module(sensor)
    entities = []
    asyncio.run(sensor.async_setup_entry(bridge.hass, bridge.parent, entities.extend))
    base, camera = entities
    assert base._attr_unique_id == "parent_pairing_code"
    assert camera._attr_unique_id == "parent_camera.one_pairing_code"
    camera.hass = base.hass = bridge.hass
    assert camera.native_value == "321-54-001"
    assert base.native_value == "321-54-002"
    assert camera.available
    child = bridge.entries[bridge.parent.data["camera_accessories"]["camera.one"]["child_entry_id"]]
    child.runtime_data.homekit.driver = None
    assert camera.native_value is None
    assert not camera.available
    assert camera._attr_translation_placeholders == {"camera": "camera.one"}
