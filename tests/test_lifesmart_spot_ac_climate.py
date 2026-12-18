import asyncio

from custom_components.lifesmart.const import IR_CATEGORY_AC
from custom_components.lifesmart.spotac_climate import LifeSmartSPOTACClimate


class FakeACClient:
    def __init__(self, ac_codes):
        self.ac_codes = ac_codes
        self.get_ac_codes_calls = []
        self.sent_ir_codes = []
        self.send_ir_ackey_calls = []

    async def get_ac_codes_async(
        self, category, brand, idx, key, power, mode, temp, wind, swing
    ):
        self.get_ac_codes_calls.append(
            {
                "category": category,
                "brand": brand,
                "idx": idx,
                "key": key,
                "power": power,
                "mode": mode,
                "temp": temp,
                "wind": wind,
                "swing": swing,
            }
        )
        return self.ac_codes

    async def send_ir_code_async(self, hub_id, device_id, ir_code):
        self.sent_ir_codes.append((hub_id, device_id, ir_code))

    async def send_ir_ackey_async(
        self, agt, ai, me, category, brand, key, idx, power, mode, temp, wind, swing
    ):
        self.send_ir_ackey_calls.append(
            {
                "agt": agt,
                "ai": ai,
                "me": me,
                "category": category,
                "brand": brand,
                "key": key,
                "idx": idx,
                "power": power,
                "mode": mode,
                "temp": temp,
                "wind": wind,
                "swing": swing,
            }
        )
        return {"code": 0}


def make_spot_ac(ac_codes, ac_info=None):
    client = FakeACClient(ac_codes)
    climate = LifeSmartSPOTACClimate(
        ha_device=None,
        raw_device_data={
            "name": "SPOT",
            "devtype": "SL_SPOT",
            "agt": "HUB1",
            "me": "SPOT1",
            "ver": "1.0",
        },
        client=client,
        ac_info=ac_info
        or {"category": IR_CATEGORY_AC, "brand": "aux", "idx": "33.irxs"},
    )
    return climate, client


def test_spot_ac_gets_ir_code_from_api_and_sends_it():
    climate, client = make_spot_ac({"data": "API_IR_CODE"})

    asyncio.run(
        climate._send_ac_command(
            key="temp",
            power=0,
            mode=1,
            temp=24,
            wind=0,
            swing=0,
        )
    )

    assert client.get_ac_codes_calls == [
        {
            "category": IR_CATEGORY_AC,
            "brand": "aux",
            "idx": "33.irxs",
            "key": "temp",
            "power": 0,
            "mode": 1,
            "temp": 24,
            "wind": 0,
            "swing": 0,
        }
    ]
    assert client.sent_ir_codes == [("HUB1", "SPOT1", "API_IR_CODE")]


def test_spot_ac_accepts_list_code_response_from_api():
    climate, client = make_spot_ac([{"data": "API_LIST_IR_CODE"}])

    asyncio.run(
        climate._send_ac_command(
            key="power",
            power=0,
            mode=1,
            temp=25,
            wind=0,
            swing=0,
        )
    )

    assert client.sent_ir_codes == [("HUB1", "SPOT1", "API_LIST_IR_CODE")]


def test_spot_ac_prefers_sendackeys_when_remote_id_configured():
    climate, client = make_spot_ac(
        {"data": "API_IR_CODE"},
        ac_info={
            "category": IR_CATEGORY_AC,
            "brand": "tcl",
            "idx": "99.irxs",
            "ai": "AI_IR_SPOT1_1",
        },
    )

    asyncio.run(
        climate._send_ac_command(
            key="power",
            power=1,
            mode=1,
            temp=25,
            wind=0,
            swing=0,
        )
    )

    assert client.send_ir_ackey_calls == [
        {
            "agt": "HUB1",
            "ai": "AI_IR_SPOT1_1",
            "me": "SPOT1",
            "category": IR_CATEGORY_AC,
            "brand": "tcl",
            "key": "power",
            "idx": "99.irxs",
            "power": 1,
            "mode": 1,
            "temp": 25,
            "wind": 0,
            "swing": 0,
        }
    ]
    assert client.get_ac_codes_calls == []
    assert client.sent_ir_codes == []


def test_spot_ac_power_flag_is_one_when_on_and_zero_when_off():
    climate, client = make_spot_ac({"data": "API_IR_CODE"})
    climate.async_write_ha_state = lambda: None

    asyncio.run(climate.async_turn_on())
    asyncio.run(climate.async_set_temperature(temperature=26))
    asyncio.run(climate.async_turn_off())
    asyncio.run(climate.async_set_temperature(temperature=24))

    assert [call["power"] for call in client.get_ac_codes_calls] == [1, 1, 0, 0]
    assert [call["key"] for call in client.get_ac_codes_calls] == [
        "power",
        "temp",
        "power",
        "temp",
    ]
