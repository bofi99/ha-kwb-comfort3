"""Binary sensor platform for KWB Comfort 3 (RS485/TCP)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from . import KwbComfort3Hub
from .const import DOMAIN, SIGNAL_UPDATE

HEADER_OFFSET = 4


@dataclass(frozen=True)
class KwbBinarySensorSpec:
    """Definition of a KWB Comfort 3 binary sensor."""

    key: str
    name: str
    frame_type: Literal["sense", "ctrl"]
    payload_offset: int
    bit: int
    device_class: BinarySensorDeviceClass | None = None


BINARY_SENSORS: tuple[KwbBinarySensorSpec, ...] = (
    # --- SENSE (0x20 / message_id 32) ---
    KwbBinarySensorSpec("ash_can_ok", "KWB Aschebehälter OK", "sense", 3, 6),
    KwbBinarySensorSpec(
        "heater_running",
        "KWB Hauptantrieb Impuls",
        "sense",
        3,
        7,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec("ash_grate_full", "KWB Füllstandssensor", "sense", 4, 2),
    KwbBinarySensorSpec(
        "door_contact",
        "KWB Türkontakt",
        "sense",
        4,
        5,
        BinarySensorDeviceClass.DOOR,
    ),
    KwbBinarySensorSpec(
        "safety_thermostat", "KWB Sicherheitsthermostat", "sense", 5, 0
    ),
    # --- CTRL (0x21 / message_id 33) ---
    KwbBinarySensorSpec(
        "heater_power_on",
        "KWB Kessel Hauptrelais",
        "ctrl",
        1,
        2,
        BinarySensorDeviceClass.POWER,
    ),
    KwbBinarySensorSpec(
        "zone_1_pump_on",
        "KWB HK1 Pumpe",
        "ctrl",
        1,
        5,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "zone_2_pump_on",
        "KWB HK2 Pumpe",
        "ctrl",
        1,
        6,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "zone_1_mixer_open",
        "KWB HK1 Mischer Auf",
        "ctrl",
        1,
        7,
        BinarySensorDeviceClass.OPENING,
    ),
    KwbBinarySensorSpec("zone_1_mixer_closed", "KWB HK1 Mischer Zu", "ctrl", 2, 0),
    KwbBinarySensorSpec(
        "zone_2_mixer_open",
        "KWB HK2 Mischer Auf",
        "ctrl",
        2,
        1,
        BinarySensorDeviceClass.OPENING,
    ),
    KwbBinarySensorSpec("zone_2_mixer_closed", "KWB HK2 Mischer Zu", "ctrl", 2, 2),
    KwbBinarySensorSpec(
        "return_mixer_open",
        "KWB Rücklaufmischer Auf",
        "ctrl",
        2,
        3,
        BinarySensorDeviceClass.OPENING,
    ),
    KwbBinarySensorSpec(
        "return_mixer_closed", "KWB Rücklaufmischer Zu", "ctrl", 2, 4
    ),
    KwbBinarySensorSpec(
        "tank_0_pump_on",
        "KWB Boiler Pumpe",
        "ctrl",
        2,
        5,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "ash_discharge",
        "KWB Entaschung",
        "ctrl",
        2,
        6,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "buffer_pump_on",
        "KWB Puffer Pumpe",
        "ctrl",
        2,
        7,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec("no_error", "KWB Keine Störung", "ctrl", 3, 0),
    KwbBinarySensorSpec(
        "ignition_on",
        "KWB Zündung",
        "ctrl",
        3,
        2,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "rotating_grate_on",
        "KWB Drehrost",
        "ctrl",
        3,
        6,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "cleaning_on",
        "KWB Reinigung",
        "ctrl",
        3,
        7,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "ash_clearing_fan_on",
        "KWB Raumaustragung Saugturbine",
        "ctrl",
        4,
        1,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "suction_on",
        "KWB Saugzug",
        "ctrl",
        4,
        5,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "feed_screw_on",
        "KWB Hauptantrieb",
        "ctrl",
        5,
        0,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "heater_main_contact_on",
        "KWB Hauptschütz",
        "ctrl",
        9,
        1,
        BinarySensorDeviceClass.RUNNING,
    ),
    KwbBinarySensorSpec(
        "ash_clearing_on",
        "KWB Raumaustragung",
        "ctrl",
        9,
        2,
        BinarySensorDeviceClass.RUNNING,
    ),
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up KWB Comfort 3 binary sensors."""
    hub: KwbComfort3Hub = hass.data[DOMAIN]
    async_add_entities([KwbComfort3BinarySensor(hub, spec) for spec in BINARY_SENSORS])


class KwbComfort3BinarySensor(BinarySensorEntity):
    """Representation of a KWB Comfort 3 binary sensor."""

    _attr_should_poll = False

    def __init__(self, hub: KwbComfort3Hub, spec: KwbBinarySensorSpec) -> None:
        self._hub = hub
        self._spec = spec
        self._attr_unique_id = f"{DOMAIN}_{spec.key}"
        self._attr_name = spec.name
        self._attr_device_class = spec.device_class

    @property
    def available(self) -> bool:
        return self._hub.available

    @property
    def is_on(self) -> bool | None:
        frame = (
            self._hub.sense_frame
            if self._spec.frame_type == "sense"
            else self._hub.ctrl_frame
        )
        offset = self._spec.payload_offset + HEADER_OFFSET
        if frame is None or offset >= len(frame):
            return None
        return bool((frame[offset] >> self._spec.bit) & 1)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE, self._handle_update
            )
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
