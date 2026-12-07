"""Repairs for room sensors: hide ones from earlier versions, remove ones for gone rooms."""

from __future__ import annotations

from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow, RepairsFlowResult
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .const import CONF_DEVICE_MAC, DOMAIN

ISSUE_HIDE_ROOM_SENSORS = "hide_room_sensors"
ISSUE_STALE_ROOM_SENSORS = "stale_room_sensors"


def _issue_id(entry: ConfigEntry) -> str:
    return f"{ISSUE_HIDE_ROOM_SENSORS}_{entry.entry_id}"


def _stale_issue_id(entry: ConfigEntry) -> str:
    return f"{ISSUE_STALE_ROOM_SENSORS}_{entry.entry_id}"


@callback
def _room_sensors(hass: HomeAssistant, entry: ConfigEntry) -> list[tuple[str, er.RegistryEntry]]:
    """This entry's room sensors, with the room ID each one is for."""
    prefix = f"{entry.data.get(CONF_DEVICE_MAC)}_room_"
    return [
        (entity.unique_id[len(prefix):], entity)
        for entity in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if entity.platform == DOMAIN
        and entity.domain == "sensor"
        and entity.unique_id.startswith(prefix)
    ]


@callback
def _enabled_room_sensors(hass: HomeAssistant, entry: ConfigEntry) -> list[er.RegistryEntry]:
    return [entity for _, entity in _room_sensors(hass, entry) if entity.disabled_by is None]


@callback
def _stale_room_sensors(
    hass: HomeAssistant, entry: ConfigEntry, rooms: dict[str, str]
) -> list[er.RegistryEntry]:
    return [entity for room_id, entity in _room_sensors(hass, entry) if room_id not in rooms]


@callback
def async_offer_to_hide_room_sensors(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Raise a dismissible repair if this entry has enabled room sensors."""
    if sensors := _enabled_room_sensors(hass, entry):
        ir.async_create_issue(
            hass,
            DOMAIN,
            _issue_id(entry),
            data={"entry_id": entry.entry_id},
            is_fixable=True,
            is_persistent=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_HIDE_ROOM_SENSORS,
            translation_placeholders={"name": entry.title, "count": str(len(sensors))},
        )


@callback
def async_check_stale_room_sensors(
    hass: HomeAssistant, entry: ConfigEntry, rooms: dict[str, str]
) -> None:
    """Offer to remove room sensors for rooms that are not on the vacuum's current map.

    ``rooms`` must come from the vacuum, not a cache. A map without rooms yet
    (or a lost map) is not a reason to drop sensors: those rooms may come back.
    """
    if not rooms:
        return
    if stale := _stale_room_sensors(hass, entry, rooms):
        names = sorted({entity.original_name or entity.entity_id for entity in stale})
        ir.async_create_issue(
            hass,
            DOMAIN,
            _stale_issue_id(entry),
            data={"entry_id": entry.entry_id},
            is_fixable=True,
            # Checked again after every room refresh, so not kept across restarts.
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_STALE_ROOM_SENSORS,
            translation_placeholders={
                "name": entry.title, "count": str(len(stale)), "rooms": ", ".join(names),
            },
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, _stale_issue_id(entry))


@callback
def async_remove_room_sensors_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))
    async_remove_stale_room_sensors_issue(hass, entry)


@callback
def async_remove_stale_room_sensors_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, _stale_issue_id(entry))


class HideRoomSensorsFlow(ConfirmRepairFlow):
    """Disable the entry's enabled room sensors when the user confirms."""

    def __init__(self, entry_id: str) -> None:
        self.entry_id = entry_id

    async def async_step_confirm(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        if user_input is not None and (
            entry := self.hass.config_entries.async_get_entry(self.entry_id)
        ):
            registry = er.async_get(self.hass)
            for entity in _enabled_room_sensors(self.hass, entry):
                registry.async_update_entity(
                    entity.entity_id, disabled_by=er.RegistryEntryDisabler.USER
                )
        return await super().async_step_confirm(user_input)


class RemoveStaleRoomSensorsFlow(ConfirmRepairFlow):
    """Remove room sensors for rooms that are not on the current map when confirmed."""

    def __init__(self, entry_id: str) -> None:
        self.entry_id = entry_id

    async def async_step_confirm(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        if user_input is not None and (
            entry := self.hass.config_entries.async_get_entry(self.entry_id)
        ):
            # Compare with the rooms the vacuum reports now, which may have changed
            # since the issue was raised; do nothing until they are known.
            coordinator = self.hass.data.get(DOMAIN, {}).get(self.entry_id)
            if coordinator is not None and coordinator.rooms_confirmed and coordinator.rooms:
                registry = er.async_get(self.hass)
                for entity in _stale_room_sensors(self.hass, entry, coordinator.rooms):
                    registry.async_remove(entity.entity_id)
        return await super().async_step_confirm(user_input)


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, str | int | float | None] | None
) -> RepairsFlow:
    entry_id = str((data or {})["entry_id"])
    if issue_id.startswith(f"{ISSUE_STALE_ROOM_SENSORS}_"):
        return RemoveStaleRoomSensorsFlow(entry_id)
    return HideRoomSensorsFlow(entry_id)
