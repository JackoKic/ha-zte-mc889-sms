"""Text inputs for sending an SMS straight from a dashboard."""
from __future__ import annotations

from homeassistant.components.text import TextEntity

from . import ZteConfigEntry
from .entity import ZteEntity


async def async_setup_entry(hass, entry: ZteConfigEntry, async_add_entities) -> None:
    c = entry.runtime_data
    async_add_entities([DraftText(c, "number"), DraftText(c, "message")])


class DraftText(ZteEntity, TextEntity):
    _attr_native_max = 255
    _attr_icon = "mdi:form-textbox"

    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._key = key

    @property
    def native_value(self) -> str:
        c = self.coordinator
        return c.draft_number if self._key == "number" else c.draft_text

    async def async_set_value(self, value: str) -> None:
        if self._key == "number":
            self.coordinator.draft_number = value
        else:
            self.coordinator.draft_text = value
        self.async_write_ha_state()
