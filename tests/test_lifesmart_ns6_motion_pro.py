import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import LIGHT_LUX, PERCENTAGE

from custom_components.lifesmart import binary_sensor, sensor, switch
from custom_components.lifesmart.lifesmart_client_local import (
    LocalLifeSmartClient,
    decode_payload,
    find_first,
    FrameBuffer,
)
from custom_components.lifesmart.runtime_data import LifeSmartRuntimeData
from tests.test_sensor_module import make_device


def test_local_ns6_and_motion_pro_entities():
    async def scenario():
        client = LocalLifeSmartClient("192.0.2.10", 8888, "admin")
        client._hub_id = "HUB1"
        client._base_node = "node/base"
        client._agent_node = "node/HUB1/me"
        client._send = AsyncMock()
        client._read_until = AsyncMock(return_value=[{
            "eps": {
                "PANEL": {
                    "cls": "SL_SW_NS6",
                    "_chd": {"m": {"_chd": {
                        f"P{i}": {"type": 128, "val": 0} for i in range(1, 8)
                    }}},
                },
                "MOTION": {
                    "cls": "SL_BP_MZ",
                    "_chd": {"m": {"_chd": {
                        "P1": {"type": 128, "val": 0},
                        "P2": {"type": 95, "val": 41},
                        "P3": {"type": 11, "val": 300},
                        "M": {"type": 128, "val": 0},
                    }}},
                },
            }
        }])
        devices = await client.get_all_device_async()
        entry = SimpleNamespace(
            runtime_data=LifeSmartRuntimeData(client=client, devices=devices)
        )

        switches, binary_sensors, sensors = [], [], []
        await switch.async_setup_entry(None, entry, switches.extend)
        await binary_sensor.async_setup_entry(None, entry, binary_sensors.extend)
        await sensor.async_setup_entry(None, entry, sensors.extend)

        assert [entity.sub_device_key for entity in switches] == [
            f"P{i}" for i in range(1, 7)
        ]
        assert len(binary_sensors) == 1
        motion = binary_sensors[0]
        assert motion.unique_id == "binary_sensor.sl_bp_mz_hub1_motion_p1"
        assert motion.device_class == BinarySensorDeviceClass.MOTION
        assert motion.is_on is False
        assert motion.name is None

        assert len(sensors) == 2
        lux, battery = sensors
        assert lux.unique_id == "sensor.sl_bp_mz_hub1_motion_p2"
        assert lux.device_class == SensorDeviceClass.ILLUMINANCE
        assert lux.unit_of_measurement == LIGHT_LUX
        assert lux.state == 41
        assert lux.name is None
        assert battery.unique_id == "sensor.sl_bp_mz_hub1_motion_p3"
        assert battery.device_class == SensorDeviceClass.BATTERY
        assert battery.unit_of_measurement == PERCENTAGE
        assert battery.state is None
        assert battery.extra_state_attributes["battery_voltage"] == 3.0

        for entity in (motion, lux, battery):
            entity.schedule_update_ha_state = lambda: None
        events = client._events_from_message({"_schg": {
            "hub/me/ep/MOTION/m/P1": {"chg": {"val": 1}},
            "hub/me/ep/MOTION/m/P2": {"chg": {"val": 169}},
            "hub/me/ep/MOTION/m/P3": {"chg": {"val": 301}},
        }})
        assert [event["idx"] for event in events] == ["P1", "P2", "P3"]
        await motion._update_state(events[0])
        await lux._update_value(events[1])
        await battery._update_value(events[2])
        assert motion.is_on is True
        await motion._update_state({**events[0], "val": 0})
        assert motion.is_on is False
        assert lux.state == 169
        assert battery.state is None
        assert battery.extra_state_attributes["battery_voltage"] == 3.01
        for value, expected in ((0, 0), (75, 75), (101, None), (True, None)):
            await battery._update_value({**events[2], "v": value})
            assert battery.state == expected

        client._send.reset_mock()
        for entity in switches:
            entity.async_schedule_update_ha_state = lambda: None
            await entity.async_turn_on()
            await entity.async_turn_off()
        commands = []
        for call in client._send.await_args_list:
            frames = FrameBuffer()
            frames.feed(call.args[0])
            payload = decode_payload(frames.pop())
            commands.append((
                find_first(payload, "devid"), find_first(payload, "key"),
                find_first(payload, "val"),
            ))
        assert commands == [
            ("PANEL", f"P{i}", state)
            for i in range(1, 7)
            for state in (1, 0)
        ]

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("is_local", "initial", "update", "initial_lux", "updated_lux"),
    [
        (True, {"val": 41, "v": 410}, {"val": 0, "v": 10}, 41, 0),
        (True, {"v": 41}, {"val": 169}, None, 169),
        (False, {"val": 410, "v": 41}, {"val": 10, "v": 0}, 41, 0),
        (False, {"v": 41}, {"v": 169}, 41, 169),
        (False, {"val": 410}, {"val": 1690}, None, None),
    ],
)
def test_motion_pro_lux_uses_source_specific_field(
    is_local, initial, update, initial_lux, updated_lux
):
    async def scenario():
        raw = make_device("SL_BP_MZ", {"P2": initial})
        entry = SimpleNamespace(
            runtime_data=LifeSmartRuntimeData(
                client=SimpleNamespace(is_local=is_local), devices=[raw]
            )
        )
        sensors = []
        await sensor.async_setup_entry(None, entry, sensors.extend)

        (lux,) = sensors
        assert lux.device_class == SensorDeviceClass.ILLUMINANCE
        assert lux.unit_of_measurement == LIGHT_LUX
        assert lux.state == initial_lux

        lux.schedule_update_ha_state = lambda: None
        await lux._update_value(update)
        assert lux.state == updated_lux

    asyncio.run(scenario())
