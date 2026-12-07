"""Sensor platform for KWB Comfort 3 (RS485/TCP)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from . import KwbComfort3Hub
from .const import DOMAIN, SIGNAL_UPDATE

# Frame header is 4 bytes: [0x02, length, mode, counter]
# Therefore: frame_offset = protocol_payload_offset + 4
HEADER_OFFSET = 4


def _s16_be(data: bytes | None, payload_offset: int) -> int | None:
    """Read signed 16-bit big-endian integer from frame payload."""
    offset = payload_offset + HEADER_OFFSET
    if data is None or offset + 2 > len(data):
        return None
    val = int.from_bytes(data[offset : offset + 2], byteorder="big", signed=True)
    if val == 0x7FFF:
        return None
    return val


def _u16_be(data: bytes | None, payload_offset: int) -> int | None:
    """Read unsigned 16-bit big-endian integer from frame payload."""
    offset = payload_offset + HEADER_OFFSET
    if data is None or offset + 2 > len(data):
        return None
    return int.from_bytes(data[offset : offset + 2], byteorder="big", signed=False)


def _u8(data: bytes | None, payload_offset: int) -> int | None:
    """Read unsigned 8-bit integer from frame payload."""
    offset = payload_offset + HEADER_OFFSET
    if data is None or offset >= len(data):
        return None
    return data[offset]


def _sense_temp(payload_offset: int) -> Callable[[KwbComfort3Hub], float | None]:
    def _extract(hub: KwbComfort3Hub) -> float | None:
        raw = _s16_be(hub.sense_frame, payload_offset)
        if raw is None:
            return None
        return round(raw / 10.0, 1)

    return _extract


def _feed_ratio(hub: KwbComfort3Hub) -> float | None:
    """Calculate feed screw duty cycle (%) from run time and cycle time."""
    cycle = _u16_be(hub.ctrl_frame, 10)
    run = _u16_be(hub.ctrl_frame, 12)
    if not cycle or run is None:
        return None
    return round((run / cycle) * 100.0, 1)


@dataclass(frozen=True)
class KwbSensorSpec:
    """Definition of a KWB Comfort 3 sensor."""

    key: str
    name: str
    value_fn: Callable[[KwbComfort3Hub], float | int | str | None]
    unit: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    entity_category: EntityCategory | None = None


SENSORS: tuple[KwbSensorSpec, ...] = (
    # --- Temperatures from SENSE (0x20 / message_id 32) ---
    KwbSensorSpec(
        key="zone_1_out_temp",
        name="KWB HK1 Vorlauf Temperatur",
        value_fn=_sense_temp(6),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="boiler_return_temp",
        name="KWB Kessel Rücklauf Temperatur",
        value_fn=_sense_temp(8),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="tank_0_temp",
        name="KWB Boiler 0 Temperatur",
        value_fn=_sense_temp(10),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="boiler_temp",
        name="KWB Kessel Temperatur",
        value_fn=_sense_temp(12),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="buffer_2_temp",
        name="KWB Puffer 2 (unten) Temperatur",
        value_fn=_sense_temp(14),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="buffer_1_temp",
        name="KWB Puffer 1 (oben) Temperatur",
        value_fn=_sense_temp(16),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="outdoor_temp",
        name="KWB Außentemperatur",
        value_fn=_sense_temp(18),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="exhaust_gas_temp",
        name="KWB Rauchgastemperatur",
        value_fn=_sense_temp(20),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="cpu_temp",
        name="KWB CPU Temperatur",
        value_fn=_sense_temp(22),
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Combustion / fans / pressure from SENSE (0x20 / message_id 32) ---
    KwbSensorSpec(
        key="photodiode",
        name="KWB Photodiode",
        value_fn=lambda hub: _s16_be(hub.sense_frame, 32),
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="pressure_mbar",
        name="KWB Unterdruck",
        value_fn=lambda hub: (
            round(v * 0.001, 3) if (v := _u16_be(hub.sense_frame, 34)) is not None else None
        ),
        unit=UnitOfPressure.MBAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="suction_speed_rpm",
        name="KWB Drehzahl Saugzug",
        value_fn=lambda hub: (
            round(v * 0.6, 1) if (v := _u16_be(hub.sense_frame, 69)) is not None else None
        ),
        unit=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="fan_speed_rpm",
        name="KWB Drehzahl Lüfter",
        value_fn=lambda hub: (
            round(v * 0.6, 1) if (v := _u16_be(hub.sense_frame, 71)) is not None else None
        ),
        unit=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Power / drive metrics from CTRL (0x21 / message_id 33) ---
    KwbSensorSpec(
        key="suction_target_pct",
        name="KWB Saugzug Soll",
        value_fn=lambda hub: (
            round((v / 255.0) * 100.0, 1) if (v := _u8(hub.ctrl_frame, 5)) is not None else None
        ),
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="fan_target_pct",
        name="KWB Lüfter Soll",
        value_fn=lambda hub: (
            round((v / 255.0) * 100.0, 1) if (v := _u8(hub.ctrl_frame, 7)) is not None else None
        ),
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="boiler_pumping",
        name="KWB Pumpe Puffer",
        value_fn=lambda hub: (
            round((v / 255.0) * 100.0, 1) if (v := _u8(hub.ctrl_frame, 8)) is not None else None
        ),
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="sense_status_83",
        name="KWB Statuswert 83",
        value_fn=lambda hub: _u16_be(hub.sense_frame, 83),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    KwbSensorSpec(
        key="main_drive_cycle_time",
        name="KWB Periodendauer Hauptantrieb",
        value_fn=lambda hub: (
            round(v * 0.01, 2) if (v := _u16_be(hub.ctrl_frame, 10)) is not None else None
        ),
        unit=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="main_drive_run_time",
        name="KWB Einschubzeit Hauptantrieb",
        value_fn=lambda hub: (
            round(v * 0.01, 2) if (v := _u16_be(hub.ctrl_frame, 12)) is not None else None
        ),
        unit=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="feed_screw_duty_cycle",
        name="KWB Einschub Anteil",
        value_fn=_feed_ratio,
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # --- Diagnostic raw frames ---
    KwbSensorSpec(
        key="raw_ctrl_hex",
        name="KWB Raw CTRL",
        value_fn=lambda hub: hub.ctrl_frame.hex() if hub.ctrl_frame else None,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    KwbSensorSpec(
        key="raw_sense_hex",
        name="KWB Raw SENSE",
        value_fn=lambda hub: hub.sense_frame.hex() if hub.sense_frame else None,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up KWB Comfort 3 sensors."""
    hub: KwbComfort3Hub = hass.data[DOMAIN]
    async_add_entities([KwbComfort3Sensor(hub, spec) for spec in SENSORS])


class KwbComfort3Sensor(SensorEntity):
    """Representation of a KWB Comfort 3 sensor."""

    _attr_should_poll = False

    def __init__(self, hub: KwbComfort3Hub, spec: KwbSensorSpec) -> None:
        self._hub = hub
        self._spec = spec
        self._attr_unique_id = f"{DOMAIN}_{spec.key}"
        self._attr_name = spec.name
        self._attr_native_unit_of_measurement = spec.unit
        self._attr_device_class = spec.device_class
        self._attr_state_class = spec.state_class
        self._attr_entity_category = spec.entity_category

    @property
    def available(self) -> bool:
        return self._hub.available

    @property
    def native_value(self) -> float | int | str | None:
        return self._spec.value_fn(self._hub)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE, self._handle_update
            )
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
