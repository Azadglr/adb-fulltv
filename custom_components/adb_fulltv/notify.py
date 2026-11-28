from __future__ import annotations

import asyncio
from functools import partial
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
        self._send_lock = asyncio.Lock()

    @property
    def device_info(self):
        return self.client.device_info(self.entry)

    def _send_overlay(self, message: str, title: str | None) -> None:
        """Use the HA-compatible synchronous receiver client in an executor."""
        from notifications_android_tv import Notifications

        if self._notifier is None:
            self._notifier = Notifications(self.client.host)
        if not self._notifier.send(
            escape(str(message)).replace("\n", "<br>"),
            title=escape(str(title)) if title else None,
            position="top-right", duration=5, fontsize="medium",
            bkgcolor="grey", transparency="25%", interrupt=False,
        ):
            raise RuntimeError("TV notification receiver rejected the message")

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        async with self._send_lock:
            try:
                from notifications_android_tv import Notifications
                if hasattr(Notifications, "async_send"):
                    from notifications_android_tv import NotificationParams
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
                            title=escape(str(title)) if title else None,
                            params=params,
                        ), timeout=12,
                    )
                else:
                    await self.hass.async_add_executor_job(
                        partial(self._send_overlay, message, title)
                    )
            except Exception as err:
                self._notifier = None
                raise HomeAssistantError(
                    "TV overlay could not be delivered. Check the Notifications for Android TV receiver and its overlay permission."
                ) from err
