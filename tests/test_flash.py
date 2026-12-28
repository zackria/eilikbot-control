import struct
import unittest

from eilikbot.protocol import build_frame
from eilikbot.errors import ProtocolError
from tools import flash


def image(size=1000, stack=0x2000B000, reset=0x0800D205):
    return struct.pack("<II", stack, reset) + bytes(size - 8)


class FakePort:
    def __init__(self, replies):
        self.replies, self.sent, self.buffer = list(replies), [], b""

    def reset_input_buffer(self):
        self.buffer = b""

    def write(self, frame):
        self.sent.append(frame)
        sub = frame[6]
        if frame[5] == 0x05 and sub != 0x02:
            self.buffer = self.replies.pop(0)

    def flush(self):
        pass

    def read(self, count):
        out, self.buffer = self.buffer[:count], self.buffer[count:]
        return out


class FlashTests(unittest.TestCase):
    def test_xor_round_trip_and_key(self):
        self.assertEqual(flash.xor(b"\x00\x00\x00\x00"), b"\x80\x01\x80\x01")
        self.assertEqual(flash.xor(flash.xor(image())), image())

    def test_rejects_wrong_layouts(self):
        self.assertIsNone(flash.vector_problem(image()))
        self.assertIn("reset", flash.vector_problem(image(reset=0x08000205)))
        self.assertIn("reset", flash.vector_problem(image(reset=0x0800D204)))
        self.assertIn("stack", flash.vector_problem(image(stack=0x20010000)))
        self.assertIn("large", flash.vector_problem(image(size=0x32001)))

    def test_transfer_frames(self):
        ok = [build_frame(0x05, b"\x01"), build_frame(0x05, b"\x03\x01")]
        port = FakePort(ok)
        wire = flash.xor(image())
        flash.transfer(port, wire, pause=0)
        self.assertEqual(port.sent[0], build_frame(
            0x05, b"\x01" + struct.pack("<IB", 1000, ~sum(wire) & 0xFF)))
        chunks = port.sent[1:-1]
        self.assertEqual([struct.unpack_from("<i", f, 7)[0] for f in chunks],
                         [256, 512, 768, 1000])
        self.assertEqual(b"".join(f[11:-1] for f in chunks), wire)
        self.assertEqual(port.sent[-1], build_frame(0x05, b"\x03"))

    def test_accepts_captured_bootloader_reply(self):
        port = FakePort([])
        port.buffer = bytes.fromhex("aaaaaa0500050100")
        self.assertEqual(flash.read_reply(port, 0x05, 0.1), (0x05, b"\x01"))

    def test_rejected_commit_raises(self):
        port = FakePort([build_frame(0x05, b"\x01"), build_frame(0x05, b"\x03\x00")])
        with self.assertRaises(ProtocolError):
            flash.transfer(port, flash.xor(image()), pause=0)


if __name__ == "__main__":
    unittest.main()
