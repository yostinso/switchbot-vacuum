"""Optional repair that disables room sensors created by earlier versions."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.switchbot_vacuum import async_migrate_entry, repairs
from custom_components.switchbot_vacuum.const import DOMAIN


def reg(unique_id, *, disabled_by=None, domain="sensor", platform=DOMAIN, name=None):
    return SimpleNamespace(entity_id=f"{domain}.{unique_id}", unique_id=unique_id,
                           domain=domain, platform=platform, disabled_by=disabled_by,
                           original_name=name)


ENTRIES = [
    reg("FAKEDEVICE_room_room1", name="Kitchen"),
    reg("FAKEDEVICE_room_room2", name="Bathroom"),
    reg("FAKEDEVICE_room_room3", disabled_by=er.RegistryEntryDisabler.USER, name="Bathroom"),
    reg("FAKEDEVICE_battery"),
    reg("FAKEDEVICE_room_x", domain="binary_sensor"),
    reg("FAKEDEVICE_room_y", platform="other"),
]


def config_entry(version=1, minor_version=1):
    return SimpleNamespace(entry_id="e", title="Robovac", version=version,
                           minor_version=minor_version, data={"device_mac": "FAKEDEVICE"})


@pytest.fixture
def registry():
    registry = MagicMock()
    with (
        patch.object(repairs.er, "async_get", return_value=registry),
        patch.object(repairs.er, "async_entries_for_config_entry", return_value=ENTRIES),
    ):
        yield registry


async def test_upgrade_offers_repair_for_enabled_room_sensors(registry):
    hass, entry = MagicMock(), config_entry()
    with patch.object(repairs.ir, "async_create_issue") as create_issue:
        assert await async_migrate_entry(hass, entry)
    create_issue.assert_called_once()
    args, kwargs = create_issue.call_args
    assert args[1:] == (DOMAIN, "hide_room_sensors_e")
    assert kwargs["is_fixable"] and kwargs["is_persistent"]
    assert kwargs["severity"] is ir.IssueSeverity.WARNING
    assert kwargs["data"] == {"entry_id": "e"}
    assert kwargs["translation_placeholders"] == {"name": "Robovac", "count": "2"}
    hass.config_entries.async_update_entry.assert_called_once_with(entry, minor_version=2)


async def test_upgrade_without_enabled_room_sensors_raises_nothing():
    hass, entry = MagicMock(), config_entry()
    with (
        patch.object(repairs.er, "async_get"),
        patch.object(repairs.er, "async_entries_for_config_entry", return_value=ENTRIES[2:]),
        patch.object(repairs.ir, "async_create_issue") as create_issue,
    ):
        assert await async_migrate_entry(hass, entry)
    create_issue.assert_not_called()
    hass.config_entries.async_update_entry.assert_called_once_with(entry, minor_version=2)


@pytest.mark.parametrize(("version", "minor", "result"), [(1, 2, True), (2, 1, False)])
async def test_current_or_newer_entries_are_left_alone(registry, version, minor, result):
    hass = MagicMock()
    with patch.object(repairs.ir, "async_create_issue") as create_issue:
        assert await async_migrate_entry(hass, config_entry(version, minor)) is result
    create_issue.assert_not_called()
    hass.config_entries.async_update_entry.assert_not_called()


def flow_for(entry, entry_id="e"):
    flow = repairs.HideRoomSensorsFlow(entry_id)
    flow.hass = MagicMock()
    flow.hass.config_entries.async_get_entry.return_value = entry
    flow.handler, flow.issue_id, flow.flow_id = DOMAIN, "hide_room_sensors_e", "f"
    return flow


async def test_fix_flow_creation():
    flow = await repairs.async_create_fix_flow(MagicMock(), "hide_room_sensors_e",
                                               {"entry_id": "e"})
    assert isinstance(flow, repairs.HideRoomSensorsFlow)
    assert flow.entry_id == "e"


async def test_confirm_form_disables_nothing(registry):
    flow = flow_for(config_entry())
    with patch("homeassistant.components.repairs.issue_handler.ir.async_get"):
        result = await flow.async_step_init()
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "confirm")
    registry.async_update_entity.assert_not_called()


async def test_confirming_disables_only_enabled_room_sensors(registry):
    flow = flow_for(config_entry())
    result = await flow.async_step_confirm({})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [c.args[0] for c in registry.async_update_entity.call_args_list] == [
        "sensor.FAKEDEVICE_room_room1", "sensor.FAKEDEVICE_room_room2",
    ]
    for call in registry.async_update_entity.call_args_list:
        assert call.kwargs == {"disabled_by": er.RegistryEntryDisabler.USER}


async def test_confirming_after_entry_removal_is_harmless(registry):
    flow = flow_for(None, "gone")
    result = await flow.async_step_confirm({})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    registry.async_update_entity.assert_not_called()


async def test_removing_entry_deletes_issue_and_stored_map():
    import custom_components.switchbot_vacuum as integration

    hass = MagicMock()
    store = MagicMock(async_remove=AsyncMock())
    with (
        patch.object(repairs.ir, "async_delete_issue") as delete_issue,
        patch.object(integration, "k10_map_store", return_value=store) as map_store,
    ):
        await integration.async_remove_entry(hass, config_entry())
    assert [c.args for c in delete_issue.call_args_list] == [
        (hass, DOMAIN, "hide_room_sensors_e"), (hass, DOMAIN, "stale_room_sensors_e"),
    ]
    map_store.assert_called_once_with(hass, "e")
    store.async_remove.assert_awaited_once()


# Room sensors for rooms that are no longer on the vacuum's current map.


def test_stale_room_sensors_raise_a_repair(registry):
    hass = MagicMock()
    with patch.object(repairs.ir, "async_create_issue") as create_issue:
        repairs.async_check_stale_room_sensors(hass, config_entry(), {"room1": "Kitchen"})
    args, kwargs = create_issue.call_args
    assert args[1:] == (DOMAIN, "stale_room_sensors_e")
    assert kwargs["is_fixable"] and not kwargs["is_persistent"]
    assert kwargs["data"] == {"entry_id": "e"}
    assert kwargs["translation_key"] == "stale_room_sensors"
    # Enabled or not, both leftover sensors count; their names are listed once.
    assert kwargs["translation_placeholders"] == {
        "name": "Robovac", "count": "2", "rooms": "Bathroom",
    }


def test_no_stale_room_sensors_clears_the_repair(registry):
    hass = MagicMock()
    rooms = {"room1": "Kitchen", "room2": "Bathroom", "room3": "Bathroom"}
    with (
        patch.object(repairs.ir, "async_create_issue") as create_issue,
        patch.object(repairs.ir, "async_delete_issue") as delete_issue,
    ):
        repairs.async_check_stale_room_sensors(hass, config_entry(), rooms)
    create_issue.assert_not_called()
    delete_issue.assert_called_once_with(hass, DOMAIN, "stale_room_sensors_e")


def test_map_without_rooms_leaves_room_sensors_alone(registry):
    with (
        patch.object(repairs.ir, "async_create_issue") as create_issue,
        patch.object(repairs.ir, "async_delete_issue") as delete_issue,
    ):
        repairs.async_check_stale_room_sensors(MagicMock(), config_entry(), {})
    create_issue.assert_not_called()
    delete_issue.assert_not_called()


async def test_stale_fix_flow_creation():
    flow = await repairs.async_create_fix_flow(MagicMock(), "stale_room_sensors_e",
                                               {"entry_id": "e"})
    assert isinstance(flow, repairs.RemoveStaleRoomSensorsFlow)
    assert flow.entry_id == "e"


def stale_flow_for(coordinator):
    flow = repairs.RemoveStaleRoomSensorsFlow("e")
    flow.hass = MagicMock()
    flow.hass.config_entries.async_get_entry.return_value = config_entry()
    flow.hass.data = {DOMAIN: {"e": coordinator}} if coordinator else {}
    flow.handler, flow.issue_id, flow.flow_id = DOMAIN, "stale_room_sensors_e", "f"
    return flow


async def test_confirming_removes_room_sensors_not_on_the_current_map(registry):
    # The vacuum's rooms are read again on confirm: room2 is back on the map.
    coordinator = SimpleNamespace(rooms_confirmed=True,
                                  rooms={"room1": "Kitchen", "room2": "Bathroom"})
    result = await stale_flow_for(coordinator).async_step_confirm({})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [c.args for c in registry.async_remove.call_args_list] == [
        ("sensor.FAKEDEVICE_room_room3",),
    ]


@pytest.mark.parametrize("coordinator", [
    None,
    SimpleNamespace(rooms_confirmed=False, rooms={"room1": "Kitchen"}),
    SimpleNamespace(rooms_confirmed=True, rooms={}),
])
async def test_confirming_without_known_rooms_removes_nothing(registry, coordinator):
    result = await stale_flow_for(coordinator).async_step_confirm({})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    registry.async_remove.assert_not_called()


async def test_unloading_entry_clears_stale_room_sensor_repair():
    import custom_components.switchbot_vacuum as integration

    hass = MagicMock()
    coordinator = MagicMock(async_stop_maps=AsyncMock())
    hass.data = {DOMAIN: {"e": coordinator}}
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    with patch.object(repairs.ir, "async_delete_issue") as delete_issue:
        assert await integration.async_unload_entry(hass, config_entry())
    delete_issue.assert_called_once_with(hass, DOMAIN, "stale_room_sensors_e")
