"""Event entity: fires for every newly received SMS (use as automation trigger)."""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from . import ZteConfigEntry
from .entity import ZteEntity


async def async_setup_entry(hass, entry: ZteConfigEntry, async_add_entities) -> None:
    async_add_entities([SmsReceivedEvent(entry.runtime_data, "received")])


class SmsReceivedEvent(ZteEntity, EventEntity):
    _attr_event_types = ["received"]
    _attr_icon = "mdi:message-arrow-left"

    @callback
    def _handle_coordinator_update(self) -> None:
        for m in self.coordinator.data.new:
            self._trigger_event(
                "received",
                {"number": m["number"], "message": m["text"], "date": m["date"]},
            )
        super()._handle_coordinator_update()
