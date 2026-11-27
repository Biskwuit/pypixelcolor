"""Matrix power, brightness, and display actions."""
import asyncio
from io import BytesIO

from aiohttp import ClientError
from PIL import Image, ImageOps

import voluptuous as vol
from homeassistant.components.media_player.const import DATA_COMPONENT
from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.const import CONF_ADDRESS, EVENT_HOMEASSISTANT_STOP
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity

from . import DOMAIN
from .matrix import Matrix

PARALLEL_UPDATES = 0
HEX_RGB = vol.Match(r"\A#?[0-9a-fA-F]{6}\Z")
COORD = vol.All(int, vol.Range(min=0, max=255))


async def async_setup_entry(hass, entry, async_add_entities):
    """Expose one light entity per matrix."""
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        "send_text",
        {vol.Required("text"): vol.All(str, vol.Length(min=1, max=256)),
         vol.Optional("color", default="ffffff"): HEX_RGB},
        "async_send_text",
    )
    platform.async_register_entity_service(
        "set_pixel",
        {vol.Required("x"): COORD, vol.Required("y"): COORD,
         vol.Required("color"): HEX_RGB},
        "async_set_pixel",
    )
    platform.async_register_entity_service(
        "send_media_cover",
        {vol.Required("media_player"): cv.entity_id,
         vol.Optional("resize_method", default="crop"): vol.In(("crop", "fit"))},
        "async_send_media_cover",
    )
    async_add_entities([MatrixLight(entry)])


class MatrixLight(LightEntity, RestoreEntity):
    """Track the last power and brightness commanded by Home Assistant."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_assumed_state = True
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_is_on = None
    _attr_brightness = None

    def __init__(self, entry):
        address = entry.data[CONF_ADDRESS]
        self._matrix = Matrix(address)
        self._attr_unique_id = address
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=entry.title,
            manufacturer="iPixel Color",
        )

    async def async_added_to_hass(self):
        """Restore HA's last known state without writing to the panel."""
        await super().async_added_to_hass()
        self.async_on_remove(self.hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, self._matrix.close
        ))
        if (state := await self.async_get_last_state()) is not None:
            if state.state in ("on", "off"):
                self._attr_is_on = state.state == "on"
            brightness = state.attributes.get(ATTR_BRIGHTNESS)
            if isinstance(brightness, int) and 1 <= brightness <= 255:
                self._attr_brightness = brightness

    async def async_will_remove_from_hass(self):
        await self._matrix.close()
        await super().async_will_remove_from_hass()

    async def async_turn_on(self, **kwargs):
        brightness = kwargs.get(ATTR_BRIGHTNESS)

        async def apply(client):
            await client.set_power(True)
            if brightness is not None:
                await client.set_brightness(max(1, round(brightness * 100 / 255)))
            self._attr_is_on = True
            if brightness is not None:
                self._attr_brightness = brightness
            self.async_write_ha_state()

        await self._matrix.run(apply)

    async def async_turn_off(self, **kwargs):
        async def apply(client):
            await client.set_power(False)
            self._attr_is_on = False
            self.async_write_ha_state()

        await self._matrix.run(apply)

    async def async_send_text(self, text, color):
        await self._matrix.run(lambda client: client.send_text(text=text, color=color.lstrip("#")))

    async def async_set_pixel(self, x, y, color):
        await self._matrix.run(lambda client: client.set_pixel(x=x, y=y, color=color.lstrip("#")))

    async def async_send_media_cover(self, media_player, resize_method, context=None):
        if context and context.user_id:
            user = await self.hass.auth.async_get_user(context.user_id)
            if user is None or not user.permissions.check_entity(media_player, "read"):
                raise HomeAssistantError("Not permitted to read this media player")
        component = self.hass.data.get(DATA_COMPONENT)
        player = component.get_entity(media_player) if component else None
        if player is None or not player.available:
            raise HomeAssistantError(f"Media player {media_player} is unavailable")
        try:
            async with asyncio.timeout(15):
                data, _ = await player.async_get_media_image()
            if not data:
                raise HomeAssistantError(f"No artwork available from {media_player}")
            if len(data) > 10 * 1024 * 1024:
                raise HomeAssistantError("Media artwork exceeds 10 MiB")
            image = await self.hass.async_add_executor_job(_cover_png, data)
        except (ClientError, OSError, ValueError, Image.DecompressionBombError) as err:
            raise HomeAssistantError("Could not retrieve or decode media artwork") from err

        async def apply(client):
            await client.send_image_hex(image, ".png", resize_method=resize_method)

        await self._matrix.run(apply)


def _cover_png(data):
    """Decode the first frame and bound image processing before the BLE transfer."""
    with Image.open(BytesIO(data)) as source:
        if source.width * source.height > 20_000_000:
            raise ValueError("Artwork dimensions are too large")
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((512, 512), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue().hex()
