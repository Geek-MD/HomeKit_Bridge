"""Semantic compatibility, selector enforcement, export safety, and live refresh."""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest
import voluptuous as vol


@pytest.fixture
def policy(bridge):
    return sys.modules["camera_bridge_test.compatibility"].has_homekit_equivalent


@pytest.mark.parametrize(
    "domain",
    [
        "light",
        "switch",
        "input_boolean",
        "camera",
        "lock",
        "climate",
        "fan",
        "humidifier",
        "valve",
        "water_heater",
        "alarm_control_panel",
        "person",
        "device_tracker",
    ],
)
def test_direct_accessories_preserve_the_source_function(policy, domain):
    assert policy(f"{domain}.example", {})


@pytest.mark.parametrize(
    "domain",
    [
        "event",
        "timer",
        "calendar",
        "schedule",
        "counter",
        "number",
        "input_number",
        "text",
        "input_text",
        "input_datetime",
        "weather",
        "update",
        "automation",
        "button",
        "input_button",
        "scene",
        "script",
        "select",
        "input_select",
        "remote",
        "vacuum",
        "lawn_mower",
        "group",
        "unknown_domain",
    ],
)
def test_generic_and_action_only_conversions_are_not_equivalents(policy, domain):
    assert not policy(f"{domain}.example", {"device_class": "motion", "supported_features": 255})


@pytest.mark.parametrize(
    "device_class",
    [
        "carbon_monoxide",
        "door",
        "garage_door",
        "moisture",
        "motion",
        "occupancy",
        "opening",
        "smoke",
        "window",
    ],
)
def test_binary_sensors_require_a_matching_native_sensor(policy, device_class):
    assert policy("binary_sensor.example", {"device_class": device_class})


@pytest.mark.parametrize(
    "device_class", [None, "problem", "connectivity", "battery", "running", "gas", "carbon_dioxide"]
)
def test_binary_fallbacks_do_not_turn_arbitrary_conditions_into_occupancy_or_co(
    policy, device_class
):
    assert not policy("binary_sensor.example", {"device_class": device_class})


@pytest.mark.parametrize(
    "device_class,unit",
    [
        ("temperature", "°C"),
        ("temperature", "°F"),
        ("temperature", None),
        (None, "°C"),
        ("humidity", "%"),
        ("illuminance", "lx"),
        ("carbon_monoxide", "ppm"),
        ("carbon_dioxide", "ppm"),
        ("pm10", "µg/m³"),
        ("pm25", "µg/m³"),
        ("nitrogen_dioxide", "µg/m³"),
        ("volatile_organic_compounds", "µg/m³"),
    ],
)
def test_numeric_sensors_use_real_measurements_and_compatible_units(policy, device_class, unit):
    assert policy("sensor.measurement", {"device_class": device_class, "unit_of_measurement": unit})


@pytest.mark.parametrize(
    "entity_id,device_class,unit",
    [
        ("sensor.co2_named_only", None, "ppm"),
        ("sensor.gas_named_only", None, None),
        ("sensor.counter", None, None),
        ("sensor.battery", "battery", "%"),
        ("sensor.energy", "energy", "kWh"),
        ("sensor.power", "power", "W"),
        ("sensor.timestamp", "timestamp", None),
        ("sensor.gas", "gas", "m³"),
        ("sensor.humidity", "humidity", None),
        ("sensor.temperature", "temperature", "K"),
        ("sensor.co2", "carbon_dioxide", "%"),
        ("sensor.pm25", "pm25", "mg/m³"),
        ("sensor.illuminance", "illuminance", "lm"),
        ("sensor.conflicting", "humidity", "°C"),
        ("sensor.gas_level", "carbon_monoxide", "ppm"),
        ("sensor.co2_label", "illuminance", "lx"),
    ],
)
def test_numeric_fallbacks_units_and_misleading_names_are_rejected(
    policy, entity_id, device_class, unit
):
    assert not policy(entity_id, {"device_class": device_class, "unit_of_measurement": unit})


@pytest.mark.parametrize("features", [1, 2, 4, 128, 135])
def test_covers_need_a_native_open_close_or_position_operation(policy, features):
    assert policy("cover.example", {"supported_features": features})


@pytest.mark.parametrize("features", [None, 0, 8, 16, "open"])
def test_uncontrollable_covers_are_not_shown(policy, features):
    assert not policy("cover.example", {"supported_features": features})


@pytest.mark.parametrize(
    "device_class,expected",
    [("tv", True), ("receiver", True), ("speaker", False), (None, False), ("projector", False)],
)
def test_media_players_require_tv_or_receiver_adapters(policy, device_class, expected):
    assert policy("media_player.example", {"device_class": device_class}) is expected


def test_source_lists_hide_unsupported_domains_and_integration_only_sources(bridge, flow):
    for domain in ("event", "schedule", "timer", "vacuum", "sensor"):
        bridge.entity(f"{domain}.unsupported", source="unsupported")
    bridge.entries["unsupported"] = SimpleNamespace(
        entry_id="unsupported", domain="test", title="Unsupported", unique_id=None
    )
    bridge.entries["mixed"] = SimpleNamespace(
        entry_id="mixed", domain="test", title="Mixed", unique_id=None
    )
    bridge.entity("light.one", source="mixed", device_id="valid-device")
    bridge.entity("script.action", source="mixed", device_id="invalid-device")
    options = dict(flow._source_options())
    assert set(options) == {"domain:light", "integration:mixed"}
    form = asyncio.run(
        flow.async_step_user({"source": "integration:mixed", "include_entity_groups": False})
    )
    fields = {str(key): value for key, value in form["data_schema"].schema.items()}
    assert fields["selected_entities"].config["include_entities"] == ["light.one"]
    assert [d["value"] for d in fields["selected_devices"].config["options"]] == ["valid-device"]
    rejected = asyncio.run(
        flow.async_step_export({"export_all": False, "selected_entities": ["script.action"]})
    )
    assert rejected["errors"] == {"base": "invalid_selection"}


def test_no_compatible_sources_aborts_with_actionable_reason(bridge, flow):
    bridge.entity("event.button", attributes={"device_class": "button"})
    assert asyncio.run(flow.async_step_user())["reason"] == "no_compatible_entities"


def test_reconfigure_removed_domain_does_not_default_to_an_invalid_source(bridge, flow):
    bridge.parent.data["source"] = "event"
    bridge.parent.unique_id = "domain:event"
    bridge.entity("event.button")
    bridge.entity("light.one")
    form = asyncio.run(flow.async_step_reconfigure())
    source = next(key for key in form["data_schema"].schema if str(key) == "source")
    assert source.default is vol.UNDEFINED
    assert form["data_schema"]({"source": "domain:light"})["source"] == "domain:light"


def test_export_all_and_explicit_choices_cannot_bypass_sensor_validation(bridge):
    bridge.parent.data.update(source="sensor")
    bridge.entity(
        "sensor.temperature",
        attributes={"device_class": "temperature", "unit_of_measurement": "°C"},
    )
    bridge.entity("sensor.power", attributes={"device_class": "power", "unit_of_measurement": "W"})
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["sensor.temperature"]
    }
    bridge.parent.data.update(export_all=False, selected_entities=["sensor.power"])
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["homekit_child_bridge.no_entities"]
    }


def test_registered_metadata_keeps_temporarily_missing_entities(bridge):
    bridge.parent.data.update(source="sensor")
    bridge.entity(
        "sensor.temperature",
        attributes={"device_class": "temperature", "unit_of_measurement": "°C"},
    )
    bridge.states.clear()
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["sensor.temperature"]
    }
    bridge.registry.entities["sensor.temperature"].device_class = "battery"
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["homekit_child_bridge.no_entities"]
    }


def test_source_can_disappear_between_steps_without_saving_an_empty_bridge(bridge, flow):
    bridge.entity(
        "sensor.temperature",
        attributes={"device_class": "temperature", "unit_of_measurement": "°C"},
    )
    first = asyncio.run(
        flow.async_step_user({"source": "domain:sensor", "include_entity_groups": False})
    )
    assert first["step_id"] == "export"
    bridge.states["sensor.temperature"].attributes.update(
        device_class="battery", unit_of_measurement="%"
    )
    assert (
        asyncio.run(flow.async_step_export({"export_all": True}))["reason"]
        == "no_compatible_entities"
    )
    assert not bridge.imports


def test_legacy_unsupported_source_is_emptied_without_replacing_native_bridge(bridge):
    bridge.parent.data.update(source="script")
    bridge.entity("script.action")
    child = SimpleNamespace(
        entry_id="legacy",
        domain="homekit",
        title=bridge.parent.title,
        data={"name": bridge.parent.title, "port": 21063},
        options={"filter": {"include_domains": ["script"]}, "mode": "bridge", "entity_config": {}},
    )
    bridge.entries["legacy"] = child
    bridge.parent.data["child_entry_id"] = "legacy"
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert bridge.parent.data["child_entry_id"] == "legacy"
    assert child.options["filter"] == {"include_entities": ["homekit_child_bridge.no_entities"]}
    assert child.data["port"] == 21063


def test_cameras_locks_and_tv_receivers_are_standalone_and_other_players_are_omitted(bridge):
    bridge.parent.data.update(group_type="integration", source="test")
    bridge.entity("camera.front", source="test")
    bridge.entity("lock.front", source="test")
    bridge.entity("media_player.tv", source="test", attributes={"device_class": "tv"})
    bridge.entity("media_player.receiver", source="test", attributes={"device_class": "receiver"})
    bridge.entity("media_player.speaker", source="test", attributes={"device_class": "speaker"})
    bridge.entity("light.hall", source="test")
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    accessories = bridge.parent.data["camera_accessories"]
    assert set(accessories) == {
        "camera.front",
        "lock.front",
        "media_player.tv",
        "media_player.receiver",
    }
    for entity_id, metadata in accessories.items():
        child = bridge.entries[metadata["child_entry_id"]]
        assert child.options["mode"] == "accessory"
        assert child.options["filter"] == {"include_entities": [entity_id]}
    bridge_id = bridge.parent.data["child_entry_id"]
    assert bridge.entries[bridge_id].options["filter"] == {"include_entities": ["light.hall"]}
    assert (
        len({child.data["port"] for child in bridge.entries.values() if child.domain == "homekit"})
        == 5
    )


def notify(bridge, event_type, **data):
    event = SimpleNamespace(event_type=event_type, data=data)
    for handler in list(bridge.listeners[event_type]):
        handler(event)


def test_new_valid_entities_debounce_one_reload_and_invalid_entities_do_not(bridge):
    bridge.parent.data["source"] = "sensor"
    attrs = {"device_class": "temperature", "unit_of_measurement": "°C"}
    bridge.entity("sensor.one", attributes=attrs)
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    bridge.entity("sensor.power", attributes={"device_class": "power", "unit_of_measurement": "W"})
    notify(bridge, "entity_registry_updated", entity_id="sensor.power")
    assert not bridge.pending
    bridge.entity("sensor.two", attributes=attrs)
    notify(bridge, "entity_registry_updated", entity_id="sensor.two")
    notify(bridge, "state_changed", old_state=None, new_state=bridge.states["sensor.two"])
    assert len(bridge.pending) == 1

    async def run_reload():
        bridge.pending.pop()(None)
        await asyncio.sleep(0)

    asyncio.run(run_reload())
    bridge.hass.config_entries.async_reload.assert_awaited_once_with("parent")


def test_reading_changes_do_not_reload_but_incompatible_metadata_does(bridge):
    bridge.parent.data["source"] = "binary_sensor"
    bridge.entity("binary_sensor.one", attributes={"device_class": "motion"})
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    old = SimpleNamespace(attributes={"device_class": "motion"}, state="off")
    new = bridge.states["binary_sensor.one"]
    notify(bridge, "state_changed", old_state=old, new_state=new)
    assert not bridge.pending
    new.attributes["device_class"] = "connectivity"
    notify(bridge, "state_changed", old_state=old, new_state=new)
    assert len(bridge.pending) == 1
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["homekit_child_bridge.no_entities"]
    }


def test_reverted_selection_and_unload_cancel_pending_refresh(bridge):
    bridge.parent.data["source"] = "light"
    bridge.entity("light.one")
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    bridge.entity("light.two")
    notify(bridge, "entity_registry_updated", entity_id="light.two")
    assert len(bridge.pending) == 1
    bridge.states.pop("light.two")
    bridge.registry.entities.pop("light.two")
    notify(bridge, "entity_registry_updated", entity_id="light.two")
    assert not bridge.pending
    bridge.entity("light.three")
    notify(bridge, "entity_registry_updated", entity_id="light.three")
    assert len(bridge.pending) == 1
    for cancel in bridge.unload_callbacks:
        cancel()
    assert not bridge.pending
    assert not any(bridge.listeners.values())


def test_presence_is_not_published_as_a_different_binary_sensor(policy):
    assert policy("person.resident", {"device_class": "occupancy"})
    assert not policy("device_tracker.phone", {"device_class": "motion"})


def test_entities_added_while_native_import_yields_are_not_missed(bridge):
    bridge.parent.data["source"] = "light"
    bridge.entity("light.one")
    create = bridge.hass.config_entries.flow.async_init.side_effect

    async def create_with_late_entity(*args, **kwargs):
        result = await create(*args, **kwargs)
        bridge.entity("light.late")
        return result

    bridge.hass.config_entries.flow.async_init.side_effect = create_with_late_entity
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert bridge.imports[0]["filter"] == {"include_entities": ["light.one"]}
    assert len(bridge.pending) == 1


def test_accessory_pairing_sensor_uses_generic_translation_without_changing_camera_ids(bridge):
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path

    bridge.parent.data["source"] = "lock"
    bridge.entity("lock.front")
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    path = Path(__file__).parents[1] / "custom_components/homekit_child_bridge/sensor.py"
    spec = spec_from_file_location("camera_bridge_test.sensor", path)
    sensor_module = module_from_spec(spec)
    spec.loader.exec_module(sensor_module)
    entities = []
    asyncio.run(sensor_module.async_setup_entry(bridge.hass, bridge.parent, entities.extend))
    base, lock = entities
    lock.hass = bridge.hass
    assert base._attr_unique_id == "parent_pairing_code"
    assert lock._attr_unique_id == "parent_lock.front_pairing_code"
    assert lock._attr_translation_key == "accessory_pairing_code"
    assert lock._attr_translation_placeholders == {"accessory": "lock.front"}
    assert lock.native_value == "321-54-001"
