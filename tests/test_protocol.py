import struct
import unittest
from unittest.mock import patch

from eilikbot import appchannel, device, protocol
from eilikbot.errors import ProtocolError


class Port:
    def __init__(self, data):
        self.data = bytearray(data)

    def read(self, count):
        # Model USB delivering fragmented packets.
        result = bytes(self.data[:min(count, 2)])
        del self.data[:len(result)]
        return result


class ProtocolTests(unittest.TestCase):
    def test_normal_fragmented_and_consecutive_frames(self):
        port = Port(b'noise' + protocol.build_frame(0xA2, b'\x01') + protocol.build_frame(1, b'info'))
        self.assertEqual(protocol.read_frame(port), (0xA2, b'\x01'))
        self.assertEqual(protocol.read_frame(port), (1, b'info'))

    def test_app_header_length_convention(self):
        data = b'\x8f' + bytes(25)
        body = struct.pack('<HB', len(data) + 3, 0x50) + data
        port = Port(protocol.APP_HEADER + body + bytes([protocol.checksum(body)]))
        self.assertEqual(protocol.read_frame(port), (0x50, data))

    def test_corrupt_checksum_rejected(self):
        frame = bytearray(protocol.build_frame(1, b'ok'))
        frame[-1] ^= 1
        with self.assertRaises(ProtocolError):
            protocol.read_frame(Port(frame))

    def test_partial_length_rejected(self):
        with self.assertRaises(ProtocolError):
            protocol.read_frame(Port(protocol.HEADER + b'\x04'), timeout=0.005)

    def test_ack_does_not_mean_motion(self):
        with patch.object(device, 'transact', return_value=(0xA2, b'\x01')), \
             patch.object(device, 'current_positions', return_value={1: 1200}), \
             patch.object(device.time, 'monotonic', side_effect=[0, 2]):
            with self.assertRaisesRegex(ProtocolError, 'target not reached'):
                device.set_targets(None, {1: 1250})

    def test_face_slot_does_not_apply_motion(self):
        frame = appchannel.app_main_frame(1, 1, 0, slot=1100023)
        self.assertEqual(frame[19], 0x10)

    def test_invalid_targets_do_not_send(self):
        with patch.object(device, 'transact') as send:
            with self.assertRaises(ValueError):
                device.set_targets(None, {2: 595})
            send.assert_not_called()


if __name__ == '__main__':
    unittest.main()
