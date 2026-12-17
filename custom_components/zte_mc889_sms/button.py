"""Button: sends the SMS composed in the two text entities."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError

from . import ZteConfigEntry
from .api import ZteError
from .entity import ZteEntity


async def async_setup_entry(hass, entry: ZteConfigEntry, async_add_entities) -> None:
    async_add_entities([SendButton(entry.runtime_data, "send")])


class SendButton(ZteEntity, ButtonEntity):
    _attr_icon = "mdi:send"

    async def async_press(self) -> None:
        c = self.coordinator
        if not c.draft_number or not c.draft_text:
            raise HomeAssistantError("Wpisz numer i treść SMS-a / Fill in number and message")
        try:
            await c.async_send(c.draft_number, c.draft_text)
        except ZteError as err:
            raise HomeAssistantError(str(err)) from err
