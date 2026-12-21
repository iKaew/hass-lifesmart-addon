"""Support for lifesmart sensors."""

import logging
import struct

from homeassistant import const as ha_const
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import (
    LIGHT_LUX,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfSoundPressure,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

# DOMAIN = "sensor"
# ENTITY_ID_FORMAT = DOMAIN + ".{}"
from . import LifeSmartDevice, configure_entity_identity, device_identifier, device_via_info, generate_entity_id
from .const import (
    DOMAIN as DOMAIN,
    AIR_PURIFIER_TYPES,
    CO2_SENSOR_TYPES,
    DEFED_SENSOR_TYPES,
    DEVICE_DATA_KEY,
    DEVICE_ID_KEY,
    DEVICE_NAME_KEY,
    DEVICE_TYPE_KEY,
    DEVICE_VERSION_KEY,
    DIGITAL_DOORLOCK_ALARM_EVENT_KEY,
    DIGITAL_DOORLOCK_BATTERY_EVENT_KEY,
    DIGITAL_DOORLOCK_HISTORY_LOCK_EVENT_KEY,
    DIGITAL_DOORLOCK_OPERATION_EVENT_KEY,
    DLT_METER_TYPES,
    ELECTRICITY_METER_TYPES,
    ENV_SENSOR_TYPES,
    GAS_SENSOR_TYPES,
    GENERIC_CONTROLLER_TYPES,
    HUB_ID_KEY,
    LIFESMART_SIGNAL_UPDATE_ENTITY,
    LOCK_TYPES,
    MANUFACTURER,
    MODBUS_CONTROLLER_TYPES,
    MOTION_SENSOR_PRO,
    MOTION_SENSOR_TYPES,
    NATURE_TYPES,
    NOISE_SENSOR_TYPES,
    OT_SENSOR_TYPES,
    SMART_PLUG_TYPES,
    SMART_PLUG_ENERGY_TYPES,
    SMART_CAMERA_TYPES,
    SMOKE_SENSOR_TYPES,
    TVOC_CO2_SENSOR_TYPES,
    WATER_LEAK_SENSOR_TYPES,
)
from .entity_names import resolve_sensor_channel_name
from .runtime_data import LifeSmartAvailabilityMixin, get_runtime_data
from .battery import VOLTAGE_BATTERY_TYPES, battery_percentage
from .opendev import (
    CONF_OPENDEV_ENABLED, CONF_OPENDEV_MODEL, CONF_OPENDEV_TOKEN,
    OpenDevClient, OpenDevBatteryCoordinator,
)
from .hub import HUB_STATE_NAMES, get_hub_coordinator

# HA 2026.6 uses constants instead of these unit enums. Only access the old
# names on older cores so newer installations do not emit deprecation warnings.
if hasattr(ha_const, "UnitOfDensity"):
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER = (
        ha_const.UnitOfDensity.MICROGRAMS_PER_CUBIC_METER
    )
    CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER = (
        ha_const.UnitOfDensity.MILLIGRAMS_PER_CUBIC_METER
    )
else:
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER = (
        ha_const.CONCENTRATION_MICROGRAMS_PER_CUBIC_METER
    )
    CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER = (
        ha_const.CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER
    )

if hasattr(ha_const, "UnitOfRatio"):
    CONCENTRATION_PARTS_PER_MILLION = ha_const.UnitOfRatio.PARTS_PER_MILLION
    PERCENTAGE = ha_const.UnitOfRatio.PERCENTAGE
else:
    CONCENTRATION_PARTS_PER_MILLION = ha_const.CONCENTRATION_PARTS_PER_MILLION
    PERCENTAGE = ha_const.PERCENTAGE

_LOGGER = logging.getLogger(__name__)

AIR_PURIFIER_MODES = {
    0: "auto",
    1: "fan_1",
    2: "fan_2",
    3: "fan_3",
    4: "max",
    5: "sleep",
}
DIGITAL_DOORLOCK_ALARM_DESCRIPTION_EVENT_KEY = "ALM_DESC"

DOORLOCK_ALARM_DESCRIPTIONS = {
    "error_alarm": "Error alarm",
    "duress_alarm": "Duress alarm",
    "lock_pick_alarm": "Lock-pick alarm",
    "mechanical_key_alarm": "Mechanical key alarm",
    "low_battery_alarm": "Low battery alarm",
    "exception_alarm": "Exception alarm",
    "doorbell": "Doorbell",
    "fire_alarm": "Fire alarm",
    "intrusion_alarm": "Intrusion alarm",
    "keep_open": "Keep Open",
    "factory_reset_alarm": "Factory reset alarm",
}

MODBUS_SENSOR_KEYS = {
    "P1",
    "EE",
    "EP",
    "EPF",
    "EF",
    "EI",
    "EV",
    "T",
    "H",
    "PM",
    "COPPM",
    "CO2PPM",
    "CH2OPPM",
    "O2VOL",
    "NH3PPM",
    "H2SPPM",
    "TVOC",
    "PHM",
    "SMOKE",
}


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Setup Switch entities."""
    runtime = get_runtime_data(hass, config_entry)
    devices = runtime.devices
    exclude_devices = runtime.exclude_devices
    exclude_hubs = runtime.exclude_hubs
    client = runtime.client
    sensor_devices = []
    battery_coordinator = None
    options = getattr(config_entry, "options", {})
    if getattr(client, "is_local", False) and options.get(CONF_OPENDEV_ENABLED):
        targets = {
            device[DEVICE_ID_KEY]: device[DEVICE_TYPE_KEY]
            for device in devices
            if device[DEVICE_TYPE_KEY] in VOLTAGE_BATTERY_TYPES
            and device[DEVICE_ID_KEY] not in exclude_devices
            and device[HUB_ID_KEY] not in exclude_hubs
        }
        if targets:
            battery_coordinator = OpenDevBatteryCoordinator(
                hass, config_entry,
                OpenDevClient(client.host, options[CONF_OPENDEV_MODEL],
                              options[CONF_OPENDEV_TOKEN], client.hub_id),
                targets,
            )
            runtime.battery_coordinator = battery_coordinator
            # Optional battery reads must not prevent TCP controls from loading.
            await battery_coordinator.async_refresh()
    for device in devices:
        if (
            device[DEVICE_ID_KEY] in exclude_devices
            or device[HUB_ID_KEY] in exclude_hubs
        ):
            continue

        device_type = device[DEVICE_TYPE_KEY]
        supported_sensors = (
            OT_SENSOR_TYPES
            + GAS_SENSOR_TYPES
            + LOCK_TYPES
            + SMART_PLUG_TYPES
            + NATURE_TYPES
            + WATER_LEAK_SENSOR_TYPES
            + CO2_SENSOR_TYPES
            + DEFED_SENSOR_TYPES
            + ENV_SENSOR_TYPES
            + TVOC_CO2_SENSOR_TYPES
            + MOTION_SENSOR_TYPES
            + SMOKE_SENSOR_TYPES
            + NOISE_SENSOR_TYPES
            + SMART_CAMERA_TYPES
            + ELECTRICITY_METER_TYPES
            + AIR_PURIFIER_TYPES
            + DLT_METER_TYPES
            + MODBUS_CONTROLLER_TYPES
            + GENERIC_CONTROLLER_TYPES
            + list(VOLTAGE_BATTERY_TYPES)
        )

        if device_type not in supported_sensors:
            continue

        ha_device = LifeSmartDevice(
            device,
            client,
        )
        for sub_device_key in device[DEVICE_DATA_KEY]:
            sub_device_data = device[DEVICE_DATA_KEY][sub_device_key]
            if (battery_coordinator is not None
                and device_type in VOLTAGE_BATTERY_TYPES and sub_device_key == "V"):
                sensor_devices.append(LifeSmartOpenDevBatterySensor(
                    ha_device, device, sub_device_key, sub_device_data, client,
                    battery_coordinator,
                ))
            elif device_type in VOLTAGE_BATTERY_TYPES and sub_device_key == "V":  # noqa: SIM114
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device, device, sub_device_key, sub_device_data, client
                    )
                )
            elif device_type in OT_SENSOR_TYPES and sub_device_key in [  # noqa: SIM114
                "Z",
                "V",
                "P3",
                "P4",
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in GENERIC_CONTROLLER_TYPES and sub_device_key == "P1":
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in GAS_SENSOR_TYPES and sub_device_key in ["P1", "P2"]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in LOCK_TYPES and sub_device_key in [  # noqa: SIM114
                DIGITAL_DOORLOCK_BATTERY_EVENT_KEY
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif (
                device_type in LOCK_TYPES
                and sub_device_key == DIGITAL_DOORLOCK_ALARM_EVENT_KEY
            ):
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        DIGITAL_DOORLOCK_ALARM_DESCRIPTION_EVENT_KEY,
                        sub_device_data,
                        client,
                    )
                )
            elif (
                device_type in LOCK_TYPES
                and sub_device_key == DIGITAL_DOORLOCK_OPERATION_EVENT_KEY
            ):
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif (
                device_type in LOCK_TYPES
                and sub_device_key == DIGITAL_DOORLOCK_HISTORY_LOCK_EVENT_KEY
            ):
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in SMART_PLUG_TYPES and (
                sub_device_key in ["P2", "P3"]
                or device_type in SMART_PLUG_ENERGY_TYPES and sub_device_key == "EE1"
            ):
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in NATURE_TYPES and sub_device_key == "P4":
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in WATER_LEAK_SENSOR_TYPES and sub_device_key == "V":
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in CO2_SENSOR_TYPES and sub_device_key in [
                "P1",
                "P2",
                "P3",
                "P4",
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in ENV_SENSOR_TYPES and sub_device_key in [
                "T",
                "H",
                "Z",
                "V",
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in TVOC_CO2_SENSOR_TYPES and sub_device_key in [
                "P1",
                "P2",
                "P3",
                "P4",
                "P5",
                "P6",
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in DEFED_SENSOR_TYPES and sub_device_key in ["T", "V"]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in ELECTRICITY_METER_TYPES and sub_device_key == "EPA":
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in DLT_METER_TYPES and sub_device_key in ["EE", "EP"]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in MODBUS_CONTROLLER_TYPES and _is_modbus_sensor_key(
                sub_device_key
            ):
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in AIR_PURIFIER_TYPES and sub_device_key in [
                "RM",
                "T",
                "H",
                "PM",
                "FL",
                "UV",
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in NOISE_SENSOR_TYPES and sub_device_key in [
                "P1",
                "P2",
                "P4",
            ]:
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in SMART_CAMERA_TYPES and sub_device_key == "V":
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif (
                device_type == "SL_SC_CM" and sub_device_key == "P3"
                or device_type == MOTION_SENSOR_PRO and sub_device_key in ("P2", "P3")
            ):
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
            elif device_type in SMOKE_SENSOR_TYPES and sub_device_key == "P2":
                sensor_devices.append(
                    LifeSmartSensor(
                        ha_device,
                        device,
                        sub_device_key,
                        sub_device_data,
                        client,
                    )
                )
    runtime.track_entities(sensor_devices)
    if runtime.hubs:
        coordinator = get_hub_coordinator(hass, config_entry, runtime)
        await coordinator.async_refresh()
        sensor_devices.extend(
            LifeSmartHubStatusSensor(coordinator, hub) for hub in runtime.hubs
        )
    async_add_entities(sensor_devices)


class LifeSmartHubStatusSensor(CoordinatorEntity, SensorEntity):
    """Cloud-reported operating status of a LifeSmart hub."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_options = list(HUB_STATE_NAMES.values())
    _attr_translation_key = "hub_status"

    def __init__(self, coordinator, hub) -> None:
        """Initialize a hub status sensor."""
        super().__init__(coordinator)
        self._hub = hub
        self._hub_id = hub[HUB_ID_KEY]
        self._attr_unique_id = f"{self._hub_id}_status"

    @property
    def available(self) -> bool:
        """Return whether status has been received for this hub."""
        return super().available and self._hub_id in (self.coordinator.data or {})

    @property
    def native_value(self):
        """Return the translated hub state key."""
        status = (self.coordinator.data or {}).get(self._hub_id, {}).get("state")
        return HUB_STATE_NAMES.get(status)

    @property
    def extra_state_attributes(self):
        """Return non-sensitive hub network and regional metadata."""
        return {
            key: value
            for key, value in {
                "ip_address": self._hub.get("ip"),
                "mac_address": self._hub.get("mac"),
                "time_zone": self._hub.get("tmzone"),
            }.items()
            if value is not None
        }

    @property
    def device_info(self) -> DeviceInfo:
        """Attach the sensor to its hub device."""
        return DeviceInfo(identifiers={(DOMAIN, self._hub_id)})


class LifeSmartSensor(LifeSmartAvailabilityMixin, SensorEntity):
    """Representation of a LifeSmartSensor."""

    # def __init__(self, dev, idx, val, param) -> None:
    def __init__(
        self, device, raw_device_data, sub_device_key, sub_device_data, client
    ) -> None:
        """Initialize the LifeSmartSensor."""

        super().__init__()

        device_name = raw_device_data[DEVICE_NAME_KEY]
        device_type = raw_device_data[DEVICE_TYPE_KEY]
        hub_id = raw_device_data[HUB_ID_KEY]
        device_id = raw_device_data[DEVICE_ID_KEY]

        if (
            DEVICE_NAME_KEY in sub_device_data
            and sub_device_data[DEVICE_NAME_KEY] != "none"
        ):
            device_name = sub_device_data[DEVICE_NAME_KEY]
        else:
            device_name = ""

        self._attr_has_entity_name = True
        self.device_name = device_name
        self.sensor_device_name = raw_device_data[DEVICE_NAME_KEY]
        self.device_id = device_id
        self.hub_id = hub_id
        self.sub_device_key = sub_device_key
        self.device_type = device_type
        self.raw_device_data = raw_device_data
        self._device = device
        configure_entity_identity(
            self, generate_entity_id(device_type, hub_id, device_id, sub_device_key)
        )
        self._client = client
        self._attrs = _state_attributes(sub_device_data, device_type, sub_device_key)

        # devtype = raw_device_data["devtype"]
        if device_type in GAS_SENSOR_TYPES:
            if sub_device_key == "P1":
                self._device_class = SensorDeviceClass.GAS
            else:
                self._device_class = None
            self._unit = None
            self._state = sub_device_data.get("val")
        elif device_type in SMART_PLUG_TYPES and sub_device_key == "P2":
            self._device_class = SensorDeviceClass.ENERGY
            self._unit = UnitOfEnergy.KILO_WATT_HOUR
            self._state = _display_value(
                sub_device_data, device_type, sub_device_key
            )
        elif device_type in SMART_PLUG_TYPES and sub_device_key == "P3":
            self._device_class = SensorDeviceClass.POWER
            self._unit = UnitOfPower.WATT
            self._state = _display_value(
                sub_device_data, device_type, sub_device_key
            )
        elif sub_device_key == "EE1":
            self._device_class = SensorDeviceClass.ENERGY
            self._unit = UnitOfEnergy.KILO_WATT_HOUR
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
            self._state = _display_float_value(sub_device_data)
        elif device_type in CO2_SENSOR_TYPES:
            if sub_device_key == "P1":
                self._device_class = SensorDeviceClass.TEMPERATURE
                self._unit = UnitOfTemperature.CELSIUS
            elif sub_device_key == "P2":
                self._device_class = SensorDeviceClass.HUMIDITY
                self._unit = PERCENTAGE
            elif sub_device_key == "P3":
                self._device_class = SensorDeviceClass.CO2
                self._unit = CONCENTRATION_PARTS_PER_MILLION
            else:
                self._device_class = SensorDeviceClass.BATTERY
                self._unit = PERCENTAGE
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in ENV_SENSOR_TYPES:
            if sub_device_key == "T":
                self._device_class = SensorDeviceClass.TEMPERATURE
                self._unit = UnitOfTemperature.CELSIUS
            elif sub_device_key == "H":
                self._device_class = SensorDeviceClass.HUMIDITY
                self._unit = PERCENTAGE
            elif sub_device_key == "Z":
                self._device_class = SensorDeviceClass.ILLUMINANCE
                self._unit = LIGHT_LUX
            else:
                self._device_class = SensorDeviceClass.BATTERY
                self._unit = PERCENTAGE
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in TVOC_CO2_SENSOR_TYPES:
            if sub_device_key == "P1":
                self._device_class = SensorDeviceClass.TEMPERATURE
                self._unit = UnitOfTemperature.CELSIUS
            elif sub_device_key == "P2":
                self._device_class = SensorDeviceClass.HUMIDITY
                self._unit = PERCENTAGE
            elif sub_device_key == "P3":
                self._device_class = SensorDeviceClass.CO2
                self._unit = CONCENTRATION_PARTS_PER_MILLION
            elif sub_device_key == "P4":
                self._device_class = SensorDeviceClass.VOLATILE_ORGANIC_COMPOUNDS
                self._unit = CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER
            elif sub_device_key == "P5":
                self._device_class = SensorDeviceClass.BATTERY
                self._unit = PERCENTAGE
            else:
                self._device_class = SensorDeviceClass.VOLTAGE
                self._unit = UnitOfElectricPotential.VOLT
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in DEFED_SENSOR_TYPES:
            if sub_device_key == "T":
                self._device_class = SensorDeviceClass.TEMPERATURE
                self._unit = UnitOfTemperature.CELSIUS
            else:
                self._device_class = SensorDeviceClass.BATTERY
                self._unit = PERCENTAGE
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in NOISE_SENSOR_TYPES:
            if sub_device_key == "P1":
                self._device_class = SensorDeviceClass.SOUND_PRESSURE
                self._unit = UnitOfSoundPressure.DECIBEL
            else:
                self._device_class = None
                self._unit = None
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in SMART_CAMERA_TYPES:
            self.device_name = "Battery"
            self._device_class = SensorDeviceClass.BATTERY
            self._unit = PERCENTAGE
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type == MOTION_SENSOR_PRO and sub_device_key == "P2":
            self._device_class = SensorDeviceClass.ILLUMINANCE
            self._unit = LIGHT_LUX
            self._state = _display_value(
                sub_device_data,
                device_type,
                sub_device_key,
                is_local=getattr(client, "is_local", False),
            )
        elif (
            device_type in ("SL_SC_CM", MOTION_SENSOR_PRO) and sub_device_key == "P3"
        ):
            self._device_class = SensorDeviceClass.BATTERY
            self._unit = PERCENTAGE
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in SMOKE_SENSOR_TYPES and sub_device_key == "P2":
            self._device_class = SensorDeviceClass.BATTERY
            self._unit = PERCENTAGE
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in ELECTRICITY_METER_TYPES and sub_device_key == "EPA":
            self._device_class = SensorDeviceClass.POWER
            self._unit = UnitOfPower.WATT
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in DLT_METER_TYPES:
            if sub_device_key == "EE":
                self._device_class = SensorDeviceClass.ENERGY
                self._unit = UnitOfEnergy.KILO_WATT_HOUR
            else:
                self._device_class = SensorDeviceClass.POWER
                self._unit = UnitOfPower.WATT
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in MODBUS_CONTROLLER_TYPES:
            self._device_class, self._unit = _modbus_sensor_metadata(sub_device_key)
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in AIR_PURIFIER_TYPES:
            if sub_device_key == "RM":
                self._device_class = SensorDeviceClass.ENUM
                self._unit = None
                self._attr_options = list(AIR_PURIFIER_MODES.values())
            elif sub_device_key == "T":
                self._device_class = SensorDeviceClass.TEMPERATURE
                self._unit = UnitOfTemperature.CELSIUS
            elif sub_device_key == "H":
                self._device_class = SensorDeviceClass.HUMIDITY
                self._unit = PERCENTAGE
            elif sub_device_key == "PM":
                self._device_class = SensorDeviceClass.PM25
                self._unit = CONCENTRATION_MICROGRAMS_PER_CUBIC_METER
            elif sub_device_key == "FL":
                self._device_class = SensorDeviceClass.DURATION
                self._unit = UnitOfTime.HOURS
            else:
                self._device_class = None
                self._unit = None
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        elif device_type in GENERIC_CONTROLLER_TYPES and sub_device_key == "P1":
            self._device_class = None
            self._unit = None
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False
            self._state = _display_value(sub_device_data, device_type, sub_device_key)
        else:
            if sub_device_key in ("T", "P1") or (
                device_type in NATURE_TYPES and sub_device_key == "P4"
            ):
                self._device_class = SensorDeviceClass.TEMPERATURE
                self._unit = UnitOfTemperature.CELSIUS
            elif sub_device_key in ("H", "P2"):
                self._device_class = SensorDeviceClass.HUMIDITY
                self._unit = PERCENTAGE
            elif sub_device_key == "Z":
                self._device_class = SensorDeviceClass.ILLUMINANCE
                self._unit = LIGHT_LUX
            elif sub_device_key == "V":
                self._device_class = SensorDeviceClass.BATTERY
                self._unit = PERCENTAGE
            elif sub_device_key == "P5":
                self._device_class = SensorDeviceClass.VOLTAGE
                self._unit = UnitOfElectricPotential.VOLT
            elif sub_device_key == "P3":
                self._device_class = None
                self._unit = CONCENTRATION_PARTS_PER_MILLION
            elif sub_device_key == "P4":
                self._device_class = None
                self._unit = CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER
            elif sub_device_key == DIGITAL_DOORLOCK_BATTERY_EVENT_KEY:
                self.device_name = "Battery"
                self._device_class = SensorDeviceClass.BATTERY
                self._unit = PERCENTAGE
            elif (
                device_type in LOCK_TYPES
                and sub_device_key == DIGITAL_DOORLOCK_OPERATION_EVENT_KEY
            ):
                self.device_name = "Last Operation"
                self._device_class = None
                self._unit = None
            elif (
                device_type in LOCK_TYPES
                and sub_device_key == DIGITAL_DOORLOCK_ALARM_DESCRIPTION_EVENT_KEY
            ):
                self.device_name = "Alarm Description"
                self._device_class = SensorDeviceClass.ENUM
                self._unit = None
            elif (
                device_type in LOCK_TYPES
                and sub_device_key == DIGITAL_DOORLOCK_HISTORY_LOCK_EVENT_KEY
            ):
                self.device_name = "Last Unlock"
                self._device_class = None
                self._unit = None
            else:
                self._unit = None
                self._device_class = None
            self._state = _display_value(sub_device_data, device_type, sub_device_key)

        resolved_name = resolve_sensor_channel_name(
            self.device_name, sub_device_key, device_type
        )
        if resolved_name is not None:
            self._attr_name = resolved_name
        elif device_type in GAS_SENSOR_TYPES:
            if sub_device_key == "P1":
                self._attr_translation_key = (
                    "formaldehyde_concentration"
                    if device_type == "SL_SC_CH"
                    else "gas_concentration"
                )
            else:
                self._attr_translation_key = "alarm_threshold"
        # Otherwise HA supplies the translated class name for this mapped channel.

    @property
    def unit_of_measurement(self):
        """Return the unit of measurement of this entity, if any."""
        return self._unit

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return DeviceInfo(
            identifiers={device_identifier(self.hub_id, self.device_id)},
            name=self.sensor_device_name,
            manufacturer=MANUFACTURER,
            model=self.device_type,
            sw_version=self.raw_device_data[DEVICE_VERSION_KEY],
            **device_via_info(self.raw_device_data, self.hub_id),
        )

    @property
    def device_class(self):
        """Return the device class of this entity."""
        return self._device_class

    @property
    def state(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self):
        """A unique identifier for this entity."""
        return self._attr_unique_id

    async def async_added_to_hass(self) -> None:
        """Register callbacks."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                f"{LIFESMART_SIGNAL_UPDATE_ENTITY}_{self._signal_entity_id}",
                self._update_value,
            )
        )

    async def _update_value(self, data) -> None:
        if data is not None:
            self._state = _display_value(
                data,
                self.device_type,
                self.sub_device_key,
                is_local=getattr(self._client, "is_local", False),
            )
            self._attrs = _state_attributes(data, self.device_type, self.sub_device_key)
            self.schedule_update_ha_state()

    @property
    def extra_state_attributes(self):
        """Return the state attributes."""
        return self._attrs

    @property
    def _signal_entity_id(self):
        """Return the dispatcher signal entity id for this sensor."""
        if self.sub_device_key == DIGITAL_DOORLOCK_ALARM_DESCRIPTION_EVENT_KEY:
            return generate_entity_id(
                self.device_type,
                self.hub_id,
                self.device_id,
                DIGITAL_DOORLOCK_ALARM_EVENT_KEY,
            )
        return self._attr_unique_id


class LifeSmartOpenDevBatterySensor(LifeSmartSensor):
    """Preserve registry identity while sourcing battery state only from OpenDev."""

    _attr_should_poll = False

    def __init__(self, device, raw_device_data, key, data, client, coordinator):
        super().__init__(device, raw_device_data, key, data, client)
        self.coordinator = coordinator

    @property
    def available(self):
        return (super().available and self.coordinator.last_update_success
                and self.device_id in (self.coordinator.data or {}))

    @property
    def state(self):
        observation = (self.coordinator.data or {}).get(self.device_id, {})
        return observation.get("percentage") if self.available else None

    @property
    def extra_state_attributes(self):
        observation = (self.coordinator.data or {}).get(self.device_id, {})
        return {"state_source": "opendev",
                "battery_last_reported": observation.get("reported_at")}

    async def async_added_to_hass(self):
        # Do not subscribe to TCP V updates: val/rv are voltage, not percent.
        self.async_on_remove(self.coordinator.async_add_listener(
            self.async_write_ha_state
        ))

    async def async_update(self):
        await self.coordinator.async_request_refresh()

    async def _update_value(self, data):
        # Even direct callers cannot overwrite the percentage with TCP voltage.
        return


def _display_value(data, device_type=None, sub_device_key=None, *, is_local=False):
    """Return the display value, falling back to raw tenths for temperature."""
    if (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_ALARM_DESCRIPTION_EVENT_KEY
    ):
        return _doorlock_alarm_description(data)
    if (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_HISTORY_LOCK_EVENT_KEY
    ):
        return _doorlock_history_unlock_summary(data)
    if device_type == MOTION_SENSOR_PRO:
        if sub_device_key == "P2":
            # Local reports raw lux; Cloud raw counts are not known to be lux.
            return data.get("val" if is_local else "v")
        if sub_device_key == "P3":
            # Local Hubs report centivolts in val, not battery percentage.
            return battery_percentage(data.get("v"))
    if device_type in VOLTAGE_BATTERY_TYPES and sub_device_key == "V":
        return battery_percentage(data.get("v"))
    if "v" in data:
        return data["v"]
    if device_type in SMART_PLUG_TYPES and sub_device_key in ("P2", "P3"):
        return _display_float_value(data)
    if (
        device_type in CO2_SENSOR_TYPES
        and sub_device_key == "P3"
        or device_type in NOISE_SENSOR_TYPES
    ):
        return data.get("val")
    if device_type in ENV_SENSOR_TYPES and sub_device_key == "Z":
        return data.get("val")
    if device_type in TVOC_CO2_SENSOR_TYPES:
        if sub_device_key == "P3":
            return data.get("val")
        if sub_device_key == "P4":
            return data.get("val") / 1000 if "val" in data else None
    if device_type in ELECTRICITY_METER_TYPES:
        return data.get("val")
    if device_type in DLT_METER_TYPES:
        return _display_float_value(data)
    if device_type in SMART_PLUG_ENERGY_TYPES and sub_device_key == "EE1":
        return _display_float_value(data)
    if device_type in MODBUS_CONTROLLER_TYPES:
        if sub_device_key in ["T", "H"]:
            return data["v"] if "v" in data else data.get("val") / 10
        if sub_device_key in ["PM", "PHM", "SMOKE"]:
            return data.get("val")
        return _display_float_value(data)
    if device_type in AIR_PURIFIER_TYPES:
        if sub_device_key == "RM":
            return AIR_PURIFIER_MODES.get(data.get("val"), f"unknown_{data.get('val')}")
        if sub_device_key in ["PM", "FL", "UV"]:
            return data.get("val")
    if (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_BATTERY_EVENT_KEY
    ):
        return data.get("val")
    if (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_OPERATION_EVENT_KEY
    ):
        return _doorlock_operation_summary(data)
    if device_type in GENERIC_CONTROLLER_TYPES and sub_device_key == "P1":
        return data.get("val")
    if "val" in data:
        return data["val"] / 10
    return None


def _display_float_value(data):
    """Return friendly value, decoding raw IEEE-754 integers when needed."""
    if "v" in data:
        return data["v"]
    if "val" not in data:
        return None
    return _float32_from_int(data["val"])


def _float32_from_int(value):
    """Decode a raw unsigned 32-bit IEEE-754 integer."""
    return struct.unpack("!f", int(value).to_bytes(4, "big", signed=False))[0]


def _is_modbus_sensor_key(sub_device_key):
    """Return true for documented V_485_P sensor IO keys."""
    if sub_device_key in MODBUS_SENSOR_KEYS:
        return True
    return (
        sub_device_key.startswith(("EE", "EP", "EPF", "EF", "EI", "EV"))
        and sub_device_key[-1].isdigit()
        or sub_device_key.startswith("PM")
        and sub_device_key[2:].isdigit()
    )


def _modbus_sensor_metadata(sub_device_key):
    """Return Home Assistant metadata for a V_485_P sensor IO key."""
    if sub_device_key.startswith("EE"):
        return SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR
    if sub_device_key.startswith("EPF"):
        return SensorDeviceClass.POWER_FACTOR, None
    if sub_device_key.startswith("EP"):
        return SensorDeviceClass.POWER, UnitOfPower.WATT
    if sub_device_key.startswith("EF"):
        return SensorDeviceClass.FREQUENCY, UnitOfFrequency.HERTZ
    if sub_device_key.startswith("EI"):
        return SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE
    if sub_device_key.startswith("EV"):
        return SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT
    if sub_device_key == "T":
        return SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS
    if sub_device_key == "H":
        return SensorDeviceClass.HUMIDITY, PERCENTAGE
    if sub_device_key == "PM":
        return SensorDeviceClass.PM25, CONCENTRATION_MICROGRAMS_PER_CUBIC_METER
    if sub_device_key.startswith("PM"):
        return SensorDeviceClass.PM10, CONCENTRATION_MICROGRAMS_PER_CUBIC_METER
    if sub_device_key == "COPPM":
        return SensorDeviceClass.CO, CONCENTRATION_PARTS_PER_MILLION
    if sub_device_key == "CO2PPM":
        return SensorDeviceClass.CO2, CONCENTRATION_PARTS_PER_MILLION
    if sub_device_key == "TVOC":
        return (
            SensorDeviceClass.VOLATILE_ORGANIC_COMPOUNDS,
            CONCENTRATION_MILLIGRAMS_PER_CUBIC_METER,
        )
    if sub_device_key == "PHM":
        return SensorDeviceClass.SOUND_PRESSURE, UnitOfSoundPressure.DECIBEL
    if sub_device_key in ["CH2OPPM", "NH3PPM", "H2SPPM", "SMOKE"]:
        return SensorDeviceClass.GAS, CONCENTRATION_PARTS_PER_MILLION
    if sub_device_key == "O2VOL":
        return SensorDeviceClass.GAS, PERCENTAGE
    return None, None


def _state_attributes(data, device_type=None, sub_device_key=None):
    """Return useful raw attributes for compound LifeSmart sensor values."""
    attrs = {}
    if device_type in GAS_SENSOR_TYPES and sub_device_key == "P1":
        attrs["alarm"] = data.get("type", 0) % 2 == 1
    elif device_type in NOISE_SENSOR_TYPES and sub_device_key == "P1":
        attrs["alarm"] = data.get("type", 0) % 2 == 1
    elif (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_OPERATION_EVENT_KEY
    ):
        attrs.update(_doorlock_operation_attributes(data))
    elif (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_ALARM_DESCRIPTION_EVENT_KEY
    ):
        attrs.update(_doorlock_alarm_attributes(data))
    elif (
        device_type in LOCK_TYPES
        and sub_device_key == DIGITAL_DOORLOCK_HISTORY_LOCK_EVENT_KEY
    ):
        attrs.update(_doorlock_history_unlock_attributes(data))
    elif device_type in GENERIC_CONTROLLER_TYPES and sub_device_key == "P1":
        attrs.update(_generic_controller_config_attributes(data))
    elif device_type in SMART_CAMERA_TYPES and sub_device_key == "V":
        attrs["voltage"] = data.get("val")
    elif device_type == MOTION_SENSOR_PRO and sub_device_key == "P3":
        raw = data.get("val")
        if type(raw) is int and raw >= 0:
            attrs["battery_voltage"] = raw / 100

    if "val" in data:
        attrs["raw"] = data["val"]
    return attrs


def _doorlock_alarm_attributes(data):
    """Build decoded alarm attributes for digital door lock alarm reports."""
    val = _doorlock_alarm_value(data)
    return {
        "error_alarm": bool(val & (1 << 0)),
        "duress_alarm": bool(val & (1 << 1)),
        "lock_pick_alarm": bool(val & (1 << 2)),
        "mechanical_key_alarm": bool(val & (1 << 3)),
        "low_battery_alarm": bool(val & (1 << 4)),
        "exception_alarm": bool(val & (1 << 5)),
        "doorbell": bool(val & (1 << 6)),
        "fire_alarm": bool(val & (1 << 7)),
        "intrusion_alarm": bool(val & (1 << 8)),
        "keep_open": bool(val & (1 << 10)),
        "factory_reset_alarm": bool(val & (1 << 11)),
    }


def _doorlock_alarm_description(data):
    """Return a readable digital door lock alarm description."""
    active = [
        description
        for key, description in DOORLOCK_ALARM_DESCRIPTIONS.items()
        if _doorlock_alarm_attributes(data)[key]
    ]
    return ", ".join(active) if active else "Normal"


def _doorlock_alarm_value(data):
    """Return the raw digital door lock alarm bitfield."""
    return data.get("val", data.get("v", 0))


DOORLOCK_UNLOCKING_METHODS = {
    1: "Password",
    2: "Fingerprint",
    3: "NFC",
    4: "Mechanical key",
    5: "Remote unlocking",
    6: "One-button opening",
    7: "APP",
    8: "Bluetooth unlocking",
    9: "Manual unlock",
    15: "Error",
}


def _doorlock_history_unlock_attributes(data):
    """Decode documented digital door lock last unlock fields."""
    return {
        "unlocking_method": _doorlock_history_unlock_method(data),
        "unlocking_user": _doorlock_history_unlock_user(data),
    }


def _doorlock_history_unlock_summary(data):
    """Return a readable digital door lock last unlock summary."""
    attrs = _doorlock_history_unlock_attributes(data)
    return f"Unlock with {attrs['unlocking_method']} by user {attrs['unlocking_user']}"


def _doorlock_history_unlock_method(data):
    """Return the unlock method label from a HISLK value."""
    return DOORLOCK_UNLOCKING_METHODS.get(
        _doorlock_history_unlock_method_code(data), "Undefined"
    )


def _doorlock_history_unlock_method_code(data):
    """Return the unlock method code from a HISLK value."""
    return (_doorlock_history_unlock_value(data) >> 12) & 0xF


def _doorlock_history_unlock_user(data):
    """Return the unlock user id from a HISLK value."""
    return _doorlock_history_unlock_value(data) & 0xFFF


def _doorlock_history_unlock_value(data):
    """Return the raw digital door lock last-unlock value."""
    return data.get("val", data.get("v", 0))


GENERIC_CONTROLLER_WORKING_MODES = {
    0: "free",
    2: "two_wire_curtain",
    4: "three_wire_curtain",
    6: "dc_motor",
    8: "three_way_switch",
    10: "three_way_switch_rocker",
}


def _generic_controller_config_attributes(data):
    """Decode documented SL_P/SL_JEMA P1 configuration fields."""
    val = data.get("val")
    if val is None:
        return {}

    working_mode = (val >> 24) & 0xE
    return {
        "software_configured": bool((val >> 31) & 1),
        "working_mode": GENERIC_CONTROLLER_WORKING_MODES.get(
            working_mode, f"unknown_{working_mode}"
        ),
        "working_mode_raw": working_mode,
        "inching": bool((val >> 24) & 1),
        "ctrl1_enabled": bool((val >> 16) & 1),
        "ctrl2_enabled": bool((val >> 17) & 1),
        "ctrl3_enabled": bool((val >> 18) & 1),
        "auto_close_delay": val & 0xFFFF,
        "auto_close_config": val & 0x7FFFF,
    }


def _doorlock_operation_attributes(data):
    """Decode documented digital door lock operation record fields."""
    val = data.get("val")
    if val is None:
        return {}

    record_type = None
    user_id_raw = None
    user_flag = None
    value_length = _doorlock_operation_value_length(data)
    if value_length == 8:
        record_type = val
    elif value_length == 24:
        record_type = (val >> 16) & 0xFF
        user_id_raw = val & 0xFFFF
    else:
        record_type = (val >> 24) & 0xFF
        user_id_raw = (val >> 8) & 0xFFFF
        user_flag = val & 0xFF

    attrs = {"record_type": record_type}
    if user_id_raw is not None:
        attrs["user_id_raw"] = user_id_raw
    if user_flag is not None:
        attrs["user_flag"] = user_flag
        attrs["user_role"] = _doorlock_operation_user_role(user_flag)
    return attrs


def _doorlock_operation_summary(data):
    """Return a human-readable digital door lock operation record summary."""
    attrs = _doorlock_operation_attributes(data)
    record_type = attrs.get("record_type")
    if record_type is None:
        return None

    summary = f"Operation type {record_type}"
    user_id_raw = attrs.get("user_id_raw")
    if user_id_raw is not None:
        return f"{summary} by user id {user_id_raw}"
    return None


def _humanize_token(value):
    """Convert internal snake_case tokens into human-readable labels."""
    return str(value).replace("_", " ")


def _doorlock_operation_value_length(data):
    """Return documented operation value bit length."""
    type_value = data.get("type")
    if type_value == 0x4E:
        return 8
    if type_value in [0x5E, 0x6E]:
        return 24
    if type_value == 0x7E:
        return 32

    val = data.get("val", 0)
    if val <= 0xFF:
        return 8
    if val <= 0xFFFFFF:
        return 24
    return 32


def _doorlock_operation_user_role(user_flag):
    """Return documented operation record user role from low two bits."""
    match user_flag & 0b11:
        case 0b11:
            return "administrator"
        case 0b01:
            return "common_user"
        case 0b00:
            return "deleted_user"
        case _:
            return "unknown"
