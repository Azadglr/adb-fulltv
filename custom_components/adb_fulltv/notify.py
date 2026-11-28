from __future__ import annotations

import asyncio
from html import escape

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .entity_names import entity_name


async def async_setup_entry(hass, entry, async_add_entities):
    client = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ADBFullTVNotify(entry, client)])


class ADBFullTVNotify(NotifyEntity):
    """Send on-screen notifications through the Android TV notification app."""

    _attr_supported_features = NotifyEntityFeature.TITLE
    _attr_has_entity_name = False

    def __init__(self, entry, client):
        self.entry = entry
        self.client = client
        self._attr_name = entity_name(client.hass.config.language, "notification")
        self._attr_unique_id = f"{entry.entry_id}_notify"
        self._notifier = None

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.entry.data["host"])},
            "name": self.entry.data.get("name", "ADB FullTV"),
            "manufacturer": "TCL / Google TV",
        }

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        """Send a non-interactive overlay, not a system notification."""
        from notifications_android_tv import NotificationParams, Notifications

        try:
            if self._notifier is None:
                self._notifier = Notifications(self.client.host)
            params = NotificationParams.from_dict({
                "position": "top-right", "duration": 5,
                "fontsize": "medium", "color": "grey",
                "transparency": "25%", "interrupt": False,
            })
            await asyncio.wait_for(
                self._notifier.async_send(
                    escape(str(message)).replace("\n", "<br>"),
                    title=escape(str(title)) if title else None, params=params,
                ), timeout=12,
            )
        except Exception as err:
            self._notifier = None
            raise HomeAssistantError(
                "TV overlay could not be delivered. Check the Notifications for Android TV receiver and its overlay permission."
            ) from err
