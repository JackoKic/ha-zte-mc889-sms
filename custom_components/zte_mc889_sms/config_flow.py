"""Config flow (GUI setup)."""
from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .api import ZteAuthError, ZteBusyError, ZteError, ZteMc889Api
from .const import CONF_MARK_READ, DOMAIN


class ZteConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _validate(self, host: str, password: str) -> str | None:
        session = async_create_clientsession(
            self.hass, cookie_jar=aiohttp.CookieJar(unsafe=True)
        )
        try:
            await ZteMc889Api(session, host, password).validate()
        except ZteAuthError:
            return "invalid_auth"
        except ZteBusyError:
            return "busy"
        except ZteError:
            return "cannot_connect"
        except Exception:  # noqa: BLE001
            return "unknown"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_HOST])
            self._abort_if_unique_id_configured()
            err = await self._validate(user_input[CONF_HOST], user_input[CONF_PASSWORD])
            if err is None:
                return self.async_create_entry(
                    title=f"ZTE MC889 ({user_input[CONF_HOST]})", data=user_input
                )
            errors["base"] = err
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default="192.168.0.1"): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_MARK_READ, default=False): bool,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            err = await self._validate(entry.data[CONF_HOST], user_input[CONF_PASSWORD])
            if err is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            errors["base"] = err
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            errors=errors,
        )
