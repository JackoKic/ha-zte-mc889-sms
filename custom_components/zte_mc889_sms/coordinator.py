"""Coordinator: polls the router for SMS."""
from __future__ import annotations

import logging
from datetime import timedelta
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ZteAuthError, ZteError, ZteMc889Api
from .const import CONF_MARK_READ, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


@dataclass
class SmsData:
    unread: int = 0
    total: int = 0
    last: dict[str, Any] | None = None
    new: list[dict[str, Any]] = field(default_factory=list)


class ZteSmsCoordinator(DataUpdateCoordinator[SmsData]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: ZteMc889Api) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=int(
                    entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL.total_seconds()
                    )
                )
            ),
        )
        self.api = api
        self._seen: set[str] | None = None
        # drafts edited from the dashboard (text entities)
        self.draft_number = ""
        self.draft_text = ""

    async def _async_update_data(self) -> SmsData:
        mark = self.config_entry.data.get(CONF_MARK_READ, False)
        try:
            async with self.api.session():
                msgs = await self.api.fetch_sms()
                if mark:
                    await self.api.mark_read([m["id"] for m in msgs if m["unread"]])
        except ZteAuthError as err:
            raise ConfigEntryAuthFailed from err
        except ZteError as err:
            raise UpdateFailed(str(err)) from err

        ids = {m["id"] for m in msgs}
        if self._seen is None:
            new: list[dict[str, Any]] = []  # don't fire events for old messages
        else:
            new = [m for m in reversed(msgs) if m["id"] not in self._seen]
        self._seen = ids

        return SmsData(
            unread=sum(1 for m in msgs if m["unread"]),
            total=len(msgs),
            last=msgs[0] if msgs else None,
            new=new,
        )

    async def async_send(self, number: str, text: str) -> None:
        await self.api.send(number, text)
