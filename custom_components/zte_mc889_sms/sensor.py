"""Sensors: unread count and last received message."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from . import ZteConfigEntry
from .entity import ZteEntity


async def async_setup_entry(hass, entry: ZteConfigEntry, async_add_entities) -> None:
    c = entry.runtime_data
    async_add_entities([UnreadSensor(c, "unread"), LastMessageSensor(c, "last_message")])


class UnreadSensor(ZteEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:message-badge"

    @property
    def native_value(self):
        return self.coordinator.data.unread

    @property
    def extra_state_attributes(self):
        return {"total": self.coordinator.data.total}


class LastMessageSensor(ZteEntity, SensorEntity):
    _attr_icon = "mdi:message-text"

    @property
    def native_value(self):
        last = self.coordinator.data.last
        return (last["text"][:255] or None) if last else None

    @property
    def extra_state_attributes(self):
        last = self.coordinator.data.last
        if not last:
            return {}
        return {
            "number": last["number"],
            "date": last["date"],
            "message": last["text"],
            "unread": last["unread"],
        }
