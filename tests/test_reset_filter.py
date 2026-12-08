"""reset_filter() resets the air filter operating time and acknowledges the filter alarm."""

import asyncio

import pytest

from flexit_bacnet import FlexitBACnet
from flexit_bacnet.bacnet import ObjectType, PropertyError, ReadValue

UNKNOWN_OBJECT = PropertyError(1, 31)

OPERATING_TIME = (ObjectType.ANALOG_VALUE, 285)
ACKNOWLEDGE = (ObjectType.MULTI_STATE_VALUE, 341)


class _Client:
    """Fake BACnet client. Gives present values from `values` and unknown-object errors for all other objects."""

    def __init__(self, serial: str, values: dict):
        self.serial = serial
        self.values = values
        self.writes = []

    async def read_multiple(self, device_properties):
        state = {}
        for p in device_properties:
            if p.object_type == ObjectType.DEVICE:
                state[p.object_identifier] = [
                    (ReadValue.OBJECT_NAME, "HvacFnct21y_A"),
                    (ReadValue.DESCRIPTION, self.serial),
                ]
            else:
                state[p.object_identifier] = [
                    (value, self.values.get(p.object_identifier, UNKNOWN_OBJECT)
                     if value == ReadValue.PRESENT_VALUE else UNKNOWN_OBJECT)
                    for value in p.read_values
                ]
        return state

    async def write(self, device_property, value):
        self.writes.append((device_property.object_identifier, value))


def _reset_filter(values: dict, serial: str = "800220-000000"):
    device = FlexitBACnet("127.0.0.1", 2)
    device.bacnet = _Client(serial, values)
    asyncio.run(device.update())
    asyncio.run(device.reset_filter())

    return device.bacnet.writes


@pytest.mark.parametrize("serial", ["800220-000000", "800481-000000"])  # Nordic CL4, EcoNordic WH4
def test_filter_alarm_is_acknowledged_after_resetting_operating_time(serial):
    writes = _reset_filter({(ObjectType.ANALOG_VALUE, 130): 1020.0}, serial)

    assert writes == [(OPERATING_TIME, 0.0), (ACKNOWLEDGE, 2)]


@pytest.mark.parametrize(
    "alarm_code",
    [
        0.0,  # no maintenance alarm
        1021.0,  # another maintenance alarm
        UNKNOWN_OBJECT,  # unit without the alarm object
    ],
)
def test_only_operating_time_is_reset_without_filter_alarm(alarm_code):
    writes = _reset_filter({(ObjectType.ANALOG_VALUE, 130): alarm_code})

    assert writes == [(OPERATING_TIME, 0.0)]


def test_reset_filter_requires_update_first():
    device = FlexitBACnet("127.0.0.1", 2)
    device.bacnet = _Client("800220-000000", {})

    with pytest.raises(Exception, match="update"):
        asyncio.run(device.reset_filter())

    assert device.bacnet.writes == []
