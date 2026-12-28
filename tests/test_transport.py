import contextlib
import io
import os
import unittest
from unittest.mock import patch

from eilikbot import font, screen, transport
from eilikbot.cli import info

IOREG = """
+-o Hub  <class IOUSBHostDevice>
  |   "idVendor" = 1452
  |   "idProduct" = 1
  +-o Eilik  <class IOUSBHostDevice>
    |   "idProduct" = 394
    |   "idVendor" = 10473
    +-o IOSerialBSDClient
          "IOCalloutDevice" = "/dev/cu.usbmodem1"
"""


class TransportTests(unittest.TestCase):
    def test_finds_the_robot_in_ioreg_output(self):
        self.assertEqual(transport.parse_ioreg(IOREG),
                         [("/dev/cu.usbmodem1", transport.VID, transport.PID)])

    def test_serial_port_over_a_pseudo_terminal(self):
        robot, host = os.openpty()
        self.addCleanup(os.close, robot)
        self.addCleanup(os.close, host)
        with transport.SerialPort(os.ttyname(host), timeout=0.05) as port:
            binary = bytes(range(256))  # raw mode must not translate any byte
            port.write(binary)
            self.assertEqual(os.read(robot, 512), binary)
            os.write(robot, binary)
            self.assertEqual(port.read(256), binary)
            self.assertEqual(port.read(1), b"")


class PortsCommandTests(unittest.TestCase):
    def test_ports_marks_the_robot(self):
        out = io.StringIO()
        with patch.object(info, "list_ports", return_value=[("/dev/x", transport.VID, transport.PID)]), \
             contextlib.redirect_stdout(out):
            info.cmd_ports(None)
        self.assertIn("<-- Eilik", out.getvalue())


class FontTests(unittest.TestCase):
    def test_table_covers_printable_ascii(self):
        self.assertEqual(len(font.GLYPHS), 95 * 5)

    def test_text_fits_the_screen(self):
        for text in ("I", "Hello!", "Hello Zack"):
            size = font.fit_size(text)
            self.assertLessEqual(font.text_width(text, size), screen.W - 4)
            self.assertTrue(any(map(any, font.render_text(text, size, (64, 32)))))


if __name__ == "__main__":
    unittest.main()
