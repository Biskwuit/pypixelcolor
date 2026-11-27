"""iPixel Color matrix integration."""
from homeassistant.const import Platform

DOMAIN = "ipixel_color"
PLATFORMS = [Platform.LIGHT]


async def async_setup_entry(hass, entry):
    """Load the display entity."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    """Unload the display entity."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
