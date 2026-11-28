from __future__ import annotations

from homeassistant.components.image import ImageEntity

from .const import DOMAIN
from .entity_names import entity_name


async def async_setup_entry(hass, entry, async_add_entities):
    client = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ADBFullTVScreen(entry, client)])


class ADBFullTVScreen(ImageEntity):
    """Live screenshot captured from the TV through ADB."""

    _attr_content_type = "image/png"
    _attr_has_entity_name = False

    def __init__(self, entry, client):
        super().__init__(client.hass)
        self.entry = entry
        self.client = client
        self._attr_name = entity_name(client.hass.config.language, "screen")
        self._attr_unique_id = f"{entry.entry_id}_screen"

    @property
    def device_info(self):
        return self.client.device_info(self.entry)

    @property
    def extra_state_attributes(self):
        return {
            "capture_error": self.client.screenshot_error,
            "adb_connected": self.client.adb_available,
        }

    async def async_image(self) -> bytes | None:
        image = await self.client.get_screenshot()
        timestamp = self.client.screenshot_timestamp if image else None
        if self._attr_image_last_updated != timestamp:
            self._attr_image_last_updated = timestamp
        if self.hass is not None and self.entity_id:
            self.async_write_ha_state()
        return image
