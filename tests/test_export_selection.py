"""Test the two-step flow and the resulting HomeKit filters without a HAP server."""

from __future__ import annotations

import asyncio
import sys
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import voluptuous as vol

INTEGRATION = Path(__file__).parents[1] / "custom_components" / "homekit_child_bridge"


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


def choose_source(flow, source="domain:light", include_groups=False, reconfigure=False):
    method = flow.async_step_reconfigure if reconfigure else flow.async_step_user
    return asyncio.run(method({"source": source, "include_entity_groups": include_groups}))


def submit(flow, **values):
    return asyncio.run(flow.async_step_export(values))


def schema_defaults(form):
    return {str(key): key.default() for key in form["data_schema"].schema}


def test_initial_forms_render_and_validate_the_source(bridge, flow):
    bridge.entity("camera.one")
    user = asyncio.run(flow.async_step_user())
    assert user["step_id"] == "user"
    assert user["data_schema"]({"source": "domain:camera"}) == {
        "source": "domain:camera",
        "include_entity_groups": False,
    }
    reconfigure = asyncio.run(flow.async_step_reconfigure())
    assert reconfigure["step_id"] == "reconfigure"
    assert reconfigure["data_schema"]({}) == {
        "source": "domain:camera",
        "include_entity_groups": True,
    }


def test_new_flow_requires_second_step_and_saves_both_selection_types(bridge, flow):
    bridge.entity("light.one", device_id="device-1")
    bridge.entity("light.two", device_id="device-2")
    bridge.devices["device-1"] = SimpleNamespace(name_by_user="Hall", name="Lamp")
    before = deepcopy(bridge.parent.data)
    form = choose_source(flow)
    assert form["step_id"] == "export"
    assert bridge.parent.data == before
    assert not bridge.imports
    assert schema_defaults(form) == {
        "export_all": True,
        "selected_devices": [],
        "selected_entities": [],
    }
    validated = form["data_schema"](
        {
            "export_all": False,
            "selected_devices": ["device-1"],
            "selected_entities": ["light.two"],
        }
    )
    result = submit(flow, **validated)
    assert result["type"] == "create_entry"
    assert result["data"]["export_all"] is False
    assert result["data"]["selected_devices"] == ["device-1"]
    assert result["data"]["selected_entities"] == ["light.two"]
    assert result["data"]["group_type"] == "domain"
    assert result["data"]["source"] == "light"
    assert result["title"] == "HomeKit · Domain · Light"


def test_empty_subset_and_out_of_source_values_are_rejected(bridge, flow):
    bridge.entity("light.one", device_id="lamp")
    bridge.entity("sensor.battery", device_id="lamp")
    bridge.entity("camera.other", device_id="camera")
    choose_source(flow)
    assert submit(flow, export_all=False)["errors"] == {"base": "empty_selection"}
    assert submit(flow, export_all=False, selected_entities=["sensor.battery"])["errors"] == {
        "base": "invalid_selection"
    }
    assert submit(flow, export_all=False, selected_devices=["camera"])["errors"] == {
        "base": "invalid_selection"
    }
    assert submit(flow, export_all=True)["type"] == "create_entry"
    assert not bridge.imports


def test_reconfigure_defaults_and_cancel_preserve_existing_configuration(bridge, flow):
    bridge.parent.data.update(
        group_type="domain",
        source="light",
        child_entry_id="existing",
        export_all=False,
        selected_entities=["light.one"],
        selected_devices=["lamp"],
    )
    bridge.parent.unique_id = "domain:light"
    bridge.entity("light.one", device_id="lamp")
    before = deepcopy(vars(bridge.parent))
    form = choose_source(flow, reconfigure=True)
    assert schema_defaults(form) == {
        "export_all": False,
        "selected_devices": ["lamp"],
        "selected_entities": ["light.one"],
    }
    assert vars(bridge.parent) == before
    result = submit(flow, export_all=False, selected_entities=["light.one"])
    assert result["reason"] == "reconfigure_successful"
    assert bridge.parent.data["child_entry_id"] == "existing"
    assert bridge.parent.data["selected_devices"] == []
    assert bridge.parent.data["pairing_code"] == before["data"]["pairing_code"]


def test_legacy_reconfigure_defaults_to_all_and_changed_source_clears_defaults(bridge, flow):
    bridge.entity("camera.one")
    form = choose_source(flow, source="domain:camera", reconfigure=True)
    assert schema_defaults(form)["export_all"] is True
    bridge.parent.data.update(export_all=False, selected_entities=["camera.one"])
    bridge.entity("light.one")
    form = choose_source(flow, reconfigure=True)
    assert schema_defaults(form) == {
        "export_all": True,
        "selected_devices": [],
        "selected_entities": [],
    }


def test_duplicate_and_missing_sources_are_rejected_before_second_step(bridge, flow):
    bridge.entity("camera.one")
    assert choose_source(flow, source="domain:camera")["reason"] == "already_configured"
    assert choose_source(flow, source="domain:unknown")["reason"] == "invalid_source"


def test_second_step_applies_to_integrations_and_group_policy(bridge, flow):
    bridge.entries["ring"] = SimpleNamespace(
        entry_id="ring",
        domain="ring",
        title="Ring",
        unique_id=None,
    )
    bridge.entity("camera.one", device_id="ring-device")
    bridge.entity("light.group", platform="group", members=["light.one"], device_id="group-device")
    bridge.entity("light.one", device_id="ring-device")
    form = choose_source(flow, source="integration:ring")
    entity_field = next(
        value
        for key, value in form["data_schema"].schema.items()
        if str(key) == "selected_entities"
    )
    assert entity_field.config["include_entities"] == ["camera.one", "light.one"]
    result = submit(flow, export_all=False, selected_devices=["ring-device"])
    assert result["data"]["group_type"] == "integration"
    assert result["data"]["source"] == "ring"


def test_domain_subset_unions_devices_and_entities_without_other_domains(bridge):
    bridge.parent.data.update(
        source="light",
        export_all=False,
        selected_devices=["lamp"],
        selected_entities=["light.extra"],
    )
    bridge.entity("light.one", device_id="lamp")
    bridge.entity("light.two", device_id="lamp")
    bridge.entity("sensor.battery", device_id="lamp")
    bridge.entity("light.extra", device_id="other")
    bridge.entity("light.omitted", device_id="another")
    config = bridge.module._homekit_config(bridge.hass, bridge.parent)
    assert config["filter"] == {"include_entities": ["light.extra", "light.one", "light.two"]}
    bridge.entity("light.new", device_id="lamp")
    bridge.entity("light.new_unselected", device_id="another")
    config = bridge.module._homekit_config(bridge.hass, bridge.parent)
    assert config["filter"]["include_entities"] == [
        "light.extra",
        "light.new",
        "light.one",
        "light.two",
    ]


def test_all_preserves_domain_filter_and_missing_subset_never_exports_everything(bridge):
    bridge.parent.data.update(source="light")
    bridge.entity("light.one")
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_domains": ["light"]
    }
    bridge.parent.data.update(export_all=False, selected_entities=["light.deleted"])
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["homekit_child_bridge.no_entities"]
    }


def test_subset_reconfiguration_updates_existing_native_bridge_options(bridge):
    bridge.parent.data.update(source="light")
    bridge.entity("light.one")
    bridge.entity("light.two")
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    bridge_id = bridge.parent.data["child_entry_id"]
    port = bridge.entries[bridge_id].data["port"]
    bridge.parent.data.update(export_all=False, selected_entities=["light.two"])
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert bridge.parent.data["child_entry_id"] == bridge_id
    assert bridge.entries[bridge_id].data["port"] == port
    assert bridge.entries[bridge_id].options["filter"] == {"include_entities": ["light.two"]}
    bridge.hass.config_entries.async_reload.assert_awaited_once_with(bridge_id)


def test_camera_subset_creates_only_selected_accessories_and_cleans_removed_ones(bridge):
    bridge.parent.data.update(export_all=False, selected_entities=["camera.one"])
    bridge.entity("camera.one")
    bridge.entity("camera.two")
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.one"}
    old_id = bridge.parent.data["camera_accessories"]["camera.one"]["child_entry_id"]
    bridge.parent.data["selected_entities"] = ["camera.two"]
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.two"}
    assert old_id not in bridge.entries


def test_device_selection_cannot_escape_an_integration_source(bridge):
    bridge.parent.data.update(
        group_type="integration",
        source="ring",
        export_all=False,
        selected_devices=["shared-device"],
    )
    bridge.entity("camera.one", source="ring", device_id="shared-device")
    bridge.entity("light.unrelated", source="other", device_id="shared-device")
    bridge.entity("camera.disabled", source="ring", device_id="shared-device", disabled="user")
    assert asyncio.run(bridge.module.async_setup_entry(bridge.hass, bridge.parent))
    assert set(bridge.parent.data["camera_accessories"]) == {"camera.one"}
    child = bridge.entries[bridge.parent.data["child_entry_id"]]
    assert child.options["filter"] == {"include_entities": ["homekit_child_bridge.no_entities"]}


def test_unregistered_entities_can_be_selected_without_a_device(bridge, flow):
    bridge.states["light.yaml_lamp"] = SimpleNamespace(entity_id="light.yaml_lamp", attributes={})
    form = choose_source(flow)
    validated = form["data_schema"](
        {
            "export_all": False,
            "selected_entities": ["light.yaml_lamp"],
        }
    )
    result = submit(flow, **validated)
    bridge.parent.data.update(result["data"])
    assert bridge.module._homekit_config(bridge.hass, bridge.parent)["filter"] == {
        "include_entities": ["light.yaml_lamp"]
    }


def test_group_members_do_not_reintroduce_disabled_entities(bridge, flow):
    bridge.entries["group-source"] = SimpleNamespace(
        entry_id="group-source",
        domain="group",
        title="Lights",
        unique_id=None,
    )
    bridge.entity(
        "light.group",
        source="group-source",
        platform="group",
        members=["light.enabled", "light.disabled"],
    )
    bridge.entity("light.enabled", device_id="lamp")
    bridge.entity("light.disabled", device_id="lamp", disabled="user")
    form = choose_source(flow, source="integration:group-source")
    field = next(
        value
        for key, value in form["data_schema"].schema.items()
        if str(key) == "selected_entities"
    )
    assert field.config["include_entities"] == ["light.enabled"]
