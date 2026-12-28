import argparse
import contextlib
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from eilikbot import catalog, device
from eilikbot.cli import info as commands
from eilikbot.control import decode_telemetry
from eilikbot.errors import ProtocolError


class DiagnosticTests(unittest.TestCase):
    def test_live_identity_decodes_as_model_and_version(self):
        info = bytes.fromhex('55 34 34 34 32 34 09 01 31 31 36 38 5b 92 01 00 0d 00 00 00')
        self.assertEqual(device.firmware_identity(info), {'model': 103003, 'firmware': 13})

    def test_short_identity_is_not_guessed(self):
        with self.assertRaises(ProtocolError):
            device.firmware_identity(bytes(19))

    def test_bundled_six_byte_servo_records(self):
        data = b'\x04' + b''.join(struct.pack('<BBHH', sid, 1, 1500+sid, 0)
                                    for sid in range(1, 5))
        result = decode_telemetry(data)
        self.assertEqual(result[4]['position'], 1504)
        self.assertIsNone(result[4]['extra'])

    def test_default_diagnostic_only_reads_info_and_positions(self):
        info = bytes(12) + struct.pack('<II', 103003, 13) + bytes(14)
        positions = b'\x04' + b''.join(struct.pack('<BH', sid, 1500)
                                         for sid in range(1, 5))
        port = MagicMock()
        port.__enter__.return_value = port
        with tempfile.TemporaryDirectory() as folder:
            catalog = Path(folder) / 'catalog.json'
            catalog.write_text(json.dumps({'info': {'model': '103003', 'latest_firmware': 9}}))
            output = Path(folder) / 'report.json'
            args = argparse.Namespace(port=None, control=False, legacy=False,
                                      file=str(catalog), out=str(output))
            with patch.object(commands, 'open_port', return_value=port), \
                 patch.object(commands, 'transact', side_effect=[(1, info)]) as tx, \
                 patch.object(device, 'transact', side_effect=[(0xA1, positions)]) as read, \
                 contextlib.redirect_stdout(io.StringIO()):
                commands.cmd_servo_diagnose(args)
            self.assertEqual([call.args[1] for call in tx.call_args_list + read.call_args_list], [1, 0xA1])
            report = json.loads(output.read_text())
            self.assertFalse(report['firmware_matches_catalog'])
            self.assertFalse(report['servo_targets_sent'])
            self.assertFalse(report['movement_verified'])
            self.assertEqual(report['device']['firmware'], 13)

    def test_missing_catalog_is_reported_as_unknown(self):
        self.assertIsNone(catalog.catalog_identity('/nonexistent/eilik-catalog.json'))


if __name__ == '__main__':
    unittest.main()
