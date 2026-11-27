"""Persistent, serialized BLE commands with bounded recovery."""
import asyncio
import logging

from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError
from pypixelcolor.client import AsyncClient

_LOGGER = logging.getLogger(__name__)
_LINK_ERRORS = (BleakError, OSError, RuntimeError)


class Matrix:
    def __init__(self, address):
        self.address = address
        self._lock = asyncio.Lock()
        self._client = None
        self._closed = False

    async def _disconnect(self):
        client, self._client = self._client, None
        if client is not None:
            try:
                async with asyncio.timeout(5):
                    # In 0.5.0 AsyncClient.disconnect skips partially opened sessions.
                    session = client._session
                    if session.is_connected():
                        await session.disconnect()
                    elif session._client is not None and session._client.is_connected:
                        await session._client.disconnect()
            except _LINK_ERRORS:
                _LOGGER.debug("BLE cleanup failed for %s", self.address, exc_info=True)

    async def close(self, _event=None):
        self._closed = True
        async with self._lock:
            await self._disconnect()

    async def run(self, operation):
        async with self._lock:
            for attempt in range(2):
                if self._closed:
                    raise HomeAssistantError("The iPixel Color integration is shutting down")
                try:
                    async with asyncio.timeout(30):
                        if self._client is not None and not self._client._session.is_connected():
                            await self._disconnect()
                        if self._client is None:
                            self._client = AsyncClient(self.address)
                            await self._client.connect()
                        return await operation(self._client)
                except asyncio.CancelledError:
                    await self._disconnect()
                    raise
                except _LINK_ERRORS as err:
                    await self._disconnect()
                    if attempt:
                        raise HomeAssistantError(f"iPixel Color command failed: {err or type(err).__name__}") from err
                    await asyncio.sleep(1)
                except ValueError as err:
                    raise HomeAssistantError(f"Invalid iPixel Color command: {err}") from err
