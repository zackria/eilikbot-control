import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eilikbot import live as sensors  # noqa: E402
from eilikbot.errors import ProtocolError  # noqa: E402


class DecodeTests(unittest.TestCase):
    def records(self):
        data = bytearray(sensors.LENGTH)
        for index in range(4):
            data[index * 32] = index + 1
        return data

    def test_held_pad_and_its_press_time(self):
        data = self.records()
        data[64 + 9] = 2
        struct.pack_into("<I", data, 64 + 12, 1234)
        result = sensors.decode(bytes(data))
        self.assertEqual([s["pressed"] for s in result], [False, False, True, False])
        self.assertEqual(result[2]["stamp"], 1234)

    def test_positions_come_from_offset_six_of_each_record(self):
        data = bytearray(sensors.SERVO_LENGTH)
        for index, value in enumerate((1100, 950, 1450, 1460)):
            struct.pack_into("<H", data, index * 38 + 6, value)
        self.assertEqual(sensors.decode_positions(bytes(data)),
                         {"right": 1100, "left": 950, "base": 1450, "head": 1460})

    def test_stock_firmware_reply_is_rejected(self):
        with self.assertRaises(ProtocolError):
            sensors.decode(b"\xff" * sensors.LENGTH)


if __name__ == "__main__":
    unittest.main()
