"""Serialized, short-lived BLE sessions."""
import asyncio
from contextlib import asynccontextmanager

from pypixelcolor.client import AsyncClient


class Matrix:
    """Connect only while issuing a command."""

    def __init__(self, address):
        self.address = address
        self.lock = asyncio.Lock()

    @asynccontextmanager
    async def session(self):
        """Open and close a fresh session under the per-device lock."""
        async with self.lock:
            client = AsyncClient(self.address)
            async with asyncio.timeout(30):
                async with client:
                    yield client
