"""Matrix power, brightness, and display actions."""
from contextlib import asynccontextmanager

import voluptuous as vol
from bleak.exc import BleakError
from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.const import CONF_ADDRESS
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_platform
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
        if (state := await self.async_get_last_state()) is not None:
            if state.state in ("on", "off"):
                self._attr_is_on = state.state == "on"
            brightness = state.attributes.get(ATTR_BRIGHTNESS)
            if isinstance(brightness, int) and 1 <= brightness <= 255:
                self._attr_brightness = brightness

    @asynccontextmanager
    async def _session(self):
        try:
            async with self._matrix.session() as client:
                yield client
        except (BleakError, OSError, RuntimeError, ValueError) as err:
            raise HomeAssistantError(f"iPixel Color command failed: {err}") from err

    async def async_turn_on(self, **kwargs):
        """Power on and optionally change global brightness."""
        async with self._session() as client:
            await client.set_power(True)
            self._attr_is_on = True
            self.async_write_ha_state()
            if (brightness := kwargs.get(ATTR_BRIGHTNESS)) is not None:
                await client.set_brightness(max(1, round(brightness * 100 / 255)))
                self._attr_brightness = brightness
                self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        """Power off without erasing content."""
        async with self._session() as client:
            await client.set_power(False)
            self._attr_is_on = False
            self.async_write_ha_state()

    async def async_send_text(self, text, color):
        """Display text in the specified RGB color."""
        async with self._session() as client:
            await client.send_text(text=text, color=color.lstrip("#"))

    async def async_set_pixel(self, x, y, color):
        """Set a single zero-indexed pixel."""
        async with self._session() as client:
            await client.set_pixel(x=x, y=y, color=color.lstrip("#"))
