"""Sensor platform for KWB Comfort 3 (RS485/TCP)."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Callable

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    REVOLUTIONS_PER_MINUTE,
    UnitOfMass,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.util import dt as dt_util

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


def _pellet_rate_kg_h(hub: KwbComfort3Hub) -> float | None:
    """Estimate instantaneous pellet consumption rate in kg/h."""
    cycle = _u16_be(hub.ctrl_frame, 10)
    run = _u16_be(hub.ctrl_frame, 12)
    if not cycle or run is None:
        return None
    duty = max(0.0, min(1.0, run / cycle))
    return round(duty * hub.pellet_kg_per_hour, 2)


def _thermal_power_kw(hub: KwbComfort3Hub) -> float | None:
    """Estimate instantaneous thermal output in kW."""
    rate = _pellet_rate_kg_h(hub)
    if rate is None:
        return None
    return round(rate * hub.pellet_kwh_per_kg, 2)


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
    KwbSensorSpec(
        key="pellet_rate_kg_h",
        name="KWB Pelletverbrauch Aktuell",
        value_fn=_pellet_rate_kg_h,
        unit="kg/h",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    KwbSensorSpec(
        key="estimated_power_kw",
        name="KWB Heizleistung Geschätzt",
        value_fn=_thermal_power_kw,
        unit=UnitOfPower.KILO_WATT,
        device_class=SensorDeviceClass.POWER,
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
    entities: list[SensorEntity] = [KwbComfort3Sensor(hub, spec) for spec in SENSORS]
    entities.append(KwbPelletCounterSensor(hub, daily=False))
    entities.append(KwbPelletCounterSensor(hub, daily=True))
    async_add_entities(entities)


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


class KwbPelletCounterSensor(RestoreSensor):
    """Persistent pellet consumption estimator integrated from feed screw duty cycle."""

    _attr_should_poll = False
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_device_class = SensorDeviceClass.WEIGHT
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, hub: KwbComfort3Hub, *, daily: bool) -> None:
        self._hub = hub
        self._daily = daily
        self._attr_unique_id = (
            f"{DOMAIN}_pellet_consumption_today"
            if daily
            else f"{DOMAIN}_pellet_consumption_total"
        )
        self._attr_name = (
            "KWB Pelletverbrauch Heute" if daily else "KWB Pelletverbrauch Gesamt"
        )
        self._total_kg: float = 0.0
        self._last_mono: float | None = None
        self._last_date = dt_util.now().date()

    @property
    def available(self) -> bool:
        return self._hub.available or self._total_kg > 0.0

    @property
    def native_value(self) -> float:
        return round(self._total_kg, 2)

    @property
    def extra_state_attributes(self) -> dict[str, float | str]:
        return {
            "pellet_kg_per_hour": self._hub.pellet_kg_per_hour,
            "pellet_kwh_per_kg": self._hub.pellet_kwh_per_kg,
            "last_reset_date": self._last_date.isoformat(),
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_data = await self.async_get_last_sensor_data()
        last_state = await self.async_get_last_state()
        if last_data and last_data.native_value is not None:
            try:
                restored = float(last_data.native_value)
                if restored >= 0.0:
                    self._total_kg = restored
            except (TypeError, ValueError):
                pass
        if self._daily and last_state is not None:
            saved_date = last_state.attributes.get("last_reset_date")
            today = dt_util.now().date()
            if saved_date and saved_date != today.isoformat():
                self._total_kg = 0.0
            self._last_date = today

        self._last_mono = time.monotonic()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE, self._handle_update
            )
        )

    @callback
    def _handle_update(self) -> None:
        now_mono = time.monotonic()
        today = dt_util.now().date()
        if self._daily and today != self._last_date:
            self._total_kg = 0.0
            self._last_date = today

        if self._hub.available and self._last_mono is not None:
            dt_sec = now_mono - self._last_mono
            if 0.0 < dt_sec <= 60.0:
                rate = _pellet_rate_kg_h(self._hub)
                if rate and rate > 0.0:
                    self._total_kg += rate * (dt_sec / 3600.0)

        self._last_mono = now_mono
        self.async_write_ha_state()
