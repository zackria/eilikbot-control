"""Live readings: motor positions, touch sensors and the power button.

The custom firmware (tools/patch_firmware.py) lets command 0x21 read the records
it keeps in RAM. Unlike the position command 0xA1, this does not put the robot
into laptop mode. Stock firmware returns unrelated flash, which is rejected.

Button record (32 bytes): +0 id, +9 state, +12 u32 time the last press began.
Servo record (38 bytes): +6 u16 position, 0 while the motors are unpowered.
"""
import struct

from eilikbot.errors import ProtocolError
from eilikbot.joints import IDS

MAGIC, RECORD = 0x0800, 32
# In record order. Which touch pad is on the head, belly or back is not yet known.
NAMES = ["Power button", "Touch 1", "Touch 2", "Touch 3"]
LENGTH = RECORD * len(NAMES)
PRESSED = (2, 5)  # held, and held long enough to count as a long press
SERVO_MAGIC, SERVO_RECORD = 0x0900, 38
SERVO_LENGTH = SERVO_RECORD * len(IDS)


def decode(data):
    if len(data) != LENGTH or [data[i * RECORD] for i in range(len(NAMES))] != [1, 2, 3, 4]:
        raise ProtocolError("live readings need the custom firmware (see FIRMWARE.md)")
    return [{"name": name,
             "pressed": data[i * RECORD + 9] in PRESSED,
             "stamp": struct.unpack_from("<I", data, i * RECORD + 12)[0]}  # changes on every press
            for i, name in enumerate(NAMES)]


def decode_positions(data):
    """{joint: position} from the four servo records, in ID order."""
    if len(data) != SERVO_LENGTH:
        raise ProtocolError("short servo reading from the robot")
    return {joint: struct.unpack_from("<H", data, (number - 1) * SERVO_RECORD + 6)[0]
            for joint, number in IDS.items()}


class Monitor:
    """Keeps one connection open while the robot is being watched."""

    def __init__(self, link_factory):
        self.link_factory, self.link = link_factory, None

    def read(self):
        try:
            self.link = self.link or self.link_factory()
            sensors = decode(self.link.read_memory(MAGIC, LENGTH))  # checks the firmware
            return {"sensors": sensors,
                    "pose": decode_positions(self.link.read_memory(SERVO_MAGIC, SERVO_LENGTH))}
        except Exception:
            self.close()
            raise

    def close(self):
        link, self.link = self.link, None
        if link:
            link.close()
