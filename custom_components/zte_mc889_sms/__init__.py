"""ZTE MC889 SMS: send and receive SMS through the router's web API."""
from __future__ import annotations

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import ZteError, ZteMc889Api
from .const import DOMAIN
from .coordinator import ZteSmsCoordinator

PLATFORMS = [Platform.SENSOR, Platform.TEXT, Platform.BUTTON, Platform.EVENT]

type ZteConfigEntry = ConfigEntry[ZteSmsCoordinator]

SEND_SCHEMA = vol.Schema(
    {vol.Required("number"): cv.string, vol.Required("message"): cv.string}
)


async def async_setup_entry(hass: HomeAssistant, entry: ZteConfigEntry) -> bool:
    session = async_create_clientsession(
        hass, cookie_jar=aiohttp.CookieJar(unsafe=True)
    )
    api = ZteMc889Api(session, entry.data[CONF_HOST], entry.data[CONF_PASSWORD])
    coordinator = ZteSmsCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    if not hass.services.has_service(DOMAIN, "send_sms"):

        async def _send(call: ServiceCall) -> None:
            entries = hass.config_entries.async_loaded_entries(DOMAIN)
            if not entries:
                raise HomeAssistantError("ZTE MC889 SMS is not loaded")
            try:
                await entries[0].runtime_data.async_send(
                    call.data["number"], call.data["message"]
                )
            except ZteError as err:
                raise HomeAssistantError(str(err)) from err

        hass.services.async_register(DOMAIN, "send_sms", _send, schema=SEND_SCHEMA)

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: ZteConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ZteConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok and not hass.config_entries.async_loaded_entries(DOMAIN):
        hass.services.async_remove(DOMAIN, "send_sms")
    return ok
