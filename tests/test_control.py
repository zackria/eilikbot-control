import struct
import unittest
from unittest.mock import Mock, patch

from eilikbot import device
from eilikbot.cli import servos
from eilikbot.control import ServoControl, control_check, decode_telemetry, servo_records
from eilikbot.errors import ProtocolError


class ControlTests(unittest.TestCase):
    def test_uint32_multiply_before_division(self):
        # Unlimited Python multiplication produces a different quotient.
        self.assertEqual(control_check(0x12345678, 0x12345678, 0xFEDCBA98), 138)

    def test_check_matches_recorded_hardware_reply(self):
        self.assertEqual(control_check(0x42499743, 1, 0x21667013), 0x50)

    def test_divisor_wrap_rejected(self):
        with self.assertRaises(ValueError):
            control_check(0xFFFFFFFF, 1, 1)

    def test_telemetry_decodes_recorded_hardware_data(self):
        data = bytes.fromhex('04 01 01 cb 04 00 00 00 02 01 53 02 00 00 00 '
                             '03 01 e4 05 01 00 00 04 01 d7 05 00 00 00')
        result = decode_telemetry(data)
        self.assertEqual({sid: item['position'] for sid, item in result.items()},
                         {1: 1227, 2: 595, 3: 1508, 4: 1495})

    def test_invalid_telemetry_rejected(self):
        with self.assertRaises(ProtocolError):
            decode_telemetry(bytes(29))

    def test_records_include_enable_and_timing(self):
        self.assertEqual(servo_records({4: 1525}),
                         bytes([1]) + struct.pack('<BBHHBBB', 4, 1, 1525, 1000, 20, 20, 1))

    def test_multiple_records_preserve_nine_byte_stride_and_position_mode(self):
        data = servo_records({3: 1540, 4: 1535})
        self.assertEqual(len(data), 19)
        self.assertEqual(data[0], 2)
        self.assertEqual(data[1], 3)
        self.assertEqual(data[10], 4)
        self.assertEqual(data[9], 1)
        self.assertEqual(data[18], 1)

    def test_out_of_range_record_rejected(self):
        with self.assertRaises(ValueError):
            servo_records({2: 595})

    def test_zero_feedback_prevents_move(self):
        session = ServoControl(Mock())
        session.telemetry = Mock(return_value={sid: {'position': 0} for sid in range(1, 5)})
        session.request = Mock()
        with self.assertRaisesRegex(ProtocolError, 'zero servo feedback'):
            session.move({4: 1525})
        session.request.assert_not_called()

    def test_handshake_retried_when_first_frame_only_switches_state(self):
        session = ServoControl(Mock())
        session.request = Mock(side_effect=[ProtocolError('timeout'), struct.pack('<I', 5)])
        session.telemetry = Mock()
        session.connect()
        self.assertEqual(session.robot, 5)
        self.assertEqual(session.request.call_count, 2)

    def test_ack_without_feedback_change_is_failure(self):
        session = ServoControl(Mock())
        session.request = Mock(return_value=b'')
        session.positions = Mock(return_value={4: 1495})
        with patch('eilikbot.control.time.monotonic', side_effect=[0, 3]):
            with self.assertRaisesRegex(ProtocolError, 'target not reached'):
                session.move({4: 1525})


if __name__ == '__main__':
    unittest.main()


class CommandSafetyTests(unittest.TestCase):
    def test_direct_zero_feedback_prevents_write(self):
        with patch.object(device, 'current_positions', return_value={i: 0 for i in range(1, 5)}), \
             patch.object(device, 'transact') as send:
            with self.assertRaisesRegex(ProtocolError, 'zero servo feedback'):
                device.set_targets(None, {4: 1525})
            send.assert_not_called()

    def test_nudge_preserves_original_failure_when_restore_also_fails(self):
        import argparse
        import contextlib
        import io
        port = Mock()
        port.__enter__ = Mock(return_value=port)
        port.__exit__ = Mock(return_value=False)
        original = ProtocolError('original movement failure')
        args = argparse.Namespace(port=None, id=4, delta=30, back=True, backend='direct')
        with patch.object(servos, 'open_port', return_value=port), \
             patch.object(servos, 'current_positions', return_value={4: 1495}), \
             patch.object(servos, 'set_targets', side_effect=[original, ProtocolError('restore failure')]), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(ProtocolError) as raised:
                servos.cmd_nudge(args)
        self.assertIs(raised.exception, original)
