"""On-demand Cast transport for the configured television only."""

from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

from homeassistant.exceptions import HomeAssistantError


class CastTransport:
    """Keep Cast network operations off the Home Assistant event loop."""

    def __init__(self, hass, host: str):
        self.hass = hass
        self.host = host
        self._lock = asyncio.Lock()
        self._cast = None
        self._closed = False

    def _connect(self):
        from pychromecast import get_chromecast_from_host
        from pychromecast.dial import get_device_info

        if self._cast is not None:
            if self._cast.socket_client.is_alive():
                return self._cast
            self._disconnect()
        info = get_device_info(self.host, timeout=6)
        if info is None or info.uuid is None or info.cast_type != "cast":
            raise HomeAssistantError("No verified video Cast receiver at the configured TV address")
        cast = get_chromecast_from_host(
            (self.host, 8009, info.uuid, info.model_name, info.friendly_name),
            tries=1, retry_wait=1, timeout=5,
        )
        self._cast = cast
        try:
            cast.wait(timeout=8)
        except Exception:
            self._disconnect()
            raise
        return cast

    def _disconnect(self):
        cast, self._cast = self._cast, None
        if cast is not None:
            try:
                cast.disconnect(timeout=3)
            except (RuntimeError, TimeoutError):
                pass

    def _play(self, url, content_type):
        cast = self._connect()
        cast.media_controller.play_media(url, content_type)

    async def play(self, url: str, content_type: str):
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise HomeAssistantError("Cast requires a reachable HTTP(S) media URL")
        if not content_type.startswith(("video/", "audio/", "image/", "application/")):
            raise HomeAssistantError("Cast requires a media MIME type")
        async with self._lock:
            if self._closed:
                raise HomeAssistantError("TV integration is unloading")
            try:
                await self.hass.async_add_executor_job(self._play, url, content_type)
            except Exception as err:
                await self.hass.async_add_executor_job(self._disconnect)
                raise HomeAssistantError("Unable to send media to the configured Cast receiver") from err

    async def close(self):
        async with self._lock:
            self._closed = True
            await self.hass.async_add_executor_job(self._disconnect)
