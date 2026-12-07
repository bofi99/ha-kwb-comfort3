"""KWB Comfort 3 (RS485 over TCP) custom integration."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import voluptuous as vol

from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_PELLET_KG_PER_HOUR,
    CONF_PELLET_KWH_PER_KG,
    DEFAULT_PELLET_KG_PER_HOUR,
    DEFAULT_PELLET_KWH_PER_KG,
    DEFAULT_PORT,
    DOMAIN,
    SIGNAL_UPDATE,
)

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_HOST): cv.string,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
                vol.Optional(
                    CONF_PELLET_KG_PER_HOUR, default=DEFAULT_PELLET_KG_PER_HOUR
                ): vol.Coerce(float),
                vol.Optional(
                    CONF_PELLET_KWH_PER_KG, default=DEFAULT_PELLET_KWH_PER_KG
                ): vol.Coerce(float),
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the KWB Comfort 3 integration from configuration.yaml."""
    if DOMAIN not in config:
        return True

    conf = config[DOMAIN]
    hub = KwbComfort3Hub(
        hass,
        conf[CONF_HOST],
        conf[CONF_PORT],
        pellet_kg_per_hour=conf[CONF_PELLET_KG_PER_HOUR],
        pellet_kwh_per_kg=conf[CONF_PELLET_KWH_PER_KG],
    )
    hass.data[DOMAIN] = hub

    hub.start()
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, lambda _event: hub.stop())

    hass.async_create_task(
        async_load_platform(hass, "sensor", DOMAIN, {}, config)
    )
    hass.async_create_task(
        async_load_platform(hass, "binary_sensor", DOMAIN, {}, config)
    )
    return True


class KwbComfort3Hub:
    """Async TCP client that reads and decodes KWB Comfort 3 RS485 frames."""

    def __init__(
        self,
        hass: HomeAssistant,
        host: str,
        port: int,
        pellet_kg_per_hour: float = DEFAULT_PELLET_KG_PER_HOUR,
        pellet_kwh_per_kg: float = DEFAULT_PELLET_KWH_PER_KG,
    ) -> None:
        self.hass = hass
        self.host = host
        self.port = port
        self.pellet_kg_per_hour = pellet_kg_per_hour
        self.pellet_kwh_per_kg = pellet_kwh_per_kg
        self.available: bool = False
        self.sense_frame: bytes | None = None
        self.ctrl_frame: bytes | None = None
        self._task: asyncio.Task[Any] | None = None
        self._stop_event = asyncio.Event()
        self._last_dispatch: float = 0.0

    def start(self) -> None:
        """Start the background TCP reader task."""
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = self.hass.async_create_background_task(
                self._run_loop(), name=f"{DOMAIN}_tcp_reader"
            )

    def stop(self) -> None:
        """Stop the background TCP reader task."""
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()

    async def _run_loop(self) -> None:
        """Continuously maintain TCP connection and parse KWB frames."""
        while not self._stop_event.is_set():
            writer: asyncio.StreamWriter | None = None
            try:
                _LOGGER.info(
                    "Connecting to KWB Comfort 3 adapter at %s:%s", self.host, self.port
                )
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.host, self.port), timeout=10.0
                )
                _LOGGER.info("Connected to KWB Comfort 3 at %s:%s", self.host, self.port)
                await self._read_stream(reader)
            except asyncio.CancelledError:
                break
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning(
                    "KWB Comfort 3 connection error (%s:%s): %s — reconnecting in 5s",
                    self.host,
                    self.port,
                    err,
                )
            finally:
                if self.available:
                    self.available = False
                    async_dispatcher_send(self.hass, SIGNAL_UPDATE)
                if writer is not None:
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except Exception:  # noqa: BLE001
                        pass

            if not self._stop_event.is_set():
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=5.0)
                except asyncio.TimeoutError:
                    pass

    async def _read_stream(self, reader: asyncio.StreamReader) -> None:
        """Read bytes from TCP stream, unstuff 0x02 0x00, and extract 0x20/0x21 frames."""
        buf = bytearray()
        while not self._stop_event.is_set():
            chunk = await asyncio.wait_for(reader.read(512), timeout=30.0)
            if not chunk:
                raise ConnectionError("EOF from TCP adapter")
            buf.extend(chunk)
            self._process_buffer(buf)
            if len(buf) > 4096:
                del buf[:-1024]

    def _process_buffer(self, buf: bytearray) -> None:
        """Extract complete unstuffed KWB frames from the raw byte buffer."""
        updated = False
        while True:
            # Find next STX (0x02)
            idx = buf.find(b"\x02")
            if idx < 0:
                buf.clear()
                break
            if idx > 0:
                del buf[:idx]

            # Need at least [0x02, length, mode]
            if len(buf) < 3:
                break

            # Skip consecutive 0x02 sync bytes (e.g. 0x02 0x02 0x5F 0x20)
            if buf[1] == 0x02:
                del buf[:1]
                continue

            declared_len = buf[1]
            mode = buf[2]

            # Known KWB Comfort 3 frames: 0x20 (SENSE, len 95) and 0x21 (CTRL, len 29)
            if mode not in (0x20, 0x21) or declared_len < 10 or declared_len > 150:
                del buf[:1]
                continue

            # Unstuff 0x02 0x00 -> 0x02 until we collect `declared_len` bytes
            frame = bytearray([0x02])
            pos = 1
            complete = False
            while pos < len(buf) and len(frame) < declared_len:
                b = buf[pos]
                if b == 0x02:
                    if pos + 1 >= len(buf):
                        # Wait for next byte to check if it's stuffed 0x00
                        return
                    if buf[pos + 1] == 0x00:
                        frame.append(0x02)
                        pos += 2
                    else:
                        # Unescaped 0x02 -> resync at this new frame start
                        del buf[:pos]
                        complete = False
                        frame.clear()
                        break
                else:
                    frame.append(b)
                    pos += 1

            if not frame:
                continue

            if len(frame) < declared_len:
                # Need more bytes from TCP stream
                break

            # Full frame extracted!
            del buf[:pos]
            if mode == 0x20:
                self.sense_frame = bytes(frame)
                updated = True
            elif mode == 0x21:
                self.ctrl_frame = bytes(frame)
                updated = True

        if updated:
            now = time.monotonic()
            if not self.available or (now - self._last_dispatch) >= 2.0:
                self.available = True
                self._last_dispatch = now
                async_dispatcher_send(self.hass, SIGNAL_UPDATE)
