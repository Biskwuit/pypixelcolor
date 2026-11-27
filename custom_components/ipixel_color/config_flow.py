"""Configure a matrix by Bluetooth address."""
import re

import voluptuous as vol
from bleak.exc import BleakError
from homeassistant import config_entries
from homeassistant.const import CONF_ADDRESS, CONF_NAME

from . import DOMAIN
from .matrix import Matrix


class IPixelConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Validate a device before creating an entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            if not re.fullmatch(r"[0-9A-F]{2}(?::[0-9A-F]{2}){5}", address):
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                try:
                    async with Matrix(address).session() as client:
                        client.get_device_info()
                except (BleakError, OSError, RuntimeError, ValueError):
                    errors["base"] = "cannot_connect"
                else:
                    name = user_input[CONF_NAME].strip() or "iPixel Color"
                    return self.async_create_entry(title=name, data={CONF_ADDRESS: address})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_ADDRESS): str,
                            vol.Required(CONF_NAME, default="iPixel Color"): str}),
                user_input or {},
            ),
            errors=errors,
        )
