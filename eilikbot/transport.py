"""USB serial ports on macOS and Linux, using only the standard library."""
import glob
import os
import re
import select
import subprocess
import sys
import termios
import time
from pathlib import Path

from eilikbot.errors import TransportError

VID, PID = 0x28E9, 0x018A


def parse_ioreg(text):
    """(device, vid, pid) for each serial port in `ioreg -r -c IOUSBHostDevice -l`."""
    ids, found = {}, []
    for line in text.splitlines():
        match = re.search(r'"(idVendor|idProduct)" = (\d+)', line)
        if match:
            ids[match[1]] = int(match[2])
        match = re.search(r'"IOCalloutDevice" = "([^"]+)"', line)
        if match:
            found.append((match[1], ids.get("idVendor"), ids.get("idProduct")))
    return list(dict.fromkeys(found))


def _linux_ports():
    for node in sorted(glob.glob("/sys/class/tty/tty*/device")):
        usb = Path(node).resolve().parent
        try:
            ids = [int((usb / name).read_text(), 16) for name in ("idVendor", "idProduct")]
        except (OSError, ValueError):
            continue
        yield ("/dev/" + Path(node).parent.name, *ids)


def list_ports():
    """USB serial ports as (device, vid, pid)."""
    if sys.platform == "darwin":
        result = subprocess.run(["ioreg", "-r", "-c", "IOUSBHostDevice", "-l"],
                                capture_output=True, text=True, errors="replace", timeout=10)
        return parse_ioreg(result.stdout)
    return list(_linux_ports())


def find_port():
    for device, vid, pid in list_ports():
        if (vid, pid) == (VID, PID):
            return device
    raise TransportError("Eilik not found (USB 28E9:018A). Is it plugged in and is the updater closed?")


class SerialPort:
    """A raw 115200 8N1 port. read() returns what arrived within `timeout`."""

    def __init__(self, path, timeout=0.5, write_timeout=1.0):
        self.timeout, self.write_timeout = timeout, write_timeout
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            attrs = termios.tcgetattr(self.fd)
            attrs[0] = attrs[1] = attrs[3] = 0  # no input, output or line processing
            attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            attrs[4] = attrs[5] = termios.B115200
            attrs[6][termios.VMIN] = attrs[6][termios.VTIME] = 0
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        except termios.error as err:
            os.close(self.fd)
            raise TransportError("cannot set up %s: %s" % (path, err))

    def read(self, count=1):
        data, end = bytearray(), time.monotonic() + self.timeout
        while len(data) < count:
            left = end - time.monotonic()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                break
            chunk = os.read(self.fd, count - len(data))
            if not chunk:
                raise TransportError("robot disconnected")
            data.extend(chunk)
        return bytes(data)

    def write(self, data):
        sent, end = 0, time.monotonic() + self.write_timeout
        while sent < len(data):
            left = end - time.monotonic()
            if left <= 0 or not select.select([], [self.fd], [], left)[1]:
                raise TransportError("write to robot timed out")
            sent += os.write(self.fd, data[sent:])
        return sent

    def flush(self):
        self._termios(termios.tcdrain, self.fd)

    def reset_input_buffer(self):
        self._termios(termios.tcflush, self.fd, termios.TCIFLUSH)

    @staticmethod
    def _termios(call, *args):
        try:
            call(*args)
        except termios.error as err:  # not an OSError, although it is one in spirit
            raise TransportError("serial error: %s" % err)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def open_port(name=None):
    return SerialPort(name or find_port())
